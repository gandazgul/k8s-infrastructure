# Flower Shop

Source: https://github.com/gandazgul/flower-shop (MIT).
Play: https://flowers.dumbhome.uk.

The generic overlay runs one Deno server with Recreate updates. JSON saves live
in `configs/flower-shop` on `yasr-volume`; back up this directory. The init
container prepares only this app directory; the server runs as UID/GID 1000
with a read-only root filesystem and no service-account token.

Publish an AMD64 image with Podman to `harbor.dumbhome.uk/library/flower-shop`,
then update the tag and digest in `patches/deployment.yaml`.

## Invitations

`FLOWER_SHOP_AUTH` in `clusters/gandazgul/secrets.env` is the base64 encoding of
an htpasswd file containing the `flowers` user. Run the standard
`infrastructure/setup/configure-cluster.sh gandazgul` workflow after changing it.
The sealed main secret is reflected into default; Flux substitutes the hash
into `flower-shop-auth`. Never commit the plaintext invite or an unsealed hash.

The HTTPS route attaches to the Traefik Gateway in `kube-system`. It sends
requests to Service `flower-shop` on port 8080. Traefik reads the `users` key
in `flower-shop-auth` for Basic auth and limits request bodies to 128 KiB.

The password is required on and off the LAN. Requests with no credentials or
with invalid credentials return HTTP 401 with a `WWW-Authenticate: Basic`
challenge. A forwarded LAN address does not change this. Valid credentials
open the app. An authenticated request above 131072 bytes returns HTTP 413.

LAN DNS still resolves `flowers.dumbhome.uk` to `10.1.1.2`. External DNS
still uses a proxied CNAME to `gandazgul.clusters.dumbhome.uk`.
