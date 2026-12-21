"""
The soldier's face: its shape, and the maps its skin is painted from.

The head is MakeHuman's (human.py). On its own that is an average of everyone: smooth, soft
and a little sad. Here it is given a face, by mixing in MakeHuman's own detail targets (the
CC0 ones in art/makehuman/targets/face): a brow ridge, cheekbones, a straighter and narrower
nose, a firm jaw and chin, open eyes and closed lips with a proper bow. The skull above the
brow, the back of the head and the neck below the jaw are left exactly as they were, so
helmets, headsets and collars still fit.

The skin is painted by paint_face.py, which works in the texture itself, a texel at a time.
It needs to know where on the head each texel is, so this bakes that (with how enclosed each
point is, and where the lids, lips and ears are) into a file for it.
"""
import math, os, shutil, subprocess, sys
import bpy
import numpy as np
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
TARGETS = os.path.normpath(os.path.join(HERE, "..", "makehuman", "targets", "face"))

# How much of each target. A name starting "both:" is a pair, one for each side.
SHAPE = {
    "eyebrows-trans-forward": 0.35, "eyebrows-trans-down": 0.15, "eyebrows-angle-down": 0.15,
    "both:eye-height1-incr": 0.18, "both:eye-height2-incr": 0.20, "both:eye-height3-incr": 0.20,
    "both:eye-bag-decr": 0.30, "both:eye-epicanthus-out": 0.40, "both:eye-eyefold-angle-down": 0.20, "both:eye-corner2-up": 0.20,
    "both:cheek-bones-incr": 0.55, "both:cheek-volume-decr": 0.35, "both:cheek-inner-decr": 0.20,
    "chin-bones-incr": 0.55, "chin-prominent-incr": 0.30, "chin-width-incr": 0.30, "chin-jaw-drop-decr": 0.10, "chin-cleft-incr": 0.15,
    "head-fat-decr": 0.45, "head-age-incr": 0.30, "head-square": 0.20, "head-scale-vert-incr": 0.10,
    "nose-width1-decr": 0.35, "nose-width2-decr": 0.35, "nose-width3-decr": 0.40, "nose-point-width-decr": 0.50, "nose-greek-incr": 0.30,
    "nose-hump-incr": 0.35, "nose-flaring-decr": 0.30, "nose-volume-decr": 0.30,
    "mouth-cupidsbow-incr": 0.60, "mouth-upperlip-volume-incr": 0.20, "mouth-lowerlip-volume-incr": 0.20, "mouth-angles-up": 0.20,
    "mouth-philtrum-volume-incr": 0.30, "mouth-lowerlip-middle-up": 0.45, "mouth-upperlip-middle-down": 0.35, "mouth-scale-horiz-incr": 0.12,
}

# The edge of the lips on MakeHuman's mesh, from the middle to the corner on the model's left.
UPPER_LIP = (455, 454, 450, 456, 409, 5354, 5340, 375, 411, 408, 407)
LOWER_LIP = (496, 490, 480, 406, 405, 404, 403)
LIP_LINE = (468, 465, 462, 459, 453, 5353, 449, 497, 414)


def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def read_target(name):
    offsets = {}
    with open(os.path.join(TARGETS, name + ".target")) as f:
        for line in f:
            if line.strip() and not line.startswith("#"):
                i, dx, dy, dz = line.split()
                offsets[int(i)] = (float(dx), float(dy), float(dz))
    return offsets


def names_of(name):
    return ["l-" + name[5:], "r-" + name[5:]] if name.startswith("both:") else [name]


def reach(p):
    """How far the face's shape applies at a point of the unshaped head: all of the face, none of the skull above it, the back of the head or the neck."""
    return smoothstep(1.475, 1.515, p.y) * (1 - smoothstep(1.672, 1.712, p.y)) * smoothstep(-0.035, 0.005, p.z)


def shape(human):
    """Gives a human.Human its face, in place. Its size and its feet stay where they were."""
    weight = [reach(c) for c in human.co]
    moved = [list(c) for c in human.mh]
    for name, amount in SHAPE.items():
        for target in names_of(name):
            for i, d in read_target(target).items():
                for k in range(3):
                    moved[i][k] += d[k] * amount * weight[i]
    human.mh = [tuple(c) for c in moved]
    human.co = [human.to_game(c) for c in human.mh]


