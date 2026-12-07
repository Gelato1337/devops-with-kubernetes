# Todo backend

> **Since 4.8** the project's Kubernetes manifests (this app's included) are deployed by ArgoCD (GitOps): since 4.10
> they live in the configuration repository
> [Gelato1337/devops-with-kubernetes-config](https://github.com/Gelato1337/devops-with-kubernetes-config) (4.8–4.9:
> `../project-gitops/`). The `manifests/` paths and `kubectl apply` commands below describe the setup up to 4.7 (see
> the tag `4.7`).

A FastAPI service that keeps the project's todos in Postgres. The todo app (`../todo_app`) calls it; the browser
never does.

| Endpoint | Body | Answer |
|---|---|---|
| `GET /todos` | | `[{"id": 1, "content": "...", "done": false}, ...]` |
| `POST /todos` | `{"content": "..."}` | `201` + the new todo; `400` if the todo is empty or longer than `TODO_MAX_LENGTH` (140) |
| `PUT /todos/<id>` | `{"done": true}` | `200` + the updated todo; `404` if there is no such todo (4.5) |
| `GET /healthz` | | `200` while the database answers and the table exists, else `500` (readiness probe, 4.2; not logged) |

Logging (stdout, collected into Loki by the monitoring stack in `../monitoring/`):

```
... INFO request method=POST path=/todos status=201 duration_ms=8.5 client=10.42.1.28    # every request
... INFO todo_created id=6 length=19 content='Short todo'                                 # every accepted todo
... WARNING todo_rejected reason=too_long length=185 max=140 content='Too long ...'      # every refused todo
... INFO todo_updated id=1 done=true content='Saved in Postgres'                          # every update (4.5)
```

A very long todo is cut to 300 characters in the log.

The todos are in the table `todos` (`id`, `content`, `created_at`, `done`), created at startup if missing. The
`done` column (4.5) is added with `ALTER TABLE ... ADD COLUMN IF NOT EXISTS ... DEFAULT false`, so an existing table
from an older version is upgraded in place and its todos count as not done. Since 4.2 the HTTP
server starts at once and a background thread waits until the database accepts connections; until then `/healthz`
answers 500 and the readinessProbe keeps the pod out of the Service.

**Events to NATS (4.6):** every created or updated todo is also published to NATS, subject `NATS_SUBJECT`, as
`{"event": "created" | "updated", "todo": {...}}`. The broadcaster (`../broadcaster`) sends them on to a chat. The
connection to NATS is made in the background; while NATS is down the backend keeps working and logs
`nats_publish_skipped` instead.

Configuration: env variables only, all required (the code has no defaults and stops if one is missing).

| Variable | Where it comes from | Value |
|---|---|---|
| `PORT` | ConfigMap `todo-backend-config` | `3000` |
| `TODO_MAX_LENGTH` | ConfigMap `todo-backend-config` | `140` |
| `PGHOST`, `PGPORT` | ConfigMap `todo-backend-config` | `todo-postgres-svc`, `5432` |
| `PGUSER`, `PGDATABASE` | ConfigMap `todo-backend-config` | `todo`, `todo` |
| `PGPASSWORD` | Secret `todo-postgres` (key `POSTGRES_PASSWORD`) | encrypted in `secrets/` |
| `NATS_URL` | ConfigMap `todo-backend-config` | `nats://my-nats.nats.svc.cluster.local:4222` |
| `NATS_SUBJECT` | ConfigMap `todo-backend-config` | `todos.project` |

The `PG*` names are the standard Postgres client variables; psycopg reads them by itself.

## Manifests

All in the namespace `project`.

| File | What |
|---|---|
| `manifests/configmap.yaml` | `todo-backend-config` (above) |
| `manifests/deployment.yaml` | the backend; env from the ConfigMap, `PGPASSWORD` from the Secret, readinessProbe on `/healthz` |
| `manifests/service.yaml` | ClusterIP `todo-backend-svc`, port 2345 -> 3000 (no Ingress: internal only) |
| `manifests/postgres.yaml` | headless Service `todo-postgres-svc` + StatefulSet `todo-postgres-ss` (1 replica, `postgres:18.7-alpine`, 100 Mi `local-path` volume). User and database name are read from the same ConfigMap, the password from the Secret |
| `secrets/postgres-secret.enc.yaml` | Secret `todo-postgres` (`POSTGRES_PASSWORD`), **encrypted with SOPS + age** |

