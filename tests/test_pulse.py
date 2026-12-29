import time

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import load_targets
from app.main import create_app

CONFIG = """
targets:
  - {name: good, url: "http://good.test"}
  - {name: broken, url: "http://broken.test"}
  - {name: slow, url: "http://slow.test"}
"""


def fake_internet(request: httpx.Request) -> httpx.Response:
    if request.url.host == "slow.test":
        raise httpx.ReadTimeout("too slow", request=request)
    return httpx.Response(200 if request.url.host == "good.test" else 500)


@pytest.fixture
def client(tmp_path):
    path = tmp_path / "targets.yaml"
    path.write_text(CONFIG)
    with TestClient(create_app(path, httpx.MockTransport(fake_internet))) as c:
        for _ in range(100):
            if c.get("/readyz").status_code == 200:
                break
            time.sleep(0.01)
        yield c


def test_probes(client):
    assert client.get("/healthz").status_code == 200
    assert client.get("/readyz").json() == {"ready": True}


def test_status_tells_good_from_bad(client):
    body = client.get("/status").json()
    assert body["all_up"] is False
    assert body["targets"]["good"]["up"] is True
    assert body["targets"]["broken"]["detail"] == "HTTP 500"
    assert body["targets"]["slow"]["detail"] == "ReadTimeout"


def test_metrics(client):
    text = client.get("/metrics").text
    assert 'pulse_target_up{target="good"} 1.0' in text
    assert 'pulse_target_up{target="broken"} 0.0' in text
    assert 'pulse_checks_total{result="failure",target="slow"} 1.0' in text


@pytest.mark.parametrize(
    "bad",
    [
        "targets: []",
        'targets: [{name: a, url: "ftp://x"}]',
        'targets: [{name: a, url: "http://x"}, {name: a, url: "http://y"}]',
        'targets: [{name: a, url: "http://x", interval: 0}]',
    ],
)
def test_bad_config_is_refused(tmp_path, bad):
    path = tmp_path / "t.yaml"
    path.write_text(bad)
    with pytest.raises(ValueError):
        load_targets(path)
