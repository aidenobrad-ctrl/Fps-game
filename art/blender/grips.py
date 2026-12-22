"""
How the hands hold every weapon: each grip worked out against that weapon's own surface.

A grip starts from where a hand would come from (a palm facing the pistol grip, the underside of
a handguard, a magazine) and is then settled: the palm is brought up until it lies on the
surface, and every finger is closed joint by joint until it touches, as a real hand closes. A
search round the starting place keeps the hand that lies closest without going in. The finger on
the trigger is bent until its pad lies on that weapon's trigger.

The poses are the hand's wrist and fifteen joint rotations in the weapon's frame (glove.py has
the hand's own frame). The left hand is solved as a right hand on the weapon's mirror image.

holds.py says which holds each weapon needs, and packs them for the game (Handling.bytes).
"""
import math, struct
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree
import glove
from glove import BONES, FINGERS, INDEX, rotation

MIRROR = np.diag([-1.0, 1.0, 1.0])
JOINTS = BONES[2:]
# Leather gives: contact is this far into the glove's surface, so nothing seems to hover.
PRESS = 0.0007


# ---------------------------------------------------------------------------- surfaces

def fused(objects, voxel=0.0013, matrices=None):
    """Closed, overlapping pieces fused into one outer surface: (vertices, triangles)."""
    import bmesh
    bm = bmesh.new()
    for k, obj in enumerate(objects):
        n = len(bm.verts)
        bm.from_mesh(obj.data)
        if matrices is not None and matrices[k] is not None:
            bm.verts.ensure_lookup_table()
            m = Matrix(matrices[k].tolist())
            for v in bm.verts[n:]:
                v.co = m @ v.co
    mesh = bpy.data.meshes.new("fused")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.clear()
    obj = bpy.data.objects.new("fused", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new("remesh", 'REMESH')
    mod.mode = 'VOXEL'
    mod.voxel_size = voxel
    out = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    verts = np.array([v.co[:] for v in out.vertices])
    out.calc_loop_triangles()
    tris = np.array([t.vertices[:] for t in out.loop_triangles])
    obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh_clear()
    bpy.data.objects.remove(obj)
    bpy.data.meshes.remove(mesh)
    return verts, tris


class Solid:
    """
    A surface to hold: how far a point is outside it (negative inside). Sampled on a fine grid
    round the hold, so that thousands of tries can be asked for in a moment.
    """
    CELL = 0.002

    def __init__(self, pieces, centre, reach=0.135):
        """pieces: [(vertices, triangles)], each closed and facing out. centre: the middle of the hold."""
        self.trees = [BVHTree.FromPolygons(v.tolist(), t.tolist()) for v, t in pieces if len(t)]
        coarse = 4
        n = int(math.ceil(2 * reach / self.CELL / coarse)) * coarse + 1
        self.low = np.array(centre, float) - (n - 1) * self.CELL / 2
        self.n = n
        # Coarsely everywhere, then exactly near the surface.
        ax = np.arange(0, n, coarse)
        cg = np.stack(np.meshgrid(ax, ax, ax, indexing="ij"), -1).reshape(-1, 3) * self.CELL + self.low
        cd = self.exact(cg, far=0.4).reshape(len(ax), len(ax), len(ax))
        grid = cd
        for axis in range(3):
            i = np.arange(n) / coarse
            i0 = np.minimum(i.astype(int), len(ax) - 2)
            t = (i - i0).reshape([-1 if k == axis else 1 for k in range(3)])
            grid = np.take(grid, i0, axis) * (1 - t) + np.take(grid, i0 + 1, axis) * t
        near = np.argwhere(np.abs(grid) < self.CELL * coarse * 1.05 + 0.002)
        grid[near[:, 0], near[:, 1], near[:, 2]] = self.exact(near * self.CELL + self.low, far=0.05)
        self.flat = grid.astype(np.float32).ravel()
        self.low32 = self.low.astype(np.float32)

    def exact(self, points, far=0.05):
        out = np.full(len(points), far)
        points = points.tolist()
        for tree in self.trees:
            find = tree.find_nearest
            for i, p in enumerate(points):
                hit = find(p, abs(out[i]) if out[i] > 0 else far)
                if hit[0] is None:
                    continue
                loc, n, _, d = hit
                inside = (p[0] - loc[0]) * n[0] + (p[1] - loc[1]) * n[1] + (p[2] - loc[2]) * n[2] < 0
                value = -d if inside else d
                if value < out[i]:
                    out[i] = value
        return out

    def distance(self, points, far=0.05):
        """points: (..., 3)."""
        shape = points.shape[:-1]
        g = (points.reshape(-1, 3).astype(np.float32) - self.low32) / np.float32(self.CELL)
        c = np.clip(g, 0, self.n - 1.001)
        away = np.abs(g - c).max(axis=1) * np.float32(self.CELL)
        i = c.astype(np.int32)
        t = c - i
        k = (i[:, 0] * self.n + i[:, 1]) * self.n + i[:, 2]
        G, n, nn = self.flat, self.n, self.n * self.n
        tx, ty, tz = t[:, 0], t[:, 1], t[:, 2]
        def along(j):
            low = G[j]
            return low + (G[j + 1] - low) * tz
        def across(j):
            low = along(j)
            return low + (along(j + n) - low) * ty
        low = across(k)
        d = low + (across(k + nn) - low) * tx
        return np.minimum(d + away, np.float32(far)).reshape(shape)


def mirrored(piece):
    v, t = piece
    return v * np.array([-1.0, 1.0, 1.0]), t[:, ::-1]


# ---------------------------------------------------------------------------- the hand, sampled

def turns(axis, degrees):
    """Rotations about one axis by an array of angles: (..., 3, 3)."""
    a = np.array(axis[:], dtype=np.float64)
    a /= np.linalg.norm(a)
    k = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]])
    r = np.radians(np.asarray(degrees, dtype=np.float32))[..., None, None]
    return np.eye(3, dtype=np.float32) + np.sin(r) * k.astype(np.float32) + (1 - np.cos(r)) * (k @ k).astype(np.float32)


