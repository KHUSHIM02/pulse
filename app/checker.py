"""Probe each target on its own schedule and record the result as metrics."""

import asyncio
import logging
import time
from dataclasses import dataclass

import httpx
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

from .config import Target

log = logging.getLogger("pulse")


@dataclass
class Result:
    up: bool
    seconds: float
    checked_at: float
    detail: str


class Checker:
    def __init__(self, targets: list[Target], client: httpx.AsyncClient, registry=None):
        self.targets = targets
        self.client = client
        self.registry = registry or CollectorRegistry()
        self.results: dict[str, Result] = {}
        self._tasks: list[asyncio.Task] = []
        self.checks = Counter(
            "pulse_checks_total", "Checks made", ["target", "result"], registry=self.registry
        )
        self.up = Gauge(
            "pulse_target_up", "1 if the last check passed", ["target"], registry=self.registry
        )
        self.latency = Histogram(
            "pulse_check_duration_seconds",
            "Time taken by a check",
            ["target"],
            buckets=(0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10),
            registry=self.registry,
        )
        for t in targets:  # start both series at 0 so rate() works from the first failure
            for result in ("success", "failure"):
                self.checks.labels(t.name, result)

    async def check(self, target: Target) -> Result:
        start = time.perf_counter()
        try:
            response = await self.client.get(target.url, timeout=target.timeout)
            ok = response.status_code == target.expect_status
            detail = f"HTTP {response.status_code}"
        except httpx.HTTPError as err:
            ok, detail = False, type(err).__name__
        result = Result(ok, time.perf_counter() - start, time.time(), detail)
        self.results[target.name] = result
        self.checks.labels(target.name, "success" if ok else "failure").inc()
        self.up.labels(target.name).set(ok)
        self.latency.labels(target.name).observe(result.seconds)
        if not ok:
            log.warning("%s failed: %s", target.name, detail)
        return result

    async def _watch(self, target: Target):
        while True:
            try:
                await self.check(target)
            except Exception:
                log.exception("unexpected error while checking %s", target.name)
            await asyncio.sleep(target.interval)

    def start(self):
        self._tasks = [asyncio.create_task(self._watch(t)) for t in self.targets]

    async def stop(self):
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    @property
    def ready(self) -> bool:
        """Ready once every target has been checked at least once."""
        return len(self.results) == len(self.targets)
