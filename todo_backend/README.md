# Todo backend

A FastAPI service that keeps the project's todos in Postgres. The todo app (`../todo_app`) calls it; the browser
never does.

| Endpoint | Body | Answer |
|---|---|---|
| `GET /todos` | | `[{"id": 1, "content": "..."}, ...]` |
| `POST /todos` | `{"content": "..."}` | `201` + the new todo; `400` if the todo is empty or longer than `TODO_MAX_LENGTH` (140) |

Logging (stdout, collected into Loki by the monitoring stack in `../monitoring/`):

```
... INFO request method=POST path=/todos status=201 duration_ms=8.5 client=10.42.1.28    # every request
... INFO todo_created id=6 length=19 content='Short todo'                                 # every accepted todo
... WARNING todo_rejected reason=too_long length=185 max=140 content='Too long ...'      # every refused todo
```

A very long todo is cut to 300 characters in the log.

The todos are in the table `todos` (`id`, `content`, `created_at`), created at startup if missing. The app waits until
the database accepts connections before it starts serving.

Configuration: env variables only, all required (the code has no defaults and stops if one is missing).

| Variable | Where it comes from | Value |
|---|---|---|
| `PORT` | ConfigMap `todo-backend-config` | `3000` |
| `TODO_MAX_LENGTH` | ConfigMap `todo-backend-config` | `140` |
| `PGHOST`, `PGPORT` | ConfigMap `todo-backend-config` | `todo-postgres-svc`, `5432` |
| `PGUSER`, `PGDATABASE` | ConfigMap `todo-backend-config` | `todo`, `todo` |
| `PGPASSWORD` | Secret `todo-postgres` (key `POSTGRES_PASSWORD`) | encrypted in `secrets/` |

The `PG*` names are the standard Postgres client variables; psycopg reads them by itself.

## Manifests

All in the namespace `project`.

| File | What |
|---|---|
| `manifests/configmap.yaml` | `todo-backend-config` (above) |
| `manifests/deployment.yaml` | the backend; env from the ConfigMap, `PGPASSWORD` from the Secret |
| `manifests/service.yaml` | ClusterIP `todo-backend-svc`, port 2345 -> 3000 (no Ingress: internal only) |
| `manifests/postgres.yaml` | headless Service `todo-postgres-svc` + StatefulSet `todo-postgres-ss` (1 replica, `postgres:18.7-alpine`, 100 Mi `local-path` volume). User and database name are read from the same ConfigMap, the password from the Secret |
| `secrets/postgres-secret.enc.yaml` | Secret `todo-postgres` (`POSTGRES_PASSWORD`), **encrypted with SOPS + age** |

## Deploy to the k3d cluster

```sh
kubectl create namespace project            # once
export SOPS_AGE_KEY_FILE=/path/to/key.txt   # the age private key, never in this repo
sops --decrypt secrets/postgres-secret.enc.yaml | kubectl apply -f -
docker build -t todo-backend:2.10 .
k3d image import todo-backend:2.10 -c k3s-default
kubectl apply -f manifests/
kubectl get pods,pvc -n project
kubectl logs -n project deploy/todo-backend-dep
```

Look at the data:

```sh
kubectl exec -n project todo-postgres-ss-0 -- psql -U todo -d todo -c 'SELECT * FROM todos;'
kubectl run -n project -i --rm --restart=Never --image busybox:1.37 bb -- wget -qO - http://todo-backend-svc:2345/todos
```

## Run locally

```sh
docker build -t todo-backend:2.10 .
docker run --rm -p 3001:3000 -e PORT=3000 -e TODO_MAX_LENGTH=140 -e PGHOST=host.docker.internal -e PGPORT=5432 -e PGUSER=todo \
  -e PGDATABASE=todo -e PGPASSWORD=... todo-backend:2.10     # needs a Postgres reachable at PGHOST
curl -X POST -H 'Content-Type: application/json' -d '{"content":"Buy milk"}' localhost:3001/todos
curl localhost:3001/todos
curl -H 'Content-Type: application/json' -d "{\"content\":\"$(printf 'x%.0s' $(seq 141))\"}" localhost:3001/todos  # 400
```
