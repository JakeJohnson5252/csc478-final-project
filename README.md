# csc478-final-project

Vegetable-word content moderator: four FastAPI services (`preprocess`, `classify`, `storage`, `api`) on Kubernetes.

```bash
set -a; . ./.env; set +a      # .env holds MOD_API_KEY
./deploy.sh                   # build images into minikube + apply k8s.yaml
kubectl port-forward -n moderator svc/moderator-api 8080:80
./demo.sh
```
