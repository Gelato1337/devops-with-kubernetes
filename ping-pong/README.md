# Ping-pong

- `GET /pingpong` answers `pong N`, where N counts the earlier requests (`pong 0` first).
- `GET /pings` returns the current count as JSON, `{"pongs": N}`, without increasing it. The Log output app calls
  this endpoint over HTTP (`http://ping-pong-svc:2345/pings`, found through the cluster DNS).

The count is kept in a Postgres database (table `pingpong`, one row), so it survives restarts. Each request runs one
atomic `UPDATE ... RETURNING`, so parallel requests never get the same number. On startup the app waits until the
database accepts connections, then creates the table if it is missing.

Configuration (env): `PORT` (default 3000) and the standard Postgres client variables `PGHOST`, `PGPORT`, `PGUSER`,
`PGDATABASE`, `PGPASSWORD`, which psycopg reads by itself.

## Manifests

All in the namespace `exercises`.

| File | What |
|---|---|
| `manifests/postgres.yaml` | headless Service `postgres-svc` + StatefulSet `postgres-ss` (1 replica, `postgres:18.7-alpine`, 100 Mi volume from k3s' `local-path` class through `volumeClaimTemplates`) |
| `manifests/deployment.yaml` | Ping-pong; `PG*` env, password from the Secret |
| `manifests/service.yaml` | ClusterIP `ping-pong-svc`, port 2345 -> 3000 |
| `secrets/postgres-secret.enc.yaml` | Secret `ping-pong-postgres` (`POSTGRES_PASSWORD`), **encrypted with SOPS + age** |

The Secret is kept outside `manifests/` because `kubectl apply -f manifests/` cannot apply the encrypted file; it
is decrypted and piped to kubectl instead. Only the holder of the age private key can decrypt it.

## Deploy to the k3d cluster

```sh
kubectl create namespace exercises      # once
export SOPS_AGE_KEY_FILE=/path/to/key.txt   # the age private key, never in this repo
sops --decrypt secrets/postgres-secret.enc.yaml | kubectl apply -f -
docker build -t ping-pong:2.7 .
k3d image import ping-pong:2.7 -c k3s-default
kubectl apply -f manifests/
kubectl get pods,pvc -n exercises
```

The app has no Ingress of its own: it shares the Ingress of the Log output app
(`../log_output/manifests/ingress.yaml`), which routes `/pingpong` here and `/` to Log output.

```sh
kubectl apply -f ../log_output/manifests/ingress.yaml
curl localhost:8081/pingpong
```

Look at the database (the `postgres` image trusts local connections inside its own container):

```sh
kubectl exec -n exercises postgres-ss-0 -- psql -U postgres -c 'SELECT * FROM pingpong;'
```

Calling the Service from inside the cluster with a throwaway debugging pod:

```sh
kubectl run -n exercises -i --rm --restart=Never --image busybox:1.37 bb -- wget -qO - http://ping-pong-svc:2345/pings
```

## Making a new encrypted Secret

```sh
age-keygen -o key.txt                         # once; keep key.txt out of git
cat > /tmp/secret.yaml <<'YAML'               # plaintext only outside the repo
apiVersion: v1
kind: Secret
metadata:
  namespace: exercises
  name: ping-pong-postgres
data:
  POSTGRES_PASSWORD: <base64 of the password>
YAML
sops --encrypt --age <public key age1...> --encrypted-regex '^(data|stringData)$' /tmp/secret.yaml \
  > secrets/postgres-secret.enc.yaml
rm /tmp/secret.yaml
```
