# Outline wiki

The homelab wiki runs at [wiki.dumbhome.uk](https://wiki.dumbhome.uk) on the
home network. Sign in with an email link. A workspace admin can invite other
users and give them access to the collections they need.

## Publish Markdown from a terminal

Install [Breee/outline-cli v1.1.7](https://github.com/Breee/outline-cli/releases/tag/v1.1.7)
for your OS and architecture and put the `outline` executable on your PATH.
In Outline, create an API key under **Settings → API Keys** using an account
with write access to the collection. Keep the key in your local keyring or
your CI secret store.

For a local terminal, the CLI can store the URL in its config file and the key
in the OS keyring. This Bash example reads the key without echoing it.

```bash
outline config set server_url https://wiki.dumbhome.uk
read -rs -p 'Outline API key: ' outline_token
printf '\n'
outline config set api_token "$outline_token"
unset outline_token
outline auth check
outline get collections
```

Run the push from any project checkout. Use the collection's UUID from
`outline get collections` if names are ambiguous.

```bash
outline push --collection-id RunWield --path ./docs/example.md --diff
```

The CLI accepts a single Markdown file or a directory. It looks up existing
documents by title and updates their content. Keep titles stable for pages you
publish from Git and review the diff before confirming. For CI, set
`OUTLINE_SERVER_URL` and inject `OUTLINE_API_TOKEN` from your secret store.
The runner must be able to reach the wiki. Add `--yes` to skip confirmation.

## Deployment

The home cluster's [app definition](../apps/Outline.yaml) provisions a
CloudNativePG database and points Flux at the
[Outline overlay](../apps/generic/overlays/outline). The overlay runs one
Outline replica and a loopback-only Redis sidecar. PostgreSQL, uploads, and
Redis use separate hostpath claims. The nginx ingress uses the existing
wildcard TLS certificate.

`OUTLINE_SECRET_KEY` and `OUTLINE_UTILS_SECRET` come from the cluster's
`outline-credentials` sealed secret. Keep the original keys for restores. Email sign-in uses the existing
Gmail SMTP account.

[CLI publishing reference](https://breee.github.io/outline-cli/docs/pushing/)
