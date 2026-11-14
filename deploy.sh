#!/usr/bin/env bash
# Builds all images into minikube and deploys them.
# Usage: set -a; . ./.env; set +a; ./deploy.sh
set -euo pipefail
cd "$(dirname "$0")"
: "${MOD_API_KEY:?export MOD_API_KEY first}"

for svc in preprocess classify storage api; do
  docker build -q --build-arg SERVICE=$svc -t moderator-$svc:0.2 .
  minikube image load moderator-$svc:0.2
done

kubectl create namespace moderator --dry-run=client -o yaml | kubectl apply -f -
# Secret is built from the env var so the key never ends up in git
kubectl create secret generic moderator-api-key -n moderator \
  --from-literal=API_KEY="$MOD_API_KEY" --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s.yaml
# same image tag every build, so force pods to restart onto the freshly loaded images
kubectl rollout restart -n moderator deploy
kubectl rollout status -n moderator deploy --timeout=120s
kubectl get pods,svc,pvc -n moderator