## Deploy to the k3d cluster

```sh
kubectl create namespace project            # once
export SOPS_AGE_KEY_FILE=/path/to/key.txt   # the age private key, never in this repo
sops --decrypt secrets/postgres-secret.enc.yaml | kubectl apply -f -
docker build -t todo-backend:4.6 .
k3d image import todo-backend:4.6 -c k3s-default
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
docker build -t todo-backend:4.6 .
docker run --rm -p 3001:3000 -e PORT=3000 -e TODO_MAX_LENGTH=140 -e PGHOST=host.docker.internal -e PGPORT=5432 -e PGUSER=todo \
  -e PGDATABASE=todo -e PGPASSWORD=... -e NATS_URL=nats://host.docker.internal:4222 -e NATS_SUBJECT=todos.dev \
  todo-backend:4.6     # needs a Postgres reachable at PGHOST (NATS optional: without it, events are skipped)
curl -X POST -H 'Content-Type: application/json' -d '{"content":"Buy milk"}' localhost:3001/todos
curl localhost:3001/todos
curl -H 'Content-Type: application/json' -d "{\"content\":\"$(printf 'x%.0s' $(seq 141))\"}" localhost:3001/todos  # 400
```

## DBaaS vs DIY (exercise 3.9)

The todos are in Postgres. On GKE there are two ways to run it: a **DBaaS** (Google Cloud SQL for PostgreSQL) or
**DIY**: our own Postgres StatefulSet with a PersistentVolumeClaim, for which GKE creates a Compute Engine persistent
disk (what this project and Ping-pong already do).

| | DBaaS: Cloud SQL | DIY: Postgres StatefulSet + PVC |
|---|---|---|
| **Work to set up** | Create the instance, database and user (`gcloud sql instances create ...`, several minutes). Connecting from GKE is the hard part: private IP needs VPC peering (Private Service Access), or the Cloud SQL Auth Proxy as a sidecar plus a Google service account and Workload Identity. Manifests change (no StatefulSet; the backend gets a new host or a proxy). | Already done: the same StatefulSet as on k3d; on GKE only the storage class line is removed. One `kubectl apply`. |
| **Cost to start** | A separate, always-on instance: the smallest shared-core one is roughly $10/month, real (dedicated-core) ones several times more, high availability doubles it. Storage and backups are billed on top. Every extra environment (e.g. one per branch) needs an instance or a database in a shared one. | Runs on nodes we already pay for; the only new item is the disk. Ping-pong's 100 Mi claim got a 1 GB pd-balanced disk: about $0.10/month. It does use node CPU and memory, which on small nodes can force a bigger cluster. |
| **Maintenance** | Google patches the OS and Postgres (minor versions in a maintenance window), monitors the instance, can fail over to a standby (HA), and supports major-version upgrades in place. We still tune it and pay for idle capacity. | All ours: image updates, **major upgrades** (the `postgres` image does not upgrade an old data directory; it needs `pg_upgrade` or dump and restore), monitoring, disk growth (PVC expansion works on `standard-rwo`), tuning. The disk is zonal: if the zone or the node has trouble, the pod waits until the disk can be attached again. |
| **Backups** | Automated daily backups (7 kept by default) and point-in-time recovery from the write-ahead log are switches in the instance settings; restoring is one command or a few clicks. Tested by Google, but they live in the same cloud account. | We build them: a CronJob running `pg_dump` to a Cloud Storage bucket, and/or CSI `VolumeSnapshot`s of the disk. Retention, encryption, alerting on failed jobs and **restore tests** are our work. Flexible and cheap, but easy to get wrong silently. |
| **Portability, control** | Google-specific provisioning and connection setup; only the Postgres versions and extensions Cloud SQL offers; no superuser. | The same YAML runs on k3d, GKE or any cluster; any Postgres version, extension or setting. |

**Summary.** DIY is cheaper and quicker to start, and it is enough for this course project and other small or
throwaway environments, where losing a day of todos is acceptable. Cloud SQL costs more and takes more work on day
one (mostly networking and identity), but it moves the recurring, risky work (upgrades, failover and above all
backups and restores) to Google. For data that matters, that is usually worth it, unless the team already has the
skills and tooling to run databases themselves, or rules and costs require staying independent of the provider.
