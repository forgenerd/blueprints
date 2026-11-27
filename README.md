# forgenerd blueprints

One-click app blueprints for [forgenerd](https://github.com/forgenerd/forgenerd). Each
blueprint is a small YAML file that forgenerd turns into a Compose app: databases stay on
the private network, web apps are served on their own domain.

forgenerd downloads the bundled catalog, so new and updated blueprints reach every
server without a forgenerd release:

```
https://github.com/forgenerd/blueprints/releases/download/catalog/catalog.json
```

It is rebuilt from `main` on every push. forgenerd checks every blueprint against its
own Compose rules before listing or deploying it, so a blueprint can never do more than
a Compose file pasted into the panel.

## Layout

| Path | What |
| :--- | :--- |
| `apps/<id>.yml` | One blueprint per file; the file name is its id |
| `logos/<id>.png` | Its logo, at most 128x128 and 32 KiB |
| `scripts/check.py` | Validates blueprints (CI runs it on every pull request) |
| `scripts/build_catalog.py` | Bundles everything into `catalog.json` |
| `scripts/optimize_logo.py` | Shrinks a logo to the size limits |

## Blueprint format

```yaml
id: uptime-kuma                 # lowercase DNS label, same as the file name
name: Uptime Kuma
category: Monitoring            # one of the categories below
description: Status monitoring with notifications and public status pages.
service: uptime-kuma            # Compose service that receives traffic
port: 3001                      # port that service listens on
expose: true                    # serve on <app>.<root domain>; omit for internal services
image: louislam/uptime-kuma     # main image; its tag is editable when deploying
image_tag: '2'                  # pinned version (never latest)
env:                            # settings shown in the deploy form, in this order
  ADMIN_PASSWORD: { description: Password for the admin user, generate: true }
  PUBLIC_URL: { value: '{url}', description: Public URL, secret: false }
connection: http://{host}:3001  # optional, shown after deploying (databases)
compose: |
  services:
    uptime-kuma:
      image: louislam/uptime-kuma:${IMAGE_TAG}
      volumes:
        - data:/app/data
  volumes:
    data:
```

Settings (`env`):

- `value`: the default. `{url}` becomes the app's public URL (`expose: true` only).
- `generate: true`: a random 32-character secret, created at deploy time and shown once.
- No `value` and no `generate`: required, the user must fill it in.
- `secret` defaults to true (stored encrypted, never shown again); set `secret: false` for
  plain settings such as user names and URLs.

Every setting is passed to Compose for `${NAME}` interpolation, and the Compose file
must only use settings it defines (plus `${IMAGE_TAG}`). Write `$${NAME}` for a literal
`$` that the container's own shell expands, e.g. in health checks.

Categories: Databases, Monitoring, Analytics, Automation, Development, Productivity,
Communication, Media, Files, Websites, Business, Security, Admin tools, Games, Other.

## Compose rules

forgenerd runs these stacks on a shared server, so the Compose file may not:

- mount host paths, the Docker socket or devices; use named volumes declared under
  top-level `volumes`;
- use `build`, `env_file`, `extends`, `secrets` or `configs` (they read host files);
- use `privileged`, `cap_add`, `security_opt`, `network_mode`, `pid`, `ipc` or other host
  namespaces;
- set `container_name` or `forgenerd.*` labels, or declare `external` volumes or networks;
- publish `ports`: traffic reaches the app through forgenerd's proxy (HTTP/HTTPS only).

## Adding a blueprint

1. Write `apps/<id>.yml`. Pin `image_tag` to the latest stable release, and check
   the image's documentation for its environment variables and data directories.
2. Add a logo: `python scripts/optimize_logo.py <source image> logos/<id>.png`.
3. Run `python scripts/check.py apps/<id>.yml` (needs PyYAML, Pillow for logos and
   Docker for `docker compose config`).
4. Open a pull request.

## License

Apache License 2.0. See [NOTICE](NOTICE) for attributions.
