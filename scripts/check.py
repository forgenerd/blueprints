"""Check blueprints: schema, Compose policy, interpolation, logo and image tags.

usage: python3 scripts/check.py [apps/<id>.yml ...]   (default: every blueprint)

The Compose rules mirror forgenerd's own (src/validate/compose.rs), which checks every
blueprint again before listing or deploying it. This also runs what forgenerd cannot:
`docker compose config` and a lookup that every image tag exists in its registry.
"""
import json, os, re, subprocess, sys, urllib.request, urllib.error

import yaml

CATEGORIES = ["Databases", "Monitoring", "Analytics", "Automation", "Development", "Productivity",
              "Communication", "Media", "Files", "Websites", "Business", "Security", "Admin tools",
              "Games", "Other"]
FORBIDDEN = ["build", "extends", "env_file", "container_name", "network_mode", "pid", "ipc", "uts",
             "userns_mode", "cgroup", "cgroup_parent", "devices", "device_cgroup_rules", "cap_add",
             "security_opt", "runtime", "volumes_from", "external_links", "secrets", "configs"]
MOVING_TAGS = {"latest", "stable", "main", "master", "nightly", "edge", "beta", "dev", "develop", "release"}
DNS = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")
ENV_KEY = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_tag_cache = {}


def registry_tag_exists(ref):
    """True/False for image:tag on its registry; None when the registry could not be asked."""
    if ref in _tag_cache:
        return _tag_cache[ref]
    name, _, tag = ref.rpartition(":")
    if "/" in tag or not name:
        name, tag = ref, "latest"
    first = name.split("/")[0]
    if "." in first or ":" in first or first == "localhost":
        registry, repo = first, name[len(first) + 1:]
    else:
        registry, repo = "registry-1.docker.io", name if "/" in name else f"library/{name}"
    if registry == "docker.io":
        registry = "registry-1.docker.io"
    url = f"https://{registry}/v2/{repo}/manifests/{tag}"
    accept = ", ".join([
        "application/vnd.oci.image.index.v1+json", "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.docker.distribution.manifest.v2+json"])

    def head(token=None):
        req = urllib.request.Request(url, method="HEAD", headers={"Accept": accept})
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        return urllib.request.urlopen(req, timeout=20)

    result = None
    try:
        head()
        result = True
    except urllib.error.HTTPError as e:
        if e.code == 401 and "Bearer" in (e.headers.get("WWW-Authenticate") or ""):
            params = dict(re.findall(r'(\w+)="([^"]*)"', e.headers["WWW-Authenticate"]))
            q = f"{params['realm']}?service={params.get('service', '')}&scope=repository:{repo}:pull"
            try:
                token = json.load(urllib.request.urlopen(q, timeout=20))
                token = token.get("token") or token.get("access_token")
                head(token)
                result = True
            except urllib.error.HTTPError as e2:
                result = False if e2.code in (401, 403, 404) else None
            except Exception:
                result = None
        elif e.code == 404:
            result = False
    except Exception:
        result = None
    _tag_cache[ref] = result
    return result