def ear_vertices():
    """The body vertices that make up the ears themselves, by how far a wing of the ear would carry them: {vertex: 0..1}."""
    found = {}
    for side in "lr":
        moves = {i: math.sqrt(sum(x * x for x in d)) for i, d in read_target(side + "-ear-wing-incr").items()}
        most = max(moves.values())
        for i, far in moves.items():
            if far > 0.1 * most:
                found[i] = min(1.0, far / most / 0.3)
    return found


def close_lips(head):
    """
    Brings the lips of the smoothed head together. MakeHuman's rest a millimetre or so
    apart, which shows as a black slot: each is carried halfway to the other, less and less
    with distance from the line between them.
    """
    from mathutils.bvhtree import BVHTree
    mesh = head.data
    tree = BVHTree.FromPolygons([tuple(v.co) for v in mesh.vertices], [tuple(p.vertices) for p in mesh.polygons])
    up, down = Vector((0, 1, 0)), Vector((0, -1, 0))
    front = max(v.co.z for v in mesh.vertices if abs(v.co.x) < 0.004 and 1.560 < v.co.y < 1.572)
    xs, tops, bottoms = [], [], []
    for x in np.arange(-0.0245, 0.02451, 0.0005):
        best = None
        for back in (0.004, 0.006, 0.008):
            # The lips curve back towards the corners.
            z = front - back - 14.0 * x * x
            for y in np.arange(1.5590, 1.5690, 0.0003):
                a, b = tree.ray_cast(Vector((x, y, z)), up, 0.02), tree.ray_cast(Vector((x, y, z)), down, 0.02)
                if a[0] is not None and b[0] is not None and a[1].y < 0 < b[1].y:
                    gap = a[0].y - b[0].y
                    if gap < 0.005 and (best is None or gap < best[0]):
                        best = (gap, a[0].y, b[0].y)
        if best:
            xs.append(x)
            tops.append(best[1])
            bottoms.append(best[2])
    if not xs:
        return 0.0
    for v in mesh.vertices:
        x, y, z = v.co
        if not (xs[0] - 0.004 < x < xs[-1] + 0.004 and 1.545 < y < 1.585 and z > front - 0.030):
            continue
        top, bottom = float(np.interp(x, xs, tops)), float(np.interp(x, xs, bottoms))
        half = (top - bottom) / 2 + 0.00012
        middle = (top + bottom) / 2
        edge = smoothstep(xs[0] - 0.004, xs[0] + 0.001, x) * (1 - smoothstep(xs[-1] - 0.001, xs[-1] + 0.004, x))
        far = abs(y - middle) - (top - bottom) / 2
        v.co.y += (-1 if y > middle else 1) * half * edge * (1 - smoothstep(0.0015, 0.010, far))
    mesh.update()
    return max(t - b for t, b in zip(tops, bottoms))


# ---------------------------------------------------------------------------- the texture's layout

def layout(corner_uvs):
    """
    Lays the head out in its texture. MakeHuman's own layout has the whole face and scalp in
    one piece, split only down the back of the head, but small in a texture for the whole
    body, and on its side. The pieces are taken apart, the face is stood upright and given
    most of the square, with its middle, which is looked at, spread a little wider than the
    back of the head; the front of the neck, the inside of the mouth and the eye sockets
    fill in below. corner_uvs: per face, its corners' UVs; returned the same way.
    """
    parent = {}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for face in corner_uvs:
        for uv in face:
            parent.setdefault(uv, uv)
        for uv in face[1:]:
            parent[find(uv)] = find(face[0])
    pieces = {}
    for uv in parent:
        pieces.setdefault(find(uv), []).append(uv)
    ranked = sorted(pieces.values(), key=lambda p: -(max(u for u, _ in p) - min(u for u, _ in p)) * (max(v for _, v in p) - min(v for _, v in p)))
    out = {}

    def place(piece, x0, y0, x1, y1, upright=False, spread=0.0):
        # Turned a quarter, so a face lying on its side stands up.
        pts = {uv: ((uv[1], -uv[0]) if upright else uv) for uv in piece}
        lo = [min(p[k] for p in pts.values()) for k in (0, 1)]
        hi = [max(p[k] for p in pts.values()) for k in (0, 1)]
        for uv, p in pts.items():
            s, t = ((p[k] - lo[k]) / (hi[k] - lo[k]) for k in (0, 1))
            c = s * 2 - 1
            s = 0.5 + 0.5 * ((1 + spread) * c - spread * c ** 3)
            out[uv] = (x0 + s * (x1 - x0), y0 + t * (y1 - y0))

    face = ranked[0]
    place(face, 0.008, 0.335, 0.992, 0.992, upright=True, spread=0.25)
    rest = ranked[1:]
    # The front of the neck is the widest of what is left; then the mouth and the sockets.
    rest.sort(key=lambda p: -(max(u for u, _ in p) - min(u for u, _ in p)))
    place(rest[0], 0.27, 0.01, 0.73, 0.29)
    small = [(0.01, 0.01, 0.13, 0.12), (0.14, 0.01, 0.24, 0.12), (0.76, 0.01, 0.86, 0.12), (0.87, 0.01, 0.97, 0.12)]
    for piece, box in zip(rest[1:], small):
        place(piece, *box)
    return [[out[uv] for uv in face] for face in corner_uvs]


