"""
Takes each gun's trigger out of its body as a part of its own, "<gun>.Trigger", so that it can be
pulled. It is modelled as a separate piece already (firearms.trigger), but written with the rest.
Run on the files make_guns.py writes; one that has its trigger as a part already is left alone.

    python3 art/blender/split_triggers.py game/Assets/_Project/Resources/Models/Weapons/*.bytes

The part turns about a pin just inside the frame, by enough to bring the finger back a few
millimetres. A gun with two triggers gives up the one the finger is on.
"""
import os, struct, sys
import numpy as np

VERTEX = np.dtype([("p", "<u2", 3), ("n", "<i2", 3), ("t", "<u2", 2)])
TURN = 15.0         # degrees, all the way back


def name(text):
    data = text.encode()
    return struct.pack("<B", len(data)) + data


def pull(path):
    b = open(path, "rb").read()
    assert b[:4] == b"RCM4", path
    at, meshes = 7, []
    count, = struct.unpack_from("<H", b, 5)
    for _ in range(count):
        start = at
        title = b[at + 1:at + 1 + b[at]].decode()
        at += 1 + b[at]
        head = b[at:at + 13]                    # pivot and flags
        at += 13
        box = np.array(struct.unpack_from("<6f", b, at)); at += 24
        n, = struct.unpack_from("<H", b, at); at += 2
        rows = np.frombuffer(b[at:at + 16 * n], VERTEX).copy(); at += 16 * n
        zones = []
        many = b[at]; at += 1
        for _ in range(many):
            zone, c = struct.unpack_from("<BI", b, at); at += 5
            zones.append((zone, np.frombuffer(b[at:at + 2 * c], "<u2").reshape(-1, 3).astype(np.int64))); at += 2 * c
        points_at, many = at, b[at]; at += 1
        points = {}
        for _ in range(many):
            key = b[at + 1:at + 1 + b[at]].decode(); at += 1 + b[at]
            points[key] = struct.unpack_from("<6f", b, at); at += 24
        meshes.append(dict(title=title, head=head, box=box, rows=rows, zones=zones, points=b[points_at:at], named=points, raw=b[start:at]))
    assert at == len(b), path

    body = meshes[0]
    if any(m["title"].endswith(".Trigger") for m in meshes): return "has one already"
    if "Trigger" not in body["named"]: return "no trigger"
    co = body["box"][:3] + body["rows"]["p"] / 65535.0 * body["box"][3:]
    # What hangs together: corners in the same place are the same corner, whatever their normals.
    _, weld = np.unique(np.round(co * 20000).astype(np.int64), axis=0, return_inverse=True)
    weld = weld.ravel()
    parent = np.arange(weld.max() + 1)

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    corners = np.concatenate([t for _, t in body["zones"]])
    for a, c, d in weld[corners]:
        a, c, d = root(a), root(c), root(d)
        parent[c] = a
        parent[root(d)] = a
    label = np.array([root(i) for i in weld])
    finger = np.array(body["named"]["Trigger"][:3])
    best = None
    for piece in np.unique(label):
        own = co[label == piece]
        low, high = own.min(0), own.max(0)
        size = high - low
        near = np.linalg.norm(np.clip(finger, low, high) - finger)
        if near < 0.004 and size[1] < 0.034 and size[0] < 0.016 and size[2] < 0.020 and size[1] > 0.010 and (best is None or near < best[0]):
            best = (near, piece, low, high)
    if best is None: return "NOT FOUND"
    _, piece, low, high = best
    mine = label == piece

    def part(keep, title, head, points):
        order = np.flatnonzero(keep)
        index = np.full(len(keep), -1); index[order] = np.arange(len(order))
        xyz = co[order]
        lo, size = xyz.min(0), np.maximum(xyz.max(0) - xyz.min(0), 1e-6)
        rows = body["rows"][order].copy()
        rows["p"] = np.round((xyz - lo) / size * 65535)
        out = name(title) + head + struct.pack("<6f", *lo, *size) + struct.pack("<H", len(order)) + rows.tobytes()
        zones = [(z, index[t[keep[t[:, 0]]]]) for z, t in body["zones"]]
        zones = [(z, t) for z, t in zones if len(t)]
        out += struct.pack("<B", len(zones))
        for z, t in zones: out += struct.pack("<BI", z, t.size) + t.astype("<u2").tobytes()
        return out + points
    # The pin: just inside the frame, over the trigger's own top.
    pin = (0.0, high[1] - 0.0015, float((co[mine & (co[:, 1] > high[1] - 0.004)][:, 2]).mean()))
    points = struct.pack("<B", 2) + name("Travel") + struct.pack("<6f", 0, 0, 0, 1, 0, 0) + name("Pivot") + struct.pack("<6f", *pin, TURN, 0, 0)
    pieces = [part(~mine, body["title"], body["head"], body["points"])] + [m["raw"] for m in meshes[1:]] + [part(mine, body["title"] + ".Trigger", body["head"], points)]
    with open(path, "wb") as f: f.write(b"RCM4" + struct.pack("<BH", b[4], len(pieces)) + b"".join(pieces))
    return "%d corners, %s mm, pin at %s mm" % (mine.sum(), np.round((high - low) * 1000, 1), np.round(np.array(pin) * 1000, 1))


if __name__ == "__main__":
    for path in sys.argv[1:]: print("%-24s %s" % (os.path.basename(path), pull(path)))
