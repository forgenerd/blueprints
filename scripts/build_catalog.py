"""Bundle every blueprint and its logo into one catalog.json for forgenerd to download.

usage: python3 scripts/build_catalog.py <output catalog.json>
"""
import base64, json, os, sys

import yaml

SCHEMA = 1

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
blueprints = []
for name in sorted(os.listdir(os.path.join(root, "apps"))):
    if not name.endswith(".yml"):
        continue
    with open(os.path.join(root, "apps", name)) as f:
        bp = yaml.safe_load(f)
    with open(os.path.join(root, "logos", f"{bp['id']}.png"), "rb") as f:
        bp["logo"] = "data:image/png;base64," + base64.b64encode(f.read()).decode()
    blueprints.append(bp)

with open(sys.argv[1], "w") as f:
    json.dump({"schema": SCHEMA, "blueprints": blueprints}, f, separators=(",", ":"))  # keep key order: settings show in file order
print(f"{len(blueprints)} blueprints -> {sys.argv[1]} ({os.path.getsize(sys.argv[1]) // 1024} KiB)")
