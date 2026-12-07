# The project with GitOps: staging and production (4.8, 4.9)

The whole course project (todo app, todo backend, Postgres, the Wikipedia CronJob, the broadcaster) as Kustomize
configurations, deployed to the local k3d cluster by **ArgoCD**. The code stays in `../todo_app`, `../todo_backend`,
`../todo_cronjob` and `../broadcaster`; the manifests moved here in 4.8. (`../project/` is the GKE version of
chapter 4, kept as it was at 3.12.)

## Two environments (4.9)

| | staging | production |
|---|---|---|
| Deployed when | every commit to `main` that changes the code | a tag `v*` is pushed (e.g. `v1.0.1`) |
| Namespace | `staging` | `production` |
| URL | http://staging.todo.localhost:8081 | http://todo.localhost:8081 |
| Images | `ghcr.io/gelato1337/<image>:<commit sha>` | `ghcr.io/gelato1337/<image>:<tag>` |
| Base | `../../base` on `main` | `base/` **at the tag** (remote base `...//project-gitops/base?ref=<tag>`) |
| Broadcaster | `BROADCAST_MODE: log`: only logs the messages | sends them to the chat (Secret `broadcaster-webhook`) |
| Database backup | none | CronJob `todo-backup-cronjob`, every night at 03:00 UTC, `pg_dump` to the volume `todo-backup-claim`, 7 newest kept |
| NATS subject | `todos.staging` | `todos.production` |
| ArgoCD Application | `argocd/staging.yaml` (`project-staging`) | `argocd/production.yaml` (`project-production`) |

```
base/                          everything both environments run (no namespace, no image tags)
overlays/staging/              namespace, Ingress host, broadcaster log mode, NATS subject; image tags from the workflow
overlays/production/           namespace, NATS subject, backup CronJob + PVC; base and image tags pinned to the release tag
argocd/                        the two ArgoCD Applications (both follow main; each points at its overlay)
secrets/                       the database password of each environment, SOPS-encrypted (applied by hand)
```

Both Applications follow `main`. The workflow `../.github/workflows/project-gitops.yaml` decides which overlay
changes:

- **push to `main`** (code of one of the four images changed): build the four images tagged with the commit sha,
  `kustomize edit set image` in `overlays/staging`, commit "Release the project <sha> to staging" → ArgoCD deploys
  staging. Production does not change.
- **push of a tag `v*`**: build the four images from the tagged commit, tagged with the tag name; in
  `overlays/production` set the image tags **and** the base's `?ref=` to the tag, commit "Release the project <tag> to
  production" to `main` → ArgoCD deploys production.

Why the remote base: with `../../base` a manifest change on `main` (say, a new env variable in
`base/manifests/todo-app-deployment.yaml`) would reach production at once, without a tag. Pinning the base to the tag
makes production exactly "the configuration and the code of the tagged commit". The overlay's own files (patches,
backup) are production-only settings and are read from `main`.

The exercise tags of this repository (`4.1`, `4.2`, ...) do not match `v*` and release nothing.

## Outside of ArgoCD (applied by hand once)

- the Secret `todo-postgres` of each environment: `secrets/postgres-<env>.enc.yaml` (SOPS + age, as in 2.7)
- the Secret `broadcaster-webhook` in `production` (`WEBHOOK_URL` of the chat, see `../broadcaster/README.md`);
  staging needs none
- NATS (Helm release `my-nats` in the namespace `nats`) and ArgoCD itself (see `../log_output/README.md`)

```sh
export SOPS_AGE_KEY_FILE=/path/to/key.txt
kubectl create namespace staging; kubectl create namespace production
sops --decrypt secrets/postgres-staging.enc.yaml | kubectl apply -f -
sops --decrypt secrets/postgres-production.enc.yaml | kubectl apply -f -
kubectl create secret generic broadcaster-webhook -n production --from-literal=WEBHOOK_URL='<webhook URL>'
kubectl apply -n argocd -f argocd/staging.yaml -f argocd/production.yaml
kubectl get application -n argocd
```

## Release to production

```sh
git pull --rebase                    # the workflow's commits
git tag v1.0.1 && git push origin v1.0.1
gh run list --workflow "Release the project (GitOps)"     # ~2 min, then a commit "... v1.0.1 to production"
kubectl get pods -n production -o custom-columns=NAME:.metadata.name,IMAGE:.spec.containers[0].image
```

Back up by hand / look at the backups:

```sh
kubectl create job -n production --from=cronjob/todo-backup-cronjob todo-backup-manual
kubectl logs -n production job/todo-backup-manual        # Backup written: /backups/todo-<time>.sql.gz (... bytes)
```
