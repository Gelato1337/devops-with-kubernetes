# Broadcaster (4.6)

> **Since 4.8** the project's Kubernetes manifests (this app's included) are deployed by ArgoCD (GitOps): since 4.10
> they live in the configuration repository
> [Gelato1337/devops-with-kubernetes-config](https://github.com/Gelato1337/devops-with-kubernetes-config) (4.8–4.9:
> `../project-gitops/`). The `manifests/` paths and `kubectl apply` commands below describe the setup up to 4.7 (see
> the tag `4.7`).

Sends the project's todo events to a chat service. The todo backend (`../todo_backend`) publishes a message to
**NATS** every time a todo is created or updated:

```json
{"event": "created", "todo": {"id": 12, "content": "Buy milk", "done": false}}
```

The broadcaster subscribes to that subject and forwards each message as a chat message, e.g. `A todo was created: Buy
milk` or `A todo was marked as done: Buy milk`.

```
todo app --HTTP--> todo backend --publish todos.project--> NATS --queue group "broadcaster"--> 1 of N broadcasters --> webhook
```

**No duplicates with many replicas:** every replica subscribes with the same NATS **queue group** (`NATS_QUEUE`).
NATS gives each message of the subject to exactly one member of the group, so 6 replicas still send each message
once. (A plain subscription would give every replica a copy: 6 replicas, 6 chat messages.) Core NATS delivers at most
once: if NATS or every broadcaster is down, the message is lost, which the exercise allows.

## Configuration

Environment variables, all required (no defaults in the code):

| Variable | Where | Meaning |
|---|---|---|
| `NATS_URL` | ConfigMap `broadcaster-config` | `nats://my-nats.nats.svc.cluster.local:4222` |
| `NATS_SUBJECT` | ConfigMap | `todos.project`; must match the backend's ConfigMap. One subject per environment |
| `NATS_QUEUE` | ConfigMap | `broadcaster`, the queue group |
| `BROADCAST_MODE` | ConfigMap | `discord`, `telegram`, `generic` (`{"user": "bot", "message": "..."}`) or `log` (only print) |
| `WEBHOOK_URL` | **Secret** `broadcaster-webhook` | the chat webhook; not needed with `log` |
| `TELEGRAM_CHAT_ID` | (add to the ConfigMap) | only with `telegram` |

The webhook URL is a secret (anyone who has it can post to the channel), so it is never in git and never logged.
Payloads: Discord `{"username": "broadcaster", "content": "..."}` (execute-webhook API), Telegram
`{"chat_id": ..., "text": "..."}` posted to `https://api.telegram.org/bot<token>/sendMessage`.

## Deploy to the k3d cluster

NATS first (the material's Helm chart, in its own namespace):

```sh
helm repo add nats https://nats-io.github.io/k8s/helm/charts/ && helm repo update
helm upgrade --install my-nats nats/nats --version 2.15.3 --namespace nats --create-namespace \
  --set promExporter.enabled=true
```

Then the webhook Secret, the broadcaster, and the backend (whose ConfigMap has `NATS_URL` and `NATS_SUBJECT`):

```sh
docker build -t broadcaster:4.6 . && k3d image import broadcaster:4.6 -c k3s-default
kubectl create secret generic broadcaster-webhook -n project --from-literal=WEBHOOK_URL='<your webhook URL>'
kubectl apply -f manifests/
kubectl apply -f ../todo_backend/manifests/
kubectl logs -n project -l app=broadcaster -f --prefix
```

Discord webhook: in a Discord server where you may manage channels, *Edit Channel → Integrations → Webhooks → New
Webhook → Copy Webhook URL* (`https://discord.com/api/webhooks/<id>/<token>`).

## Test without a real chat (mock receiver)

`mock/webhook-mock.yaml` is a tiny HTTP server that answers 204 to every POST and prints the body, one numbered line
per message. It stands in for Discord in the test:

```sh
kubectl apply -f mock/webhook-mock.yaml
kubectl create secret generic broadcaster-webhook -n project --from-literal=WEBHOOK_URL=http://webhook-mock:8080/webhook
kubectl apply -f manifests/
kubectl scale -n project deploy/broadcaster-dep --replicas=6
for i in $(seq 1 10); do curl -s -o /dev/null -X POST --data-urlencode "content=Broadcast test $i" todo.localhost:8081/todos; done
kubectl logs -n project deploy/webhook-mock                            # one line per message
kubectl logs -n project -l app=broadcaster --prefix --tail=-1 | grep "sent to"   # which replica sent what
```

Result of the test run (2026-12-08): 10 todos created and 2 marked done = 12 events; the mock got **12** messages, no
duplicates, sent by all 6 replicas (3 + 1 + 2 + 1 + 3 + 2).