class Finger:
    """One finger's points that matter for contact, ready to be posed many ways at once."""

    def __init__(self, rig, name, ids, links):
        s = rig.s
        self.name = name
        bones = [INDEX["Wrist"]] + [INDEX[name + str(k)] for k in (1, 2, 3)]
        self.pivots = [np.array(s.joint[name + str(k)][:]) for k in (1, 2, 3)]
        self.axes = [np.array(s.axis[name + str(k)][:]) for k in (1, 2, 3)]
        self.link = np.array(links)
        # Every point as a weighing of the wrist's frame and the three joints': (points, 4 x (x y z 1)).
        n = len(ids)
        self.basis = np.zeros((n, 16), np.float32)
        for i, v in enumerate(ids):
            w = {rig.b0[v]: 1 - rig.w1[v]}
            if rig.b1[v] != rig.b0[v]:
                w[rig.b1[v]] = rig.w1[v]
            w = {b: x for b, x in w.items() if b in bones}
            total = sum(w.values())
            for b, x in w.items():
                j = bones.index(b)
                pivot = np.zeros(3) if j == 0 else self.pivots[j - 1]
                self.basis[i, j * 4:j * 4 + 3] = (rig.verts[v] - pivot) * x / total
                self.basis[i, j * 4 + 3] = x / total

    def frames(self, a):
        """a: (..., 4) degrees. Each joint's rotation and place in the hand's frame, stacked (..., 16, 3) for points."""
        if self.name == "Thumb":
            r1 = turns((0.12, 0.15, 1.0), a[..., 0]) @ turns((0.1, 1.0, 0.0), a[..., 1])
        else:
            r1 = turns((0, 1, 0), a[..., 0]) @ turns(self.axes[0], a[..., 1])
        r2 = r1 @ turns(self.axes[1], a[..., 2])
        r3 = r2 @ turns(self.axes[2], a[..., 3])
        p1 = np.broadcast_to(self.pivots[0].astype(np.float32), r1.shape[:-1])
        p2 = p1 + r1 @ (self.pivots[1] - self.pivots[0]).astype(np.float32)
        p3 = p2 + r2 @ (self.pivots[2] - self.pivots[1]).astype(np.float32)
        out = np.zeros(r1.shape[:-2] + (16, 3), np.float32)
        out[..., 0:3, :] = np.eye(3)
        for j, (r, p) in enumerate(((r1, p1), (r2, p2), (r3, p3)), 1):
            out[..., j * 4:j * 4 + 3, :] = np.swapaxes(r, -1, -2)
            out[..., j * 4 + 3, :] = p
        return out

    def points(self, a):
        return self.basis @ self.frames(a)


