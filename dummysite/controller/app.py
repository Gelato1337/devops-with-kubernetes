"""DummySite controller (5.1).

Watches DummySite objects (stable.dwk/v1) in every namespace. For each one it creates, in the DummySite's namespace:
- a Deployment: an init container downloads spec.website_url with curl into an emptyDir volume, then nginx serves it,
- a Service in front of the pod,
- an Ingress with the host <name>.<DOMAIN>.

The three objects have the DummySite as their owner (ownerReferences), so deleting the DummySite makes Kubernetes'
garbage collector delete them too; the controller has no cleanup code. When the controller has handled a version of
the spec it writes status.observedGeneration and status.url, so an unchanged DummySite is not handled twice.
"""
import os
import signal
import sys
import time

from kubernetes import client, config, watch
from kubernetes.client.rest import ApiException

# Python running as PID 1 in a container ignores SIGTERM unless a handler is set.
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))

GROUP, VERSION, PLURAL = "stable.dwk", "v1", "dummysites"
DOMAIN = os.environ.get("DOMAIN", "dummysite.localhost")
PUBLIC_PORT = os.environ.get("PUBLIC_PORT", "8081")
USER_AGENT = "dummysite-copier/1.0 (DevOps with Kubernetes course exercise)"  # Wikipedia refuses requests without one


def owned_metadata(site: dict, name: str) -> dict:
    """Metadata for a child object: same namespace, label app=<name>, and the DummySite as owner."""
    meta = site["metadata"]
    return {
        "name": name,
        "namespace": meta["namespace"],
        "labels": {"app": name, "dummysite": meta["name"]},
        "ownerReferences": [{
            "apiVersion": f"{GROUP}/{VERSION}",
            "kind": "DummySite",
            "name": meta["name"],
            "uid": meta["uid"],
            "controller": True,
            "blockOwnerDeletion": True,
        }],
    }


def deployment(site: dict, name: str) -> dict:
    url = site["spec"]["website_url"]
    return {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": owned_metadata(site, name),
        "spec": {
            "replicas": 1,
            "selector": {"matchLabels": {"app": name}},
            "template": {
                "metadata": {
                    "labels": {"app": name},
                    # a changed URL changes the pod template, so the Deployment rolls out a pod with a new copy
                    "annotations": {"stable.dwk/website-url": url},
                },
                "spec": {
                    "volumes": [{"name": "html", "emptyDir": {}}],
                    "initContainers": [{
                        "name": "copy-website",
                        "image": "curlimages/curl:8.23.0",
                        # no shell: the URL is passed to curl as one argument
                        "command": ["curl", "--fail", "--silent", "--show-error", "--location",
                                    "--user-agent", USER_AGENT, "--output", "/html/index.html", url],
                        "volumeMounts": [{"name": "html", "mountPath": "/html"}],
                    }],
                    "containers": [{
                        "name": "nginx",
                        "image": "nginx:1.30.8-alpine",
                        "ports": [{"containerPort": 80}],
                        "volumeMounts": [{"name": "html", "mountPath": "/usr/share/nginx/html", "readOnly": True}],
                    }],
                },
            },
        },
    }


def service(site: dict, name: str) -> dict:
    return {
        "apiVersion": "v1",
        "kind": "Service",
        "metadata": owned_metadata(site, name),
        "spec": {"type": "ClusterIP", "selector": {"app": name}, "ports": [{"port": 80, "targetPort": 80}]},
    }


def ingress(site: dict, name: str, host: str) -> dict:
    return {
        "apiVersion": "networking.k8s.io/v1",
        "kind": "Ingress",
        "metadata": owned_metadata(site, name),
        "spec": {"rules": [{"host": host, "http": {"paths": [{
            "path": "/", "pathType": "Prefix",
            "backend": {"service": {"name": name, "port": {"number": 80}}},
        }]}}]},
    }


def create_or_patch(create, patch, namespace: str, body: dict) -> None:
    """Create the object; if it already exists (HTTP 409), patch it to match."""
    name = body["metadata"]["name"]
    try:
        create(namespace, body)
        print(f"  created {body['kind']} {namespace}/{name}", flush=True)
    except ApiException as err:
        if err.status != 409:
            raise
        patch(name, namespace, body)
        print(f"  updated {body['kind']} {namespace}/{name}", flush=True)


def reconcile(site: dict) -> None:
    meta = site["metadata"]
    namespace, site_name = meta["namespace"], meta["name"]
    if site.get("status", {}).get("observedGeneration") == meta["generation"]:
        return  # this version of the spec is already handled (e.g. the event caused by our own status update)
    name = f"{site_name}-dummysite"
    host = f"{site_name}.{DOMAIN}"
    print(f"DummySite {namespace}/{site_name}: copying {site['spec']['website_url']}", flush=True)

    apps, core, net = client.AppsV1Api(), client.CoreV1Api(), client.NetworkingV1Api()
    create_or_patch(apps.create_namespaced_deployment, apps.patch_namespaced_deployment, namespace,
                    deployment(site, name))
    create_or_patch(core.create_namespaced_service, core.patch_namespaced_service, namespace, service(site, name))
    create_or_patch(net.create_namespaced_ingress, net.patch_namespaced_ingress, namespace,
                    ingress(site, name, host))

    url = f"http://{host}:{PUBLIC_PORT}/"
    client.CustomObjectsApi().patch_namespaced_custom_object_status(
        GROUP, VERSION, namespace, PLURAL, site_name,
        {"status": {"url": url, "observedGeneration": meta["generation"]}})
    print(f"DummySite {namespace}/{site_name}: copy at {url}", flush=True)


def main() -> None:
    config.load_incluster_config()  # the ServiceAccount token mounted into the pod
    custom = client.CustomObjectsApi()
    print("DummySite controller started, watching dummysites in all namespaces", flush=True)
    while True:
        # A watch starts with an ADDED event for every existing DummySite, so restarting the watch (or the whole
        # controller) also catches up with anything that happened meanwhile. The server ends a watch after a while;
        # then we simply start a new one.
        try:
            for event in watch.Watch().stream(custom.list_cluster_custom_object, GROUP, VERSION, PLURAL,
                                              timeout_seconds=300):
                if event["type"] in ("ADDED", "MODIFIED"):
                    try:
                        reconcile(event["object"])
                    except ApiException as err:
                        name = event["object"]["metadata"]["name"]
                        print(f"DummySite {name}: API error {err.status} {err.reason}: {err.body}", flush=True)
                # DELETED needs nothing: the owned objects are garbage-collected by Kubernetes
        except ApiException as err:
            print(f"Watch failed: {err.status} {err.reason}, retrying in 5 s", flush=True)
            time.sleep(5)


if __name__ == "__main__":
    main()
