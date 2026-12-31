# Paperless chart

Flux loads this chart from `./charts/paperless` in its `k8s-infrastructure`
GitRepository. The chart keeps Paperless and Redis in one release. Its
subcharts are bundled so that rendering the release does not require a chart
repository. Bump the version in `Chart.yaml` when the chart or a bundled
subchart changes.

| Archive | Source | Archive SHA-256 |
| --- | --- | --- |
| `charts/app-template-5.4.0.tgz` | The [shared app-template OCI digest](../../infrastructure/kube-system/repos/OCIAppTemplate.yaml) | `7081650bdbbb0876f4b0c2a2ea0bcb76c3ce8687783deeece6f46303e057b1f8` |
| `charts/redis-15.7.6.tgz` | The `paperless/charts/redis` directory from the installed Paperless `8.6.0` Flux chart artifact, repacked with `helm package` | `a9f2b1eaa6d91820a1e67ad0910b2cf654169bc2251540caa4347b2a78351f58` |

The source Paperless artifact has SHA-256
`21181843aacda32a3044f4e1bc72b09913513f8936cd1ae1f03ed71df06f2baa`.
The Redis package includes Bitnami's original files and notices. See
[Apache License 2.0](LICENSE-bitnami.md). The app-template archive includes
its own license.

Do not upgrade Redis as part of a route change. Check the Redis StatefulSet,
claim template, configuration and Service selectors against the installed
release before changing either subchart. See the [operations guide](../../docs/traefik-operations.md#resilio-paperless-and-redis-offline-check).
