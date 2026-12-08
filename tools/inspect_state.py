import json
import os
import sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
path = os.path.join(root, "data", "state.json")
d = json.load(open(path, encoding="utf-8"))
print("options:", d.get("options"))
for f in d.get("fences", []):
    print(f"  {f['title']:<8} rule={f['rule']:<9} preset={f['preset']:<7} "
          f"geo=({f['x']},{f['y']},{f['w']},{f['h']}) items={len(f['items'])}")
    for p in f["items"][:4]:
        print("      -", os.path.basename(p))
print("ignored:", len(d.get("ignored", [])))
log = os.path.join(root, "data", "error.log")
if os.path.exists(log):
    print("--- error.log tail ---")
    print("".join(open(log, encoding="utf-8").readlines()[-40:]))
