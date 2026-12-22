"""
Fetches the free models and skies the battlefield is dressed with, from Poly Haven (CC0).

    python3 fetch.py FILES/ph
"""
import json, os, subprocess, sys

MODELS = "Barrel_01 barrel_03 old_tyre moon_rock_01 moon_rock_03 moon_rock_05 moon_rock_07 old_military_crate wooden_military_crate".split()
SKIES = ["belfast_sunset_puresky"]


def get(url, out):
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if not os.path.exists(out): subprocess.run(["curl", "-sf", "--retry", "3", "-A", "asset-fetch", "-o", out, url], check=True)
    return out


if __name__ == "__main__":
    to = sys.argv[1]
    files = lambda name: json.load(open(get("https://api.polyhaven.com/files/" + name, os.path.join(to, "info", name + ".json"))))
    for name in MODELS:
        d = files(name)["gltf"]["1k"]["gltf"]
        get(d["url"], os.path.join(to, "models", name, name + ".gltf"))
        for path, part in d["include"].items(): get(part["url"], os.path.join(to, "models", name, path))
        print(name)
    for name in SKIES:
        get(files(name)["hdri"]["4k"]["hdr"]["url"], os.path.join(to, "sky", name + ".hdr"))
        print(name)
