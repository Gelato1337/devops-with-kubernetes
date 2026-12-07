# Ping-pong

- `GET /pingpong` answers `pong N`, where N counts the earlier requests (`pong 0` first).
- `GET /pings` returns the current count as JSON, `{"pongs": N}`, without increasing it. The Log output app calls
  this endpoint over HTTP (`http://ping-pong-svc:2345/pings`, found through the cluster DNS).

The count is kept in memory, so it starts from 0 when the pod restarts. Port from env `PORT` (default 3000).

## Build and run locally

```sh
docker build -t ping-pong:2.1 .
docker run --rm -p 3000:3000 ping-pong:2.1
curl localhost:3000/pingpong
curl localhost:3000/pings
```

## Deploy to the k3d cluster

On a real setup the image would be pushed to Docker Hub; here it is imported into the k3d nodes.

All objects are in the namespace `exercises` (set in each manifest's `metadata.namespace`).

```sh
kubectl create namespace exercises      # once
k3d image import ping-pong:2.1 -c k3s-default
kubectl apply -f manifests/
kubectl get pods -n exercises
```

The app has no Ingress of its own: it shares the Ingress of the Log output app
(`../log_output/manifests/ingress.yaml`), which routes `/pingpong` here and `/` to Log output.

```sh
kubectl apply -f ../log_output/manifests/ingress.yaml
curl localhost:8081/pingpong
```

Calling the Service from inside the cluster with a throwaway debugging pod:

```sh
kubectl run -n exercises -i --rm --restart=Never --image busybox:1.37 bb -- wget -qO - http://ping-pong-svc:2345/pings
```