# ---------------------------------------------------------------------------- what the painter needs to know

def bake_emission(obj, size, build, samples):
    """Bakes whatever colour build(node tree) returns into a float image: H x W x 4, the bottom row first."""
    mat = bpy.data.materials.new("face_map")
    mat.use_nodes = True
    nt = mat.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(build(nt), emit.inputs["Color"])
    nt.links.new(emit.outputs[0], out.inputs[0])
    image = bpy.data.images.new("face_map", size, size, alpha=True, float_buffer=True)
    image.colorspace_settings.name = 'Non-Color'
    image.generated_color = (0, 0, 0, 0)
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    nt.nodes.active = tex
    zones = [p.material_index for p in obj.data.polygons]
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    for p in obj.data.polygons:
        p.material_index = 0
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    bpy.ops.object.select_all(action='DESELECT')
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.bake(type='EMIT', margin=6, use_clear=True)
    px = np.empty(size * size * 4, np.float32)
    image.pixels.foreach_get(px)
    obj.data.materials.clear()
    for p, z in zip(obj.data.polygons, zones):
        p.material_index = z
    bpy.data.materials.remove(mat)
    bpy.data.images.remove(image)
    return px.reshape(size, size, 4)


def lid_opening(head, eyes, side):
    """
    The outline of one eye's opening, seen from the front: for a row of xs from left to right,
    (x, height of the upper lid's edge, of the lower lid's, how far forward the skin is at
    each). Found by looking: wherever the eyeball is nearer the front than the skin is.
    """
    from mathutils.bvhtree import BVHTree
    ball = np.array([tuple(v.co) for v in eyes.data.vertices if v.co.x * side > 0])
    centre = (ball.min(0) + ball.max(0)) / 2
    trees = [BVHTree.FromPolygons([tuple(v.co) for v in obj.data.vertices], [tuple(p.vertices) for p in obj.data.polygons]) for obj in (head, eyes)]
    down = Vector((0, 0, -1))

    def depth(tree, x, y):
        hit = tree.ray_cast(Vector((x, y, 0.3)), down)[0]
        return hit.z if hit is not None else -1.0

    step = 0.0002
    rows = []
    for x in np.arange(centre[0] - 0.022, centre[0] + 0.022, step):
        seen = [y for y in np.arange(centre[1] - 0.012, centre[1] + 0.012, step) if depth(trees[1], x, y) > depth(trees[0], x, y)]
        if seen:
            low, up = min(seen), max(seen)
            rows.append((x, up, low, depth(trees[0], x, up + 0.0005), depth(trees[0], x, low - 0.0005)))
    return np.array(rows)