def check(root, path):
    errors = []
    err = errors.append
    try:
        bp = yaml.safe_load(open(path))
    except Exception as e:
        return [f"invalid YAML: {e}"]
    if not isinstance(bp, dict):
        return ["not a mapping"]
    stem = os.path.basename(path)[:-4]
    for field in ["id", "name", "category", "description", "service", "port", "image", "image_tag", "compose"]:
        if field not in bp:
            err(f"missing `{field}`")
    if errors:
        return errors
    allowed = {"id", "name", "category", "description", "expose", "service", "port", "image",
               "image_tag", "env", "connection", "compose"}
    for key in bp:
        if key not in allowed:
            err(f"unknown field `{key}`")
    # forgenerd reads these as strings: an unquoted tag like 2026.03 is a YAML number.
    for field in ["id", "name", "category", "description", "service", "image", "image_tag", "compose"]:
        if not isinstance(bp[field], str):
            err(f"`{field}` must be a string (quote it)")
    for key, spec in (bp.get("env") or {}).items() if isinstance(bp.get("env"), dict) else []:
        for f in ("value", "description"):
            if isinstance(spec, dict) and f in spec and not isinstance(spec[f], str):
                err(f"env `{key}` {f} must be a string (quote it)")
    if bp["id"] != stem:
        err(f"id `{bp['id']}` must match the file name `{stem}`")
    if not DNS.match(str(bp["id"])):
        err("id must be a lowercase DNS label")
    if bp["category"] not in CATEGORIES:
        err(f"category `{bp['category']}` must be one of {CATEGORIES}")
    if not isinstance(bp["port"], int) or not 1 <= bp["port"] <= 65535:
        err("port must be 1-65535")
    if not isinstance(bp.get("expose", False), bool):
        err("expose must be true or false")
    if len(str(bp["description"])) > 240:
        err("description is longer than 240 characters")
    tag = str(bp["image_tag"])
    if tag.lower() in MOVING_TAGS or tag.lower().startswith("latest"):
        err(f"image_tag `{tag}` moves; pin a version")
    env = bp.get("env") or {}
    if not isinstance(env, dict):
        err("env must be a mapping")
        env = {}
    for key, spec in env.items():
        if not ENV_KEY.match(key):
            err(f"env key `{key}` is not a valid variable name")
        if not isinstance(spec, dict):
            err(f"env `{key}` must be a mapping")
            continue
        for k in spec:
            if k not in ("value", "description", "generate", "secret"):
                err(f"env `{key}`: unknown field `{k}`")
        if not spec.get("description"):
            err(f"env `{key}` needs a description")
        if spec.get("generate") and spec.get("value") is not None:
            err(f"env `{key}`: generate and value are exclusive")
        if "{url}" in str(spec.get("value") or "") and not bp.get("expose"):
            err(f"env `{key}` uses {{url}} but the app is not exposed")
        if spec.get("value") is not None and not isinstance(spec.get("value"), str):
            err(f"env `{key}`: value must be a quoted string")
    compose = str(bp["compose"])
    for m in re.finditer(r"(?<!\$)\$\{([^}]*)\}", compose):
        var = m.group(1)
        if var != "IMAGE_TAG" and var not in env:
            err(f"compose uses ${{{var}}}, which env does not define")
    for key in env:
        if f"${{{key}}}" not in compose:
            err(f"env `{key}` is never used in compose")
    if f"{bp['image']}:${{IMAGE_TAG}}" not in compose:
        err(f"the main image must be written `image: {bp['image']}:${{IMAGE_TAG}}`")
    for m in re.finditer(r"\$\{([^}]*)\}", str(bp.get("connection") or "")):
        if m.group(1) not in env:
            err(f"connection uses ${{{m.group(1)}}}, which env does not define")

    # Compose policy on the YAML as written (src/validate/compose.rs check_raw).
    try:
        doc = yaml.safe_load(compose)
    except Exception as e:
        return errors + [f"compose is invalid YAML: {e}"]
    for key in doc:
        if key not in ("services", "volumes", "networks", "version") and not str(key).startswith("x-"):
            err(f"compose: top-level `{key}` is not allowed")
    services = doc.get("services") or {}
    if bp["service"] not in services:
        err(f"main service `{bp['service']}` is not in compose")
    for name, svc in services.items():
        if not DNS.match(str(name)):
            err(f"service name `{name}` must be a lowercase DNS label")
        svc = svc or {}
        for key in FORBIDDEN:
            if key in svc:
                err(f"service `{name}`: `{key}` is not allowed")
        if svc.get("privileged"):
            err(f"service `{name}`: privileged is not allowed")
        if "ports" in svc:
            err(f"service `{name}`: drop `ports` (forgenerd strips them; traffic enters through Caddy)")
        if not svc.get("image"):
            err(f"service `{name}` needs an image")
    for kind, keys, driver in (("volumes", {"driver", "labels"}, "local"),
                               ("networks", {"driver", "labels", "internal", "ipam", "enable_ipv6"}, "bridge")):
        for name, spec in (doc.get(kind) or {}).items():
            if spec is None:
                continue
            for k in spec:
                if k not in keys:
                    err(f"{kind} `{name}`: `{k}` is not allowed")
            if spec.get("driver") not in (None, driver):
                err(f"{kind} `{name}`: only the {driver} driver is allowed")

    # Interpolate like a deploy does and check the normalized result.
    values = {"IMAGE_TAG": tag}
    for key, spec in env.items():
        values[key] = str(spec.get("value") or "Gen3rated0Value0For0Checks0000000").replace(
            "{url}", "https://demo.example.com")
    proc = subprocess.run(
        ["docker", "compose", "-p", f"bpcheck-{stem}", "-f", "-", "config", "--format", "json"],
        input=compose, env={"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", "/tmp"), **values},
        capture_output=True, text=True)
    if proc.returncode:
        err(f"docker compose config failed: {proc.stderr.strip()[:300]}")
    else:
        norm = json.loads(proc.stdout)
        declared = set((norm.get("volumes") or {}).keys())
        for name, svc in norm["services"].items():
            for v in svc.get("volumes") or []:
                if v["type"] == "volume" and v.get("source") and v["source"] not in declared:
                    err(f"service `{name}`: volume `{v['source']}` is not declared")
                elif v["type"] not in ("volume", "tmpfs"):
                    err(f"service `{name}`: {v['type']} mounts are not allowed")
            if any(str(k).startswith("forgenerd.") for k in (svc.get("labels") or {})):
                err(f"service `{name}`: forgenerd.* labels are reserved")
            image = svc.get("image", "")
            exists = registry_tag_exists(image)
            if exists is False:
                err(f"image `{image}` was not found in its registry")
            elif exists is None:
                err(f"could not confirm image `{image}` exists (registry unreachable); retry")

    logo = os.path.join(root, "logos", f"{stem}.png")
    if not os.path.isfile(logo):
        err(f"missing logo logos/{stem}.png")
    else:
        data = open(logo, "rb").read()
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            err("logo is not a PNG")
        elif len(data) > 32 * 1024:
            err(f"logo is {len(data)} bytes (max 32 KiB); run scripts/optimize_logo.py")
        elif int.from_bytes(data[16:20], "big") > 256 or int.from_bytes(data[20:24], "big") > 256:
            err("logo is larger than 256x256; run scripts/optimize_logo.py")
    return errors


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    files = sys.argv[1:] or sorted(
        os.path.join(root, "apps", f) for f in os.listdir(os.path.join(root, "apps"))
        if f.endswith(".yml"))
    bad = 0
    for path in files:
        errors = check(root, path)
        name = os.path.basename(path)
        if errors:
            bad += 1
            print(f"FAIL {name}")
            for e in errors:
                print(f"     - {e}")
        else:
            print(f"ok   {name}")
    print(f"{len(files) - bad}/{len(files)} passed")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
