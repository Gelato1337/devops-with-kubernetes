# Volumes

Cluster-level storage kept apart from the apps (in a real cluster an admin would manage these).
It is a `local` PersistentVolume on node `k3d-k3s-default-agent-0`, so the pod that uses it runs on that node.
Not for production.

| PersistentVolume | Node path | Claim | Used by |
|---|---|---|---|
| `todo-app-persistentvolume.yaml` (`todo-app-pv`) | `/tmp/kube-todo` | `todo-app-persistentvolumeclaim.yaml` (`todo-app-claim`) | the project's image cache |

The PersistentVolume is cluster-wide (PVs have no namespace); the claim is in the namespace `project` (since 2.4).

The volume that Ping-pong and Log output shared in 1.11 (`shared-pv`, `/tmp/kube`) was removed in 2.1, when the two
apps started talking over HTTP instead (see tag 1.11 for those files).

```sh
# the local path must exist on the node
docker exec k3d-k3s-default-agent-0 mkdir -p /tmp/kube-todo
kubectl apply -f volumes/
kubectl get pv,pvc -A
```