def build_lashes(openings, zone):
    """
    Eyelashes, each its own fine hair: rooted along the edges of the lids, fanning towards
    the outer corner, the upper ones long and curling up, the lower ones short and sparse.
    Drawn from both sides. openings: {-1, 1: lid_opening()}.
    """
    from human import mesh_object
    import random
    rng = random.Random(3)
    verts, faces = [], []
    for side, rows in openings.items():
        # Along the lid from the inner corner to the outer.
        rows = rows if side > 0 else rows[::-1]
        for upper, count, length in ((True, 54, 0.0062), (False, 26, 0.0030)):
            for k in range(count):
                u = (0.05 if upper else 0.25) + (0.93 if upper else 0.70) * (k + rng.uniform(-0.3, 0.3)) / (count - 1)
                u = min(0.995, max(0.02, u))
                at = u * (len(rows) - 1)
                i = min(int(at), len(rows) - 2)
                x, up, low, up_z, low_z = rows[i] + (rows[i + 1] - rows[i]) * (at - i)
                p = Vector((x, up + 0.0001, up_z)) if upper else Vector((x, low - 0.0001, low_z))
                long = length * (0.45 + 0.55 * math.sin(math.pi * min(1.0, u ** 1.15))) * rng.uniform(0.75, 1.1)
                out = side * ((u - 0.30) * 0.85 + rng.uniform(-0.12, 0.12))
                # Forward off the lid, then curling up (or, below, down).
                way = Vector((out, 0.10 if upper else -0.55, 1.0)).normalized()
                bend = Vector((out * 0.3, 0.60 if upper else -0.15, -0.1))
                half = Vector((0.00009, 0, 0))
                a, b, c = p, p + way * long * 0.5, p + way * long * 0.85 + bend * long * 0.5
                n = len(verts)
                verts += [a - half, a + half, b - half * 0.8, b + half * 0.8, c]
                for f in ((0, 1, 3, 2), (2, 3, 4)):
                    faces.append([n + q for q in f])
                    faces.append([n + q for q in reversed(f)])
    return mesh_object("Lashes", verts, faces, zone)


def maps(B, head, eyes, openings, path, size=2048):
    """Writes everything paint_face.py needs about this head to an .npz file."""
    def position(nt):
        # In object space: the head is built where it stands.
        return nt.nodes.new("ShaderNodeTexCoord").outputs["Object"]

    def open_to(distance):
        def build(nt):
            ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
            ao.samples = 8
            ao.inputs["Distance"].default_value = distance
            return ao.outputs["AO"]
        return build

    def grown(nt):
        # Where hair grows, and the ears.
        both = nt.nodes.new("ShaderNodeCombineColor")
        for slot, name in ((0, "scalp"), (1, "ear")):
            attr = nt.nodes.new("ShaderNodeAttribute")
            attr.attribute_name = name
            nt.links.new(attr.outputs["Fac"], both.inputs[slot])
        return both.outputs[0]

    # Only the skin and the eyes: the hair and the lashes would shade the skin under them.
    for obj in bpy.context.scene.objects:
        obj.hide_render = obj not in (head, eyes)
    where = bake_emission(head, size, position, 1)
    hair = bake_emission(head, size // 2, grown, 1)
    near = bake_emission(head, size // 2, open_to(0.012), 6)[..., 0]
    wide = bake_emission(head, size // 2, open_to(0.05), 6)[..., 0]
    for obj in bpy.context.scene.objects:
        obj.hide_render = False

    def line(ids):
        # From one corner of the mouth to the other: the same on both sides.
        half = [B.posed[i] for i in ids]
        half = [(abs(p.x), p.y) for p in half]
        half.sort()
        return np.array(half)

    # (Everything of the head is above 1.3 m; the empty texture round its pieces is at 0.)
    data = dict(position=where[..., :3], cover=where[..., 1] > 1.3, near=near, wide=wide, scalp=hair[..., 0], ear=hair[..., 1],
                upper_lip=line(UPPER_LIP), lower_lip=line(LOWER_LIP), lip_line=line(LIP_LINE))
    data["lid_left"], data["lid_right"] = openings[-1][:, :3], openings[1][:, :3]
    np.savez(path, **data)
    return path


def paint(maps_path, out_dir):
    """Runs paint_face.py on the baked maps, in the system's Python (it needs numpy and Pillow). Returns (skin, skin normal, eye) paths."""
    python = shutil.which("python3") or shutil.which("python")
    result = subprocess.run([python, os.path.join(HERE, "paint_face.py"), maps_path, out_dir], capture_output=True, text=True)
    print(result.stdout.strip())
    if result.returncode != 0:
        raise RuntimeError("paint_face.py failed:\n" + result.stderr)
    return tuple(os.path.join(out_dir, f) for f in ("SkinAlbedo.png", "SkinNormal.jpg", "EyeAlbedo.png"))
