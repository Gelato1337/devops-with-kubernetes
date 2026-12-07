# Volumes

Cluster-level storage kept apart from the apps (in a real cluster an admin would manage these).
All are `local` PersistentVolumes on node `k3d-k3s-default-agent-0`, so every pod that uses them runs on that node.
Not for production.

| PersistentVolume | Node path | Claim | Used by |
|---|---|---|---|
| `persistentvolume.yaml` (`shared-pv`) | `/tmp/kube` | `persistentvolumeclaim.yaml` (`shared-claim`) | Ping-pong writes its request count, Log output reads it |
| `todo-app-persistentvolume.yaml` (`todo-app-pv`) | `/tmp/kube-todo` | `todo-app-persistentvolumeclaim.yaml` (`todo-app-claim`) | the project's image cache |

```sh
# the local paths must exist on the node
docker exec k3d-k3s-default-agent-0 mkdir -p /tmp/kube /tmp/kube-todo
kubectl apply -f volumes/
kubectl get pv,pvc
```
