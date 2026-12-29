# pulse

[![ci](https://github.com/KHUSHIM02/pulse/actions/workflows/ci.yml/badge.svg)](https://github.com/KHUSHIM02/pulse/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

An uptime monitor that runs on Kubernetes and alerts on error budgets instead of single failures. The app is small on purpose. The point of the project is everything around it: tests, image, chart, release pipeline, GitOps and monitoring.

**Tech:** Python (FastAPI), Docker, Kubernetes, Helm, GitHub Actions, Argo CD, Prometheus, Grafana, Trivy

**Short on time? Start with these:**

1. [CI runs](https://github.com/KHUSHIM02/pulse/actions/workflows/ci.yml): every push is installed and tested in a real Kubernetes cluster
2. [Deployment](charts/pulse/templates/deployment.yaml): probes, zero-downtime rollout and locked-down pods
3. [Alerts](charts/pulse/templates/monitoring.yaml): Prometheus rules based on an error budget
4. [Release workflow](.github/workflows/release.yml): build, scan, publish, then deploy through Git

## Architecture

```mermaid
flowchart LR
  D[git push] --> CI[CI: tests, chart checks,<br/>install in a kind cluster]
  T[git tag v1.2.0] --> R[Release: build, scan, publish image]
  R --> S[Commit new tag to<br/>deploy/envs/staging.yaml]
  S --> A[Argo CD]
  P[Pull request to<br/>production.yaml] --> A
  A --> K[(Kubernetes)]
  K --> M[Prometheus] --> G[Grafana and alerts]
```

## What is in here

| Path | What it does |
|---|---|
| `app/` | FastAPI service. Checks each target on its own schedule and exposes `/status`, `/metrics`, `/healthz` and `/readyz` |
| `Dockerfile` | Two-stage build, runs as a non-root user |
| `charts/pulse/` | Helm chart: zero-downtime rollout, disruption budget, network policy, read-only filesystem, alerts and dashboard |
| `deploy/envs/` | One values file per environment |
| `deploy/argocd/` | Argo CD applications for staging and production |
| `.github/workflows/ci.yml` | Lint, tests, schema checks, then a real install in a throwaway cluster |
| `.github/workflows/release.yml` | Build, scan with Trivy, publish to GHCR, update staging |

## Run it

Only the app:

```bash
pip install -r requirements-dev.txt
make run        # http://localhost:8080/status
make test
```

Everything, with Prometheus and Grafana, on your laptop (needs Docker, kind, kubectl and Helm):

```bash
make up
make down
```

## Release

```bash
git tag v1.1.0 && git push origin v1.1.0
```

The workflow publishes the image and commits the new version to `deploy/envs/staging.yaml`. Argo CD sees the commit and rolls it out. Production changes only when someone merges a pull request that edits `deploy/envs/production.yaml`. To roll back, revert that commit.

## Set up GitOps on a cluster

```bash
kubectl create namespace argocd
kubectl apply -n argocd -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml
kubectl apply -f deploy/argocd/
```

Make the `pulse` package public in GitHub after the first release, or add an image pull secret.

## Alerts

The target is 99.9% of checks passing over 30 days. That leaves an error budget of 0.1%.

| Alert | Fires when | Budget gone in |
|---|---|---|
| `PulseErrorBudgetBurningFast` | Errors are 14.4 times the allowed rate over 1 hour and still over 5 minutes | About 2 days |
| `PulseErrorBudgetBurningSlowly` | Errors are 6 times the allowed rate over 6 hours and still over 30 minutes | 5 days |
| `PulseNotReporting` | There are no metrics from pulse | |

The long window avoids alerts for a short blip. The short window makes the alert stop soon after the problem is fixed.

## Choices worth explaining

- **Readiness waits for the first round of checks,** so a new pod does not take traffic with an empty status page. Liveness does not depend on the targets, so a target going down never restarts pulse.
- **A checksum of the targets is on the pod,** so changing the list restarts the pods. Without it, Kubernetes updates the ConfigMap but the app keeps the old list.
- **Each replica checks every target.** That doubles the requests but means one pod can die without a gap. Alerts add up all replicas.
- **CI never talks to the cluster.** Argo CD pulls from Git, so no cluster password is stored in GitHub.

## Limits

It checks from inside one cluster, so it cannot tell a target being down from the cluster losing its network. Results are kept only in memory and in Prometheus.

## License

MIT
