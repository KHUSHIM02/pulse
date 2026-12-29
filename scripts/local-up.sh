#!/usr/bin/env bash
# Run the whole thing on a laptop: kind cluster, Prometheus, Grafana and pulse.
set -euo pipefail
cd "$(dirname "$0")/.."

for tool in docker kind kubectl helm; do
  command -v "$tool" >/dev/null || { echo "Please install $tool first." >&2; exit 1; }
done

kind get clusters | grep -qx pulse || kind create cluster --name pulse

helm repo add prometheus-community https://prometheus-community.github.io/helm-charts --force-update
helm upgrade --install monitoring prometheus-community/kube-prometheus-stack \
  --namespace monitoring --create-namespace --wait --timeout 10m

docker build -t pulse:local .
kind load docker-image pulse:local --name pulse
helm upgrade --install pulse charts/pulse \
  --namespace pulse --create-namespace -f deploy/envs/production.yaml \
  --set image.repository=pulse --set image.tag=local --wait

cat <<'EOF'

Ready. In two other terminals, run:
  kubectl -n pulse port-forward svc/pulse 8080:80                    # http://localhost:8080/status
  kubectl -n monitoring port-forward svc/monitoring-grafana 3000:80  # http://localhost:3000, dashboard "Pulse"

Remove everything with: kind delete cluster --name pulse
EOF