def world(points, wrists):
    """(K, ..., 3) hand-frame points by K wrists (K, 4, 4)."""
    k = len(wrists)
    p = points.reshape(k, -1, 3) @ np.swapaxes(wrists[:, :3, :3], 1, 2) + wrists[:, None, :3, 3]
    return p.reshape(points.shape)


class Sampler:
    """The glove, thinned to the points that matter for contact, finger by finger."""

    def __init__(self, rig):
        self.rig = rig
        s = rig.s
        v = rig.verts
        bone = np.where(rig.w1 > 0.5, rig.b1, rig.b0)
        def thin(ids, n):
            ids = np.array(ids)
            if len(ids) <= n:
                return ids
            # Farthest-point picking, for an even spread.
            chosen = [ids[0]]
            d = np.linalg.norm(v[ids] - v[ids[0]], axis=1)
            for _ in range(n - 1):
                k = int(np.argmax(d))
                chosen.append(ids[k])
                d = np.minimum(d, np.linalg.norm(v[ids] - v[ids[k]], axis=1))
            return np.array(chosen)
        self.finger = {}
        for f in FINGERS:
            ids, links = [], []
            for k in (1, 2, 3):
                b = f + str(k)
                back = np.array(s.back[b][:])
                own = np.flatnonzero(bone == INDEX[b])
                mid = v[own].mean(axis=0)
                inner = thin([i for i in own if (v[i] - mid) @ back < 0.004], 15 if k < 3 else 20)
                ids += list(inner)
                links += [k] * len(inner)
            self.finger[f] = Finger(rig, f, ids, links)
        # The pad of the index finger, for the trigger: where it can go, worked out once.
        ids = np.flatnonzero(bone == INDEX["Index3"])
        back = np.array(s.back["Index3"][:])
        pad = sorted(ids, key=lambda i: (v[i] - v[ids].mean(axis=0)) @ back)[:14]
        self.pad = Finger(rig, "Index", pad, [3] * len(pad))
        self.pad_back = back.astype(np.float32)
        grid = np.stack(np.meshgrid(np.linspace(-12, 20, 6), np.linspace(-6, 76, 15), np.linspace(2, 98, 17), np.linspace(0, 58, 7), indexing="ij"), -1).reshape(-1, 4).astype(np.float32)
        self.reach_angles = grid
        frames = self.pad.frames(grid)
        self.reach = (self.pad.basis @ frames).mean(axis=1)
        self.reach_face = -np.einsum("j,nji->ni", self.pad_back, frames[:, 12:15, :])
        wrist = np.flatnonzero(bone == INDEX["Wrist"])
        self.palm = v[thin([i for i in wrist if v[i][1] < -0.004 and v[i][2] > 0.012], 70)].astype(np.float32)
        palm = set(thin([i for i in wrist if v[i][1] < -0.004 and v[i][2] > 0.012], 70))
        self.back = v[thin([i for i in np.flatnonzero((bone == INDEX["Wrist"]) | (bone == INDEX["Forearm"])) if i not in palm], 40)].astype(np.float32)
        self.fore = np.array(s.fore[:], np.float32)


