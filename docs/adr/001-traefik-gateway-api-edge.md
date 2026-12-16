---
status: accepted
---

# Traefik serves Gateway API HTTPRoutes as the cluster edge

## Context and Constraints

The ingress-nginx controller is retired. It gets no security patches after
March 2026. Every cluster in this repository routes HTTP(S) through it, or, on
rafag, through Traefik in its ingress-nginx compatibility mode.

Constraints that shape the choice:

- Each cluster is a single kubeadm node with Flannel and iptables kube-proxy.
  There is no LoadBalancer implementation. The edge is a NodePort Service with
  `externalIPs: ${CONTROL_PLANE_IP}` and `externalTrafficPolicy: Local` on
  ports 80/443. Only one controller can own those ports.
- gandazgul and rafag share `infrastructure/` and `apps/`. The owner requires
  both clusters to move together or not at all.
- The owner wants a staged migration that tests every route on the new
  controller before users depend on it.
- Forecastle builds the home dashboard from route annotations.
- Ten deployed apps use the k8s-at-home charts, which were archived in 2022 and
  can only render `Ingress`.

## Decision and Rationale

Routes are Gateway API `HTTPRoute` objects. Traefik v3 is the Gateway API
implementation. One `Gateway` in `kube-system` holds the wildcard certificate
`internal-ingress-cert` on its HTTPS listener, and routes from all namespaces
attach to it. Traefik-specific behavior that the Gateway API standard does not
cover (Basic auth, IP allowlists, request body limits) uses Traefik
`Middleware` objects through `ExtensionRef` filters. Charts that cannot render
an `HTTPRoute` are replaced, mostly with the bjw-s `app-template` chart.

Alternatives evaluated:

- **Native Traefik `Ingress` plus `Middleware`.** This is the smallest change,
  and every current chart supports it. The owner rejected it, because the
  Ingress API is feature-frozen and the archived charts need replacing anyway.
  Gateway API also moves TLS onto the Gateway, so no `tls:` blocks are needed
  per app.
- **Envoy Gateway.** This is the most complete pure Gateway API option. It
  cannot serve legacy `Ingress` objects, so each cluster would have to switch
  every route at once. It also runs an Envoy proxy per Gateway (512Mi request)
  and has a 15 s default request timeout.
- **NGINX Gateway Fabric.** This keeps nginx semantics. Its body limit defaults
  to 1 MB, it ignores HTTPRoute `timeouts`, and it cannot serve legacy
  `Ingress` objects.
- **Keep Traefik's ingress-nginx compatibility provider permanently.** This is
  rafag's current state. It keeps nginx annotation semantics as a translation
  layer, and it cannot express every annotation in use.

Excluded before evaluation:

- **Cilium**, because it replaces Flannel and kube-proxy, which means
  rebuilding the clusters.
- **Istio and kgateway**, because they are too heavy for a single-node home
  cluster.

Traefik is the only evaluated implementation that serves ingress-nginx-class
`Ingress` objects and `HTTPRoute` objects in one process. This is what makes
the staged migration possible: Traefik takes over 80/443 while the old
`Ingress` objects still work, and apps then move to `HTTPRoute` in batches. The
existing edge Service pattern stays unchanged in the chart values. rafag
already runs Traefik.

## Implications

- The Gateway API CRDs are a separate, pinned dependency. Traefik's chart does
  not install them. They must be installed before Traefik and before any route.
- Gateway listener ports are Traefik entrypoint ports (8000/8443), not the
  Service ports (80/443).
- A `Middleware` must be in the same namespace as the `HTTPRoute` that refers
  to it. An invalid `ExtensionRef` makes that rule return HTTP 500, while the
  route status still reports resolved references. Route checks must therefore
  send real requests.
- The Gateway API standard cannot express "client IP OR password". Routes that
  need access control use one mechanism, either Basic auth or an IP allowlist.
- Forecastle 2.x discovers `HTTPRoute` objects and reads the same
  `forecastle.stakater.com/*` annotations.
- The Traefik dashboard is reached through an `HTTPRoute` to the internal
  `api@internal` service. `crossProviderNamespaces` limits this to
  `kube-system`, and an IP allowlist limits access to the LAN.
- Leaving Traefik later means replacing the `ExtensionRef` filters and the
  Traefik `Middleware` objects. The `HTTPRoute`, `Gateway` and listener
  definitions are portable to other conformant implementations.

Revisit this decision if Traefik stops maintaining its Gateway API provider.
Also revisit it if a route needs a feature that Traefik does not support and
another conformant implementation does.
