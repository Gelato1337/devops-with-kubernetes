# The project with GitOps (4.8)

The whole course project (todo app, todo backend, Postgres, the Wikipedia CronJob, the broadcaster) as one Kustomize
configuration, deployed to the local k3d cluster by **ArgoCD**. The manifests moved here from the apps' own
`manifests/` folders (`../todo_app`, `../todo_backend`, `../todo_cronjob`, `../broadcaster`); the code stays there.
(`../project/` is the GKE version of chapter 4, kept as it was at 3.12.)

```
git push (code) --> GitHub Actions: build 4 images, push to ghcr.io, commit tags to kustomization.yaml
                                                                              |
k3d cluster: ArgoCD polls main every 3 min, kustomize build project-gitops <---+, applies it to namespace project
```

| File | What |
|---|---|
| `kustomization.yaml` | the manifests, the namespace `project`, and the images (tags written by the workflow) |
| `manifests/` | todo app (ConfigMap, PVC, Deployment, Service, Ingress `todo.localhost`), todo backend (ConfigMap, Deployment, Service), Postgres (StatefulSet + headless Service), Wikipedia CronJob (+ ConfigMap), broadcaster (ConfigMap, Deployment) |
| `argocd-application.yaml` | ArgoCD `Application` `project`: path `project-gitops` on `main`, automated sync, prune, self-heal |
| `../.github/workflows/project-gitops.yaml` | "Release the project (GitOps)": on a push to `main` that changes the code of an image, builds the four images (amd64 + arm64, in parallel), pushes them as `ghcr.io/gelato1337/<image>:<commit sha>`, then commits the tags |

Only `main` is deployed. The workflow uses only the built-in `GITHUB_TOKEN` and never talks to the cluster.

## Outside of ArgoCD (applied by hand once)

- the Secret `todo-postgres` (database password, SOPS-encrypted in `../todo_backend/secrets/`)
- the Secret `broadcaster-webhook` (`WEBHOOK_URL`, see `../broadcaster/README.md`)
- NATS (Helm release `my-nats` in the namespace `nats`, see `../broadcaster/README.md`)
- ArgoCD itself (see `../log_output/README.md`)

## Set up

```sh
kubectl create namespace project
export SOPS_AGE_KEY_FILE=/path/to/key.txt
sops --decrypt ../todo_backend/secrets/postgres-secret.enc.yaml | kubectl apply -f -
kubectl create secret generic broadcaster-webhook -n project --from-literal=WEBHOOK_URL='<webhook URL>'
kubectl apply -n argocd -f argocd-application.yaml
kubectl get application -n argocd project               # Synced, Healthy
curl http://todo.localhost:8081/
```

Moving from the hand-applied version of 4.7: ArgoCD adopts the objects with the same names (the Postgres StatefulSet
and its data stay). Only the image cache changed: it now comes from k3s' `local-path` class instead of the hand-made
PersistentVolume `todo-app-pv`, and a PVC's spec cannot be changed, so the old claim was deleted first:

```sh
kubectl delete -n project deploy/todo-app-dep pvc/todo-app-claim
kubectl delete pv todo-app-pv          # ../volumes/ is gone since 4.8
```

## Test (2026-12-08)

1. The setup commit started the workflow: four images built in parallel (~1.5 min), then the bot commit
   `Release the project 57e9a85`. After applying the Application: `Synced`, `Healthy`; the todos were still there
   (ArgoCD adopted the Postgres StatefulSet and its volume), a new todo reached the broadcaster.
2. A code change (the page footer now says "deployed with GitOps (ArgoCD)") pushed to `main` → workflow → bot commit
   `Release the project 7ebb822` → ArgoCD synced revision `80ae64b`, the todo app pod runs
   `ghcr.io/gelato1337/todo-app:7ebb822...` and the page shows the new footer. No `kubectl` was used for the update.

```sh
gh run list --workflow "Release the project (GitOps)"
kubectl get application -n argocd project -o jsonpath='{.status.sync.status} {.status.health.status} {.status.sync.revision}{"\n"}'
kubectl get pods -n project -o custom-columns=NAME:.metadata.name,IMAGE:.spec.containers[0].image
```
