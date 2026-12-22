"""
Makes the guns the game shows: each one's meshes and the pictures it is painted with.

    blender -b --python make_guns.py -- [--shapes] [--out FOLDER] [id ...]

Into game/Assets/_Project/Resources/Models/Weapons (or FOLDER), for every gun named (or all of them):
<id>.bytes (its meshes, see write()) and <id>Albedo.jpg, <id>Mask.png, <id>Normal.jpg and
<id>Shade.jpg (see gun_finish.py). --shapes stops at a check of the shapes, without painting them.
A gun takes about a minute and a half to paint. The blades, and the plain hands, come from
recoil_models.py.
"""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bpy
import numpy as np

import split_triggers

OUT = os.path.normpath(os.path.join(HERE, "../../game/Assets/_Project/Resources/Models/Weapons"))


def packed(obj):
    """A mesh as the game wants it: (positions, normals, uvs, {zone: indices}), a vertex for every corner that differs."""
    import gun_finish
    mesh = obj.data
    mesh.calc_normals_split()
    mesh.calc_loop_triangles()
    n, t = len(mesh.loops), len(mesh.loop_triangles)
    co = np.empty(len(mesh.vertices) * 3, np.float32)
    mesh.vertices.foreach_get("co", co)
    of = np.empty(n, np.int32)
    mesh.loops.foreach_get("vertex_index", of)
    normal = np.empty(n * 3, np.float32)
    mesh.loops.foreach_get("normal", normal)
    uv = np.empty(n * 2, np.float32)
    mesh.uv_layers.active.data.foreach_get("uv", uv)
    tri = np.empty(t * 3, np.int32)
    mesh.loop_triangles.foreach_get("loops", tri)
    slot = np.empty(t, np.int32)
    mesh.loop_triangles.foreach_get("material_index", slot)
    co, normal, uv = co.reshape(-1, 3)[of], normal.reshape(-1, 3), uv.reshape(-1, 2)
    normal = normal / np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
    # A corner of a face with no area has none: it takes the nearest corner's. (The game refuses a mesh with one missing.)
    none = np.linalg.norm(normal, axis=1) < 0.5
    if none.any():
        good = np.flatnonzero(~none)
        for i in np.flatnonzero(none):
            normal[i] = normal[good[np.argmin(((co[good] - co[i]) ** 2).sum(1))]]
    key = np.concatenate([of[:, None], np.round(normal * 500).astype(np.int32), np.round(uv * 32768).astype(np.int32)], 1)
    _, first, index = np.unique(key, axis=0, return_index=True, return_inverse=True)
    index = index.reshape(-1)
    order = np.argsort(first)                       # in the order the faces use them
    rank = np.empty_like(order)
    rank[order] = np.arange(len(order))
    first, index = first[order], rank[index]
    corners = index[tri].reshape(-1, 3)[:, (0, 2, 1)]
    zones = np.array([gun_finish.zone_of(s) for s in range(slot.max() + 1)])[slot]
    whole = (corners[:, 0] != corners[:, 1]) & (corners[:, 1] != corners[:, 2]) & (corners[:, 0] != corners[:, 2])
    return co[first], normal[first], uv[first], {int(z): corners[whole & (zones == z)] for z in np.unique(zones)}


def write(objects, path):
    """
    RCM4, the guns' format: "RCM4"; uint8 0 (no bones); uint16 mesh count; then per mesh its name,
    pivot (3 floats) and flags (uint8 0); the box its vertices lie in (its low corner and its size, 6
    floats); uint16 vertex count, and per vertex eight int16s: its place in the box (3, unsigned, 65535
    the far side), its normal (3, signed, 32767 to one) and its texture coordinates (2, unsigned); the
    submeshes and the named points as in RCM3.
    """
    out = bytearray(b"RCM4" + struct.pack("<BH", 0, len(objects)))

    def name(text):
        data = text.encode("utf-8")
        return struct.pack("<B", len(data)) + data
    most, triangles = 0, 0
    for obj in objects:
        co, normal, uv, zones = packed(obj)
        assert len(co) < 65536, "%s: %d vertices" % (obj.name, len(co))
        assert uv.min() >= -1e-4 and uv.max() <= 1 + 1e-4, "%s: its layout runs off the picture" % obj.name
        most = max(most, len(co))
        low, size = co.min(0), np.maximum(co.max(0) - co.min(0), 1e-6)
        out += name(obj.name) + struct.pack("<3fB", 0, 0, 0, 0) + struct.pack("<6f", *low, *size) + struct.pack("<H", len(co))
        row = np.empty(len(co), np.dtype([("p", "<u2", 3), ("n", "<i2", 3), ("t", "<u2", 2)]))
        row["p"] = np.round((co - low) / size * 65535)
        row["n"] = np.round(normal * 32767)
        row["t"] = np.round(np.clip(uv, 0, 1) * 65535)
        out += row.tobytes()
        out += struct.pack("<B", len(zones))
        for zone in sorted(zones):
            corners = zones[zone].reshape(-1).astype("<u2")
            triangles += len(corners) // 3
            out += struct.pack("<BI", zone, len(corners)) + corners.tobytes()
        points = obj.get("points", {})
        out += struct.pack("<B", len(points))
        for key in sorted(points.keys()):
            out += name(key) + struct.pack("<6f", *[float(x) for x in points[key]])
    with open(path, "wb") as f:
        f.write(out)
    print("wrote %s: %d meshes, %d triangles, at most %d vertices, %d KB" % (os.path.basename(path), len(objects), triangles, most, len(out) // 1024), flush=True)


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = OUT
    if "--out" in args:
        i = args.index("--out")
        out = os.path.abspath(args[i + 1])
        del args[i:i + 2]
    shapes = "--shapes" in args
    ids = [a for a in args if not a.startswith("--")]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import firearms
    import gun_finish
    import gunsmith
    os.makedirs(out, exist_ok=True)
    for gid in ids or firearms.ids():
        gunsmith.FAULTS.clear()
        gun = firearms.make(gid)
        objects = gun.objects()
        for fault in gunsmith.FAULTS:
            print("CHECK", *fault, flush=True)
        if shapes:
            print("made", gid, "%.3f m2" % gun_finish.surface(objects), flush=True)
        else:
            gun_finish.bake(gid, objects, gun.marks, out, gun.loose)
            path = os.path.join(out, gid + ".bytes")
            write(objects, path)
            split_triggers.pull(path)
        for obj in objects:
            mesh = obj.data
            bpy.data.objects.remove(obj)
            bpy.data.meshes.remove(mesh)
        for image in list(bpy.data.images):
            bpy.data.images.remove(image)


if __name__ == "__main__":
    main()
