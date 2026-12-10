#!/usr/bin/env bash
# Usage: set -a; . ./.env; set +a; ./deploy.sh
set -euo pipefail
cd "$(dirname "$0")"
: "${MOD_API_KEY:?export MOD_API_KEY first}"

minikube addons enable metrics-server >/dev/null   # needed by the classify autoscaler

for svc in preprocess classify storage api app; do
  docker build -q --build-arg SERVICE=$svc -t moderator-$svc:0.2 .
  minikube image load moderator-$svc:0.2
done

kubectl create namespace moderator --dry-run=client -o yaml | kubectl apply -f -
kubectl create secret generic moderator-api-key -n moderator \
  --from-literal=API_KEY="$MOD_API_KEY" --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s.yaml
kubectl rollout restart -n moderator deploy
kubectl rollout status -n moderator deploy --timeout=120s
kubectl get pods,svc,pvc,hpa -n moderator

echo
echo "Open the app (keep that terminal open):  minikube service app -n moderator --url"