# Fingers held straight and together, before they close. (spread, knuckle, middle, tip)
OPEN = {"Index": (7, -4, 4, 2), "Middle": (-4, -4, 4, 2), "Ring": (-13, -2, 4, 2), "Little": (-19, 0, 4, 2)}
CLOSED = (88, 104, 66)
RATE = np.array([1.0, 1.05, 0.62], np.float32)
THUMB_RATE = np.array([0.0, 1.0, 0.8], np.float32)


class Grip:
    """One hand on one thing, being settled: many tries at a time, each one a row."""

    def __init__(self, sampler, solid, hold, spec):
        self.s, self.solid, self.hold, self.spec = sampler, solid, hold, spec

    def curl(self, finger, start, limit, rate, frozen, wrists, fine):
        """
        Closes one finger of every try, joint after joint, until each of its bones touches. start:
        (K, 4) angles; frozen: how many joints never move. Returns the angles.
        """
        K = len(start)
        a = start.astype(np.float32).copy()
        limit = np.maximum(np.asarray(limit, np.float32), a[:, 1:])
        frozen = np.full(K, frozen)
        F = self.s.finger[finger]
        links = np.array([1, 2, 3])
        span = 106.0
        for _ in range(3):
            moving = links[None, :] > frozen[:, None]                          # (K, 3)
            if not moving.any():
                break
            speed = rate[None, :] * moving
            def hits(ts):
                """ts (K, T) -> which link touches at each, 0 for none; the outermost if several."""
                b = np.repeat(a[:, None, :], ts.shape[1], 1)
                b[..., 1:] = np.minimum(b[..., 1:] + ts[..., None] * speed[:, None, :], limit[:, None, :])
                d = self.solid.distance(world(F.points(b), wrists), 0.02)      # (K, T, n)
                touch = np.zeros(ts.shape, int)
                for k in (1, 2, 3):
                    deep = d[..., F.link == k].min(axis=-1) < -PRESS
                    touch = np.where(deep & (frozen[:, None] < k), k, touch)
                return touch
            coarse = 20 if fine else 13
            ts = np.broadcast_to(np.linspace(0, span, coarse, dtype=np.float32), (K, coarse))
            touch = hits(ts)
            any_ = touch.any(axis=1)
            first = np.where(any_, (touch > 0).argmax(axis=1), coarse - 1)
            low = np.where(any_, np.maximum(first - 1, 0), coarse - 1) * span / (coarse - 1)
            step = span / (coarse - 1)
            parts = 9 if fine else 6
            ts = (low[:, None] + np.where(any_ & (first > 0), 1.0, 0.0)[:, None] * step * np.arange(parts + 1)[None, :] / parts).astype(np.float32)
            touch = hits(ts)
            first2 = np.where(touch.any(axis=1), (touch > 0).argmax(axis=1), parts)
            t = np.take_along_axis(ts, np.maximum(first2 - 1, 0)[:, None], 1)[:, 0]
            t = np.where(any_, t, span).astype(np.float32)
            link = np.where(any_, np.maximum(np.take_along_axis(touch, first2[:, None], 1)[:, 0], frozen + 1), 3)
            a[:, 1:] = np.minimum(a[:, 1:] + t[:, None] * speed, limit)
            frozen = np.minimum(link, 3)
        return a

    def trigger(self, wrists, fine=False):
        """The index finger bent so that the pad of its last joint lies on the trigger: its angles, and how far off it is."""
        s, K = self.s, len(wrists)
        target = np.array(self.spec["trigger"], np.float32)
        local = np.einsum("kji,kj->ki", wrists[:, :3, :3], target - wrists[:, :3, 3])
        squash = np.array([1.0, 0.8, 1.0], np.float32)
        # (The bore's direction, in each hand's frame.)
        side = wrists[:, :3, :3] * squash[None, :, None]
        bore = wrists[:, 2, :3]
        off = s.reach[None] - local[:, None]                                    # (K, N, 3)
        miss = np.linalg.norm(np.einsum("kni,kji->knj", off, side), axis=-1)
        face = np.einsum("ni,ki->kn", s.reach_face, bore)
        # Bent comfortably, the pad looking back along the bore.
        a = s.reach_angles
        ease = 0.0000016 * ((a[:, 1] - 22) ** 2 * 0.25 + (a[:, 2] - 42) ** 2 * 0.2 + (a[:, 3] - 26) ** 2 * 0.4 + a[:, 0] ** 2)
        score = miss + 0.006 * np.maximum(0.0, 0.45 + face) + ease
        few = 60 if fine else 24
        best = np.argpartition(score, few, axis=1)[:, :few]
        angles = a[best]                                                        # (K, few, 4)
        def judge(angles):
            F = s.finger["Index"]
            d = self.solid.distance(world(F.points(angles), wrists), 0.02)
            pen = np.clip(-d - 0.0012, 0, None).sum(axis=-1)
            frames = s.pad.frames(angles)
            pad = (s.pad.basis @ frames).mean(axis=-2)
            m = np.linalg.norm(np.einsum("kni,kji->knj", pad - local[:, None], side), axis=-1)
            look = -np.einsum("j,knji,ki->kn", s.pad_back, frames[..., 12:15, :], bore)
            e = 0.0000016 * ((angles[..., 1] - 22) ** 2 * 0.25 + (angles[..., 2] - 42) ** 2 * 0.2 + (angles[..., 3] - 26) ** 2 * 0.4 + angles[..., 0] ** 2)
            return m + 1.2 * pen + 0.006 * np.maximum(0.0, 0.45 + look) + e, m
        rows = np.arange(K)
        value, m = judge(angles)
        rng = np.random.default_rng(9)
        for size in ((3.5, 1.6, 0.7) if fine else (2.6,)):
            pick = value.argmin(axis=1)
            centre = angles[rows, pick]
            around = centre[:, None] + (rng.normal(size=(K, 40 if fine else 14, 4)) * size).astype(np.float32)
            around[:, 0] = centre
            angles = np.clip(around, (-14, -8, 0, -4), (24, 80, 100, 62)).astype(np.float32)
            value, m = judge(angles)
        pick = value.argmin(axis=1)
        return angles[rows, pick], m[rows, pick], value[rows, pick]

    def cost(self, u, fine=False, detail=False):
        """u: (K, 8): three moves, three turns, and the thumb's base two ways."""
        spec, s = self.spec, self.s
        K = len(u)
        wrists = self.wrists(u)
        limits = spec.get("limit", {})
        def dist(points, far=0.05):
            return self.solid.distance(world(np.broadcast_to(points, (K,) + points.shape), wrists), far)
        palm, back = dist(s.palm), dist(s.back, 0.02)
        inside = np.clip(-palm - 0.0012, 0, None)
        c = 260 * inside.sum(axis=1) + 1500 * inside.max(axis=1) + 300 * np.clip(-back - 0.001, 0, None).sum(axis=1)
        # The palm lies on the surface: a good part of it, not one corner.
        near = np.sort(np.clip(palm, 0, None), axis=1)
        n = near.shape[1]
        c = c + spec.get("palm", 1.0) * (220 * near[:, : max(6, n // 5)].mean(axis=1) + 45 * near[:, : n // 2].mean(axis=1))
        angles, gaps_of = {}, {}
        opened = {**OPEN, **spec.get("open", {})}
        for f in FINGERS:
            if f in spec.get("fixed", ()):
                angles[f] = np.broadcast_to(np.array(opened[f] if f in opened else (0, 0, 0, 0), np.float32), (K, 4))
                continue
            if f == "Thumb":
                base = spec.get("thumb", (45.0, 10.0))
                bend = spec.get("thumb_bend", (-8, -8))
                start = np.stack([base[0] + u[:, 6], base[1] + u[:, 7], np.full(K, bend[0]), np.full(K, bend[1])], 1)
                a = self.curl(f, start, (0, limits.get(f, (0, 0, 48, 60))[2], limits.get(f, (0, 0, 48, 60))[3]), THUMB_RATE, 1, wrists, fine)
            else:
                start = np.repeat(np.array(opened[f], np.float32)[None], K, 0)
                a = self.curl(f, start, limits.get(f, CLOSED), RATE, 0, wrists, fine)
            angles[f] = a
            F = s.finger[f]
            d = self.solid.distance(world(F.points(a), wrists), 0.05)
            c = c + 260 * np.clip(-d - 0.0016, 0, None).sum(axis=1)
            if f in spec.get("free", ()):
                continue
            gaps = np.stack([np.maximum(d[:, F.link == k].min(axis=1), 0) for k in ((2, 3) if f == "Thumb" else (1, 2, 3))], 1)
            gaps_of[f] = gaps
            w = spec.get("weights", {}).get(f, 1.0)
            c = c + w * (120 * gaps[:, -1] + 60 * gaps.mean(axis=1))
            if f == "Thumb" and spec.get("thumb_over"):
                # Round the back of the grip and along its far side.
                tip = world(F.points(a)[:, F.link == 3], wrists)[..., 0].mean(axis=1)
                c = c + 160 * np.maximum(0.0, tip + 0.012)
        # Close to where it was asked for.
        slack = np.array(spec.get("slack", (0.012, 0.012, 0.012)))
        c = c + spec.get("stay", 1.0) * 0.35 * (((u[:, :3] / slack) ** 2).sum(axis=1) + ((u[:, 3:6] / 16.0) ** 2).sum(axis=1))
        c = c + 0.35 * ((u[:, 6] / 25.0) ** 2 + (u[:, 7] / 20.0) ** 2)
        miss = None
        if spec.get("trigger") is not None:
            angles["Index"], miss, value = self.trigger(wrists, fine)
            c = c + 420 * np.maximum(miss - 0.001, 0.0) + 160 * np.maximum(value - miss - 0.0015, 0.0)
        arm = spec.get("arm")
        if arm is not None:
            # A wrist bends only so far: the forearm comes from about here.
            fore = wrists[:, :3, :3] @ s.fore
            bend = np.degrees(np.arccos(np.clip(fore @ arm.astype(np.float32), -1, 1)))
            c = c + 0.0022 * np.maximum(0.0, bend - 25.0) ** 2
        if detail:
            one = {f: tuple(float(x) for x in a[0]) for f, a in angles.items()}
            return float(c[0]), one, wrists[0].astype(float), dict(palm=palm[0], back=back[0], gaps={f: g[0] for f, g in gaps_of.items()}, trigger=None if miss is None else float(miss[0]))
        return c

    def wrists(self, u):
        r = self.hold[:3, :3].astype(np.float32)
        turn = turns(r[:, 0], u[:, 3]) @ turns(r[:, 1], u[:, 4]) @ turns(r[:, 2], u[:, 5])
        # Turned about the palm's contact, not the wrist.
        at = np.array(self.spec["at_point"], np.float32)
        m = np.zeros((len(u), 4, 4), np.float32)
        m[:, 3, 3] = 1
        m[:, :3, :3] = turn @ r
        pivot = self.hold[:3, 3] + self.hold[:3, :3] @ at
        m[:, :3, 3] = pivot + u[:, :3] @ r.T - m[:, :3, :3] @ at
        return m

    # How far a hold may be looked for from its starting place: across, off, along (metres), three turns, and the thumb's base.
    WIDE = np.array([0.020, 0.012, 0.024, 22.0, 26.0, 22.0, 32.0, 18.0])

    def settle(self, rounds=11, seed=3, wide=640, keep=6, each=40):
        """A wide first look round the starting place, then the best few refined and the closest kept."""
        rng = np.random.default_rng(seed)
        reach = np.array(self.spec.get("wide", self.WIDE), float)
        u = (rng.random((wide, 8)) * 2 - 1) * reach
        u[0] = 0
        value = np.concatenate([self.cost(part) for part in np.array_split(u, max(1, wide // 160))])
        # The best, no two of them nearly the same.
        chosen = []
        for k in np.argsort(value):
            if all(np.abs((u[k] - u[j]) / reach).max() > 0.35 for j in chosen):
                chosen.append(k)
            if len(chosen) == keep:
                break
        best, value = u[chosen], value[chosen]
        size = np.array([0.0065, 0.005, 0.0085, 8.0, 9.0, 8.0, 14.0, 10.0])
        for r in range(rounds):
            k = len(best)
            step = rng.normal(size=(k, each, 8)) * size * rng.choice([0.35, 1.0], size=(k, each, 1)) * (rng.random((k, each, 8)) < 0.6)
            tries = (best[:, None] + step).reshape(-1, 8)
            v = self.cost(tries).reshape(k, each)
            pick = v.argmin(axis=1)
            better = v[np.arange(k), pick] < value
            best = np.where(better[:, None], tries.reshape(k, each, 8)[np.arange(k), pick], best)
            value = np.minimum(value, v.min(axis=1))
            size = size * 0.74
            # Fewer, further in.
            if r in (3, 6):
                order = np.argsort(value)[: max(2, k // 2)]
                best, value = best[order], value[order]
        # Judged once more, closing in finer steps.
        v = self.cost(best, fine=True)
        self.u = best[int(v.argmin())]
        return self.cost(self.u[None], fine=True, detail=True)


def hold_frame(centre, thumbward, into, at):
    """
    A wrist's starting place: the palm's point `at` (hand frame) on `centre`, the thumb's side of
    the hand towards `thumbward`, the palm facing `into`.
    """
    y = -np.array(into, float)
    y /= np.linalg.norm(y)
    x = -np.array(thumbward, float)
    x -= y * (x @ y)
    x /= np.linalg.norm(x)
    z = np.cross(x, y)
    m = np.eye(4)
    m[:3, :3] = np.column_stack([x, y, z])
    m[:3, 3] = np.array(centre, float) - m[:3, :3] @ at
    return m


# Where on the palm things lie, in the hand's frame (metres).
PALM = np.array([0.004, -0.0235, 0.082])
FINGERS_AT = np.array([0.0, -0.016, 0.118])
HEEL = np.array([0.006, -0.0235, 0.045])


# ---------------------------------------------------------------------------- what each weapon is held by

ARM_R = np.array([0.26, -0.5, -0.83])
ARM_L = np.array([0.42, -0.5, -0.76])            # (mirrored: +x is the player's own left)
ALL = FINGERS[1:]


def unit(v):
    v = np.array(v, float)
    return v / np.linalg.norm(v)


class Weapon:
    """A weapon's pieces as surfaces, and the holds on it worked out one at a time."""

    def __init__(self, gun, sampler):
        self.gun, self.sampler = gun, sampler
        self.id = gun.id
        self.points = {k: (np.array(p), np.array(d)) for k, (p, d) in gun.points.items()}
        self.objects = {}
        for obj in gun.made:
            suffix = obj.name.split(".")[0] if "." not in obj.name else obj.name.split(".", 1)[1]
            self.objects["" if suffix == self.id else suffix] = obj
        self._fused = {}
        self.poses = {}

    def piece(self, name):
        if name not in self._fused:
            self._fused[name] = fused([self.objects[name]]) if name in self.objects else (np.zeros((0, 3)), np.zeros((0, 3), int))
        return self._fused[name]

    def pieces(self, without=("Mount", "Round")):
        return [self.piece(n) for n in self.objects if n not in without]

    def solve(self, name, hand, centre, thumbward, into, part="", at=PALM, only=None, without=("Mount", "Round"), extra=(), seeds=1, rounds=11, **spec):
        """
        Settles one hold. For the left hand everything given is already in the mirror (+x is the
        player's left). only: the pieces to hold, if not the whole weapon.
        """
        pieces = [self.piece(n) for n in only] if only is not None else self.pieces(without)
        pieces = pieces + list(extra)
        if hand == "L":
            pieces = [mirrored(p) for p in pieces]
        solid = Solid(pieces, np.array(centre, float))
        spec.setdefault("arm", ARM_L if hand == "L" else ARM_R)
        if spec["arm"] is not None:
            spec["arm"] = unit(spec["arm"])
        spec["at_point"] = np.array(at, float)
        best = None
        yaws = seeds if isinstance(seeds, (list, tuple)) else [0.0] * seeds
        for k, yaw in enumerate(yaws):
            axis = unit(thumbward)
            grip = Grip(self.sampler, solid, hold_frame(centre, axis, rotation(axis, yaw) @ unit(into), np.array(at, float)), spec)
            result = grip.settle(rounds=rounds, seed=3 + k)
            if best is None or result[0] < best[0]:
                best = result
        c, angles, wrist, report = best
        for f, a in spec.get("open", {}).items():
            if f in spec.get("fixed", ()):
                angles[f] = tuple(a)
        self.poses[name] = dict(hand=hand, part=part, wrist=wrist, angles=angles, cost=c, report=report)
        deep = max(0.0, -report["palm"].min()) * 1000
        gaps = " ".join("%s %.1f" % (f[0], max(g[1:]) * 1000) for f, g in report["gaps"].items())
        print("  %-16s %-14s cost %6.2f  palm %.1f mm in, %.1f mm off; tips off %s%s" % (
            self.id, name, c, deep, np.sort(np.clip(report["palm"], 0, None))[:14].mean() * 1000, gaps,
            "; trigger %.1f mm" % (report["trigger"] * 1000) if report["trigger"] is not None else ""), flush=True)
        return self.poses[name]


def pistol_grip(w):
    """The right hand on the pistol grip: with its finger on the trigger, and with it laid straight along the frame."""
    p, up = w.points["Grip"]
    fwd = np.cross(np.array([1.0, 0, 0]), up)
    centre = p - fwd * 0.021 + np.array([0.006, 0, 0]) - up * 0.004
    trigger = w.points["Trigger"][0] if "Trigger" in w.points else None
    into = unit(np.array([-0.62, 0, 0]) + fwd * 0.78)
    grip = w.solve("Grip", "R", centre, up, into, trigger=trigger, fixed=("Index",), palm=1.3, seeds=(-22, 0, 16), thumb_over=True,
                   slack=(0.010, 0.012, 0.012), thumb=(58, 14), limit={"Thumb": (0, 0, 46, 56)})
    straight = dict(grip["angles"])
    straight["Index"] = (4, 8, 12, 6)
    w.poses["Ready"] = dict(grip, angles=straight)
    return grip


def under_support(w, name="Support", centre=None, part="", extra=()):
    p = w.points["Support"][0] if centre is None else np.array(centre)
    return w.solve(name, "L", p + np.array([0, 0.0, 0.0]), (0.72, 0.0, 0.69), (0.1, 0.995, 0), part=part, extra=extra, seeds=2,
                   at=np.array([0.004, -0.0235, 0.086]), thumb=(4, 0), limit={"Thumb": (0, 0, 26, 30)}, palm=1.4, slack=(0.026, 0.01, 0.026))


def round_handle(w, name, hand, centre, axis, yaw=35.0, part="", radius=0.012, **more):
    """A hand closed round an upright handle; yaw turns the palm from the side (0) to behind it (90)."""
    axis = unit(axis)
    fwd = np.cross(np.array([1.0, 0, 0]), axis)
    into = unit(np.array([-math.cos(math.radians(yaw)), 0, 0]) + fwd * math.sin(math.radians(yaw)))
    return w.solve(name, hand, np.array(centre) - into * radius, axis, into, part=part, **more)
