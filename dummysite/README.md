# DummySite: a custom resource and its controller (exercise 5.1)

A `DummySite` (`stable.dwk/v1`) has one property, `spec.website_url`. The controller watches DummySites in every
namespace and, for each one, creates in the DummySite's namespace:

| Object | What it does |
|---|---|
| Deployment `<name>-dummysite` | init container `curl` downloads the page into an `emptyDir` volume; then `nginx` serves it |
| Service `<name>-dummysite` | ClusterIP in front of the pod |
| Ingress `<name>-dummysite` | host `<name>.dummysite.localhost` (Traefik, port 8081 on the k3d cluster) |

Only the HTML page is copied (no CSS, images or scripts), so e.g. the Wikipedia copy is unstyled.

- The three objects have the DummySite as their **owner** (`ownerReferences`). Deleting the DummySite makes
  Kubernetes' garbage collector delete them; the controller has no cleanup code and no `delete` permission.
- After handling a DummySite the controller writes its **status** (`status.url`, `status.observedGeneration`).
  An event for a spec version that is already handled (the controller's own status update, or the replay of all
  DummySites when the controller restarts) is skipped.
- Changing `website_url` changes the pod template (an annotation holds the URL), so the Deployment rolls out a pod
  with a fresh copy.
- The CRD schema only accepts `http://` and `https://` URLs.

Files: `manifests/crd.yaml` (the resource), `manifests/serviceaccount.yaml` (namespace `dummysite` + ServiceAccount),
`manifests/clusterrole.yaml` + `manifests/clusterrolebinding.yaml` (RBAC), `manifests/deployment.yaml` (the
controller), `controller/` (Python, the official `kubernetes` client), `examples/` (two DummySites).

## Run

```sh
docker build -t dummysite-controller:5.1 controller/ && k3d image import dummysite-controller:5.1 -c k3s-default
kubectl apply -f manifests/crd.yaml
kubectl apply -f manifests/serviceaccount.yaml -f manifests/clusterrole.yaml -f manifests/clusterrolebinding.yaml
kubectl apply -f manifests/deployment.yaml
kubectl apply -f examples/

kubectl get dummysites -n dummysite            # or: kubectl get dsite -n dummysite (columns WEBSITE, COPY)
kubectl logs -n dummysite deploy/dummysite-controller-dep
curl http://example.dummysite.localhost:8081/  # the copy of https://example.com/
# browser: http://kubernetes-wiki.dummysite.localhost:8081/

kubectl delete dummysite kubernetes-wiki -n dummysite   # its Deployment, Service and Ingress go too
```
