# Volumes

Cluster-level storage kept apart from the apps (in a real cluster an admin would manage these).

- `persistentvolume.yaml`: a 1 Gi `local` PersistentVolume at `/tmp/kube` on node `k3d-k3s-default-agent-0`.
- `persistentvolumeclaim.yaml`: the claim `shared-claim`, mounted by both Ping-pong (writes its request count) and
  Log output (reads it).

```sh
docker exec k3d-k3s-default-agent-0 mkdir -p /tmp/kube   # the local path must exist on the node
kubectl apply -f volumes/
kubectl get pv,pvc
```

A `local` volume is tied to one node, so every pod that uses the claim is scheduled to agent-0. Not for production.
