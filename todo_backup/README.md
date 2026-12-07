# Daily backup of the todo database (GKE)

A CronJob in the namespace `project` that once a day (03:00 UTC) dumps the todo database with `pg_dump` and saves it
to the Cloud Storage bucket `dwk-todo-backups-846187530808` (europe-north1) as `todo-<UTC time>.sql.gz`.

One pod, two steps sharing an `emptyDir` volume:

1. init container `pg-dump` (`postgres:18.7-alpine`, the same version as the server): `pg_dump | gzip`, with the
   same connection settings as the todo backend (ConfigMap `todo-backend-config`, Secret `todo-postgres`);
2. container `upload` (`google-cloud-cli:594.0.0-alpine`): uploads the file with one call to the Cloud Storage JSON
   API (`gcloud auth print-access-token` gives the token).

| File | What |
|---|---|
| `kustomization.yaml` | the three manifests, namespace `project` |
| `manifests/serviceaccount.yaml` | Kubernetes service account `todo-backup` |
| `manifests/configmap.yaml` | `BUCKET` |
| `manifests/cronjob.yaml` | the CronJob |

This is not part of `../project` (which the pipeline deploys to every branch): only the main environment is backed up.

## Permission to write to the bucket: Workload Identity Federation for GKE, no key

The cluster was created with `--workload-pool=<project id>.svc.id.goog`. Then a pod running as a Kubernetes service
account gets a Google identity of its own, and IAM roles can be given to it directly. The only grant is
`roles/storage.objectCreator` on this one bucket, to the Kubernetes service account `todo-backup` in the namespace
`project`:

```sh
gcloud storage buckets create gs://dwk-todo-backups-846187530808 --location=europe-north1 \
  --default-storage-class=STANDARD --uniform-bucket-level-access --public-access-prevention
gcloud storage buckets add-iam-policy-binding gs://dwk-todo-backups-846187530808 --role=roles/storage.objectCreator \
  --member=principal://iam.googleapis.com/projects/846187530808/locations/global/workloadIdentityPools/project-21820242-8bc2-415e-928.svc.id.goog/subject/ns/project/sa/todo-backup
```

So there is no service account key to store anywhere, and the job can only add backups: it cannot read, overwrite or
delete them. (`gcloud storage cp` would also need `storage.objects.get`, which is why the upload uses the JSON API.)

## Deploy and test

```sh
kubectl apply -k .
kubectl create job -n project --from=cronjob/todo-backup-cronjob todo-backup-manual   # run it now
kubectl logs -n project job/todo-backup-manual -c upload      # ... Uploaded gs://.../todo-2026-...sql.gz
gcloud storage ls -l gs://dwk-todo-backups-846187530808/
kubectl delete job -n project todo-backup-manual
```

Restore (into an empty database):

```sh
gcloud storage cat gs://dwk-todo-backups-846187530808/<file>.sql.gz | gunzip \
  | kubectl exec -i -n project todo-postgres-ss-0 -- psql -U todo -d todo
```
