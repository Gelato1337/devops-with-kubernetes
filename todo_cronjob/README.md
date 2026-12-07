# Random Wikipedia todo (CronJob)

> **Since 4.8** the project's Kubernetes manifests (this app's included) are deployed by ArgoCD (GitOps): since 4.10
> they live in the configuration repository
> [Gelato1337/devops-with-kubernetes-config](https://github.com/Gelato1337/devops-with-kubernetes-config) (4.8–4.9:
> `../project-gitops/`). The `manifests/` paths and `kubectl apply` commands below describe the setup up to 4.7 (see
> the tag `4.7`).

Once an hour, a Kubernetes CronJob runs `wiki_todo.py`, which

1. asks `https://en.wikipedia.org/wiki/Special:Random` for a random article **without following the redirect**, and
   takes the article's address from the `Location` header of the answer;
2. sends the todo `Read <URL>` to the todo backend (`POST /todos`).

If `Read <URL>` is longer than `TODO_MAX_LENGTH` (140), it tries another article (at most 5 times). It prints
`Created todo N: Read https://...` and exits 0, or prints the error and exits 1, so the Job can retry.

Configuration (env, all required, from the ConfigMap `wiki-todo-config`): `RANDOM_ARTICLE_URL`, `TODO_BACKEND_URL`,
`TODO_MAX_LENGTH`, `USER_AGENT` (Wikimedia asks automated clients to send a descriptive User-Agent).

## Manifests

In the namespace `project`, next to the todo app and backend.

- `manifests/configmap.yaml`: the settings above.
- `manifests/cronjob.yaml`: schedule `0 * * * *` (every hour, UTC), `concurrencyPolicy: Forbid`, the last 3
  finished and 3 failed Jobs are kept, `backoffLimit: 2`, `restartPolicy: Never`.

## Deploy and test

```sh
docker build -t wiki-todo:2.9 .
k3d image import wiki-todo:2.9 -c k3s-default
kubectl apply -f manifests/
kubectl get cronjob -n project
# run it now instead of waiting for the next full hour:
kubectl create job -n project --from=cronjob/wiki-todo-cronjob wiki-todo-manual
kubectl logs -n project job/wiki-todo-manual        # Created todo N: Read https://en.wikipedia.org/wiki/...
kubectl delete job -n project wiki-todo-manual
```
