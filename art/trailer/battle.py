"""
The trailer's battlefield, in Blender: the game's own maps (as LevelLook and BlockMesh build them),
soldiers, armor, guns and gloves, at dusk on wet ground, with fires, smoke, flashes, tracers and
spent cases. shots.py says what happens in each shot; this file is what they are made with.

Where a thing is, is said as the game says it (x to the right, y up, z forward, metres, yaw from +z
towards +x) and turned into Blender's own way here.
"""
import json, math, os, random, struct, sys
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "blender"))
import recoil_models as R
import squad_in_blender

RES = os.path.abspath(os.path.join(HERE, "../../game/Assets/_Project/Resources")) + "/"
FPS = 30
SWAP = np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1]], float)      # the game's axes and Blender's

SURFACES = ["Asphalt", "Pavers", "WornConcrete", "Concrete", "Plaster", "Brick", "Planks", "PaintedMetal", "Corrugated", "TreadPlate", "Crate", "CrateOlive"] + ["Steel" + c for c in "Navy Green Red Olive Orange Yellow Grey Black".split()]
METRES = [4, 3, 3, 2.5, 2, 3, 2, 2.5, 2, .5] + [2] * 2 + [2.6] * 8

B = lambda p: Vector((p[0], p[2], p[1]))
linear = lambda c: tuple(v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in c)
clamp = lambda v, a=0.0, b=1.0: max(a, min(b, v))


def smooth(a, b, t):
    t = clamp((t - a) / (b - a))
    return t * t * (3 - 2 * t)


class World:
    """One shot's scene. `wet`: how much of the ground is under water."""

    def __init__(self, files, sun=(145, 11), wet=.5, turn=0.0):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.files, self.scene, self.pictures, self.looks, self.loaded = files, bpy.context.scene, {}, {}, {}
        self.wet, self.flat = wet, {}
        self.stage = bpy.data.collections.new("stage")
        self.scene.collection.children.link(self.stage)
        self.squad = dict(NAME="Trailer", FOLDER=RES + "Models/", POSES={})
        exec(squad_in_blender.IN_BLENDER.split("if NAME in bpy.data.scenes:")[0], self.squad)
        with open(os.path.join(HERE, "holds.json")) as f:
            self.holds = json.load(f)
        self.rng = random.Random(4)
        self.sky(sun, turn)
        self.camera()

    # ---- pictures and materials

    def picture(self, path, data=False, sequence=0):
        key = (path, sequence)
        if key not in self.pictures:
            i = bpy.data.images.load(path, check_existing=False)
            i.colorspace_settings.name = "Non-Color" if data else "sRGB"
            i.alpha_mode = "CHANNEL_PACKED"
            if sequence:
                i.source = "SEQUENCE"
            self.pictures[key] = i
        return self.pictures[key]

    def surface(self, s, tint):
        """One of the game's surfaces. Anything flat and low is wet: darker, and in places a mirror."""
        key = (s, tuple(round(v, 3) for v in tint))
        if key in self.looks:
            return self.looks[key]
        name = SURFACES[s] if s >= 0 else "mark"
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        b = nt.nodes["Principled BSDF"]
        new, link = nt.nodes.new, nt.links.new
        def math_(op, a, c):
            n = new("ShaderNodeMath"); n.operation = op
            for k, v in enumerate((a, c)):
                if isinstance(v, (int, float)): n.inputs[k].default_value = v
                else: link(v, n.inputs[k])
            return n.outputs[0]
        def times(a, c, kind="MULTIPLY", much=1.0):
            n = new("ShaderNodeMix"); n.data_type = "RGBA"; n.blend_type = kind
            if isinstance(much, (int, float)): n.inputs[0].default_value = much
            else: link(much, n.inputs[0])
            for v, k in ((a, 6), (c, 7)):
                if isinstance(v, tuple): n.inputs[k].default_value = (*v[:3], 1)
                else: link(v, n.inputs[k])
            return n.outputs[2]
        if s < 0:
            t = new("ShaderNodeTexImage"); t.image = self.picture(RES + "Decals/MarksColor.png")
            link(times(t.outputs[0], linear(tint)), b.inputs["Base Color"])
            link(math_("MULTIPLY", t.outputs[1], .88), b.inputs["Alpha"])
            b.inputs["Roughness"].default_value = .7
            self.looks[key] = m
            return m
        uv = new("ShaderNodeUVMap"); where = new("ShaderNodeMapping")
        where.inputs["Scale"].default_value = (1 / METRES[s],) * 3
        link(uv.outputs[0], where.inputs[0])
        def tex(kind, data):
            n = new("ShaderNodeTexImage")
            base = SURFACES[s] if "Color" in kind or s < 10 else "Crate" if s < 12 else "Steel"
            n.image = self.picture(RES + "Surfaces/" + base + kind, data)
            link(where.outputs[0], n.inputs[0])
            return n
        colour = times(tex("Color.jpg", False).outputs[0], linear(tint))
        mask = tex("Mask.png", True)
        split = new("ShaderNodeSeparateColor"); link(mask.outputs[0], split.inputs[0])
        rough = math_("SUBTRACT", 1.0, mask.outputs[1])
        bump = new("ShaderNodeNormalMap"); link(tex("Normal.jpg", True).outputs[0], bump.inputs[1])
        normal = bump.outputs[0]
        # The rain is not long over.
        ground = new("ShaderNodeNewGeometry")
        n3 = new("ShaderNodeSeparateXYZ"); link(ground.outputs["Normal"], n3.inputs[0])
        p3 = new("ShaderNodeSeparateXYZ"); link(ground.outputs["Position"], p3.inputs[0])
        flat = math_("MULTIPLY", math_("GREATER_THAN", n3.outputs[2], .95), math_("LESS_THAN", math_("ABSOLUTE", p3.outputs[2], 0), .03))
        noise = new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value = .33; noise.inputs["Detail"].default_value = 5.0; noise.inputs["Roughness"].default_value = .55
        link(ground.outputs["Position"], noise.inputs["Vector"])
        edge = new("ShaderNodeMapRange"); link(noise.outputs[0], edge.inputs[0])
        middle = .66 - .26 * self.wet
        edge.inputs[1].default_value, edge.inputs[2].default_value = middle - .07, middle + .05
        pool = math_("MULTIPLY", flat, edge.outputs[0])
        damp = math_("ADD", math_("MULTIPLY", pool, .42), math_("MULTIPLY", flat, .22))
        colour = times(colour, (.06, .06, .065), "MIX", damp)
        still = new("ShaderNodeMix"); still.data_type = "VECTOR"
        link(math_("MULTIPLY", pool, .97), still.inputs[0]); link(normal, still.inputs[4]); link(ground.outputs["Normal"], still.inputs[5])
        gloss = math_("MULTIPLY", rough, math_("SUBTRACT", .92, math_("MULTIPLY", flat, .30)))
        gloss = math_("ADD", math_("MULTIPLY", gloss, math_("SUBTRACT", 1.0, pool)), .045)
        link(colour, b.inputs["Base Color"]); link(split.outputs[0], b.inputs["Metallic"]); link(gloss, b.inputs["Roughness"]); link(still.outputs[1], b.inputs["Normal"])
        self.looks[key] = m
        return m

    def plain(self, name, colour, rough=.6, metal=0.0, glow=None, power=0.0):
        if name not in self.looks:
            m = bpy.data.materials.new(name)
            m.use_nodes = True
            b = m.node_tree.nodes["Principled BSDF"]
            b.inputs["Base Color"].default_value = (*colour, 1)
            b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = rough, metal
            if glow:
                b.inputs["Emission Color"].default_value, b.inputs["Emission Strength"].default_value = (*glow, 1), power
            self.looks[name] = m
        return self.looks[name]

    # ---- the place

    def level(self, name, without=()):
        """One of the game's maps, from the file check/Level writes of it. without: places (from and to x, from and to z) cleared of low things."""
        with open(os.path.join(self.files, "maps", name + ".blk"), "rb") as f:
            d = f.read()
        o, sets = 0, {}
        rng = np.random.default_rng(1)
        while o < len(d):
            s, r, g, b, c = struct.unpack_from("<ifffi", d, o); o += 20
            v = np.frombuffer(d, "<f4", c * 8, o).reshape(-1, 3, 8)[:, ::-1].reshape(-1, 8); o += c * 32
            p = v[:, [0, 2, 1]].astype(float)
            if any(p[:, 0].min() > a and p[:, 0].max() < b and p[:, 1].min() > c and p[:, 1].max() < d and p[:, 2].max() < 1.5 for a, b, c, d in without): continue
            # (Blocks set into one another would have two skins in one place: each is made a hair larger or smaller.)
            mid = (p.min(0) + p.max(0)) / 2
            if s >= 0: p = mid + (p - mid) * (1 + rng.uniform(-3e-4, 3e-4))
            else: p = p + v[:, [3, 5, 4]] * .004                    # (what is painted on lies clear of them)
            sets.setdefault((s, r, g, b), []).append((p, v[:, [3, 5, 4]], v[:, 6:8]))
        for (s, r, g, b), parts in sets.items():
            p, n, u = (np.concatenate([q[k] for q in parts]) for k in range(3))
            self.mesh(name + str(s), p, np.arange(len(p)).reshape(-1, 3), self.surface(s, (r, g, b)), n, u)

    def mesh(self, name, p, tris, look, n=None, uv=None, home=None):
        me = bpy.data.meshes.new(name)
        me.vertices.add(len(p)); me.vertices.foreach_set("co", np.asarray(p, np.float32).ravel())
        me.loops.add(len(tris) * 3); me.loops.foreach_set("vertex_index", np.asarray(tris, np.int32).ravel())
        me.polygons.add(len(tris)); me.polygons.foreach_set("loop_start", np.arange(len(tris), dtype=np.int32) * 3)
        me.update(calc_edges=True)
        if uv is not None:
            me.uv_layers.new(name="UVMap").data.foreach_set("uv", np.asarray(uv, np.float32)[np.asarray(tris).ravel()].ravel())
        if n is not None:
            me.use_auto_smooth = True; me.auto_smooth_angle = math.pi
            me.polygons.foreach_set("use_smooth", np.ones(len(tris), bool))
            n = np.asarray(n, float)
            me.normals_split_custom_set_from_vertices((n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)).tolist())
        for m in (look if isinstance(look, list) else [look]):
            me.materials.append(m)
        ob = bpy.data.objects.new(name, me)
        (home or self.stage).objects.link(ob)
        return ob

    def boxes(self, name, list_, look, uv=2.5):
        """Many boxes ((x, y, z) middle, size, yaw) in one mesh, in the game's axes."""
        ps, ts, us, k = [], [], [], 0
        for c, s, yaw in list_:
            a = math.radians(yaw)
            for axis in range(3):
                for sign in (-1, 1):
                    e, f = [q for q in range(3) if q != axis]
                    quad = []
                    for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                        q = [0, 0, 0]; q[axis] = sign * s[axis] / 2; q[e] = i * s[e] / 2; q[f] = j * s[f] / 2
                        us.append(((q[e] + c[0]) / uv, (q[f] + c[1]) / uv))
                        quad.append((c[0] + q[0] * math.cos(a) + q[2] * math.sin(a), c[2] - q[0] * math.sin(a) + q[2] * math.cos(a), c[1] + q[1]))
                    ps += quad
                    ts += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
                    k += 4
        ob = self.mesh(name, ps, ts, look, uv=us)
        return ob

    def outside(self, seed=3, near=60, far=190, many=15, gap=None, floor=(120, 118)):
        """What is beyond the walls: open ground, and what is left of a town."""
        concrete = self.surface(3, (.62, .60, .57))
        dark = self.surface(0, (.55, .53, .50))
        self.boxes("ground", [((0, -.62, 0), (900, 1, 900), 0)], dark, 1.0)
        rng = random.Random(seed)
        parts = []
        for k in range(many):
            a = (k + rng.uniform(-.3, .3)) / many * 360
            if gap and abs((a - gap[0] + 180) % 360 - 180) < gap[1]:
                continue
            r = rng.uniform(near, far)
            cx, cz = math.sin(math.radians(a)) * r, math.cos(math.radians(a)) * r
            yaw, nx, nz, floors = rng.uniform(-30, 30) + a, rng.randint(3, 6), rng.randint(2, 4), rng.randint(4, 11)
            step, high = 5.0, 3.4
            # How much of each column of rooms still stands.
            left = [[max(1, int(floors * (1 - .75 * max(0, math.sin(i * 1.7 + k) * .5 + rng.random() * .75 - .3)))) for _ in range(nz)] for i in range(nx)]
            ca, sa = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
            def put(x, y, z, sx, sy, sz):
                x, z = (x - nx * step / 2), (z - nz * step / 2)
                parts.append(((cx + x * ca + z * sa, y, cz - x * sa + z * ca), (sx, sy, sz), yaw))
            for i in range(nx):
                for j in range(nz):
                    for f in range(left[i][j]):
                        put((i + .5) * step, (f + 1) * high, (j + .5) * step, step + .3, .3, step + .3)
                        for ex, ez in ((0, 0), (1, 0), (0, 1), (1, 1)):
                            put((i + ex) * step, (f + .5) * high, (j + ez) * step, .5, high, .5)
                        # Walls on the outside, some gone, with the windows' holes left between them.
                        for side in range(4):
                            edge = (side == 0 and j == 0) or (side == 1 and j == nz - 1) or (side == 2 and i == 0) or (side == 3 and i == nx - 1)
                            if edge and rng.random() < .72:
                                for low, tall in ((.0, 1.0), (2.5, .9)):
                                    if side < 2: put((i + .5) * step, f * high + low + tall / 2, (j + side) * step, step, tall, .25)
                                    else: put((i + side - 2) * step, f * high + low + tall / 2, (j + .5) * step, .25, tall, step)
                                if side < 2: put((i + .5) * step, f * high + 1.75, (j + side) * step, 1.6, 1.6, .25)
                                else: put((i + side - 2) * step, f * high + 1.75, (j + .5) * step, .25, 1.6, 1.6)
            if rng.random() < .35:      # a chimney
                x, z = cx + rng.uniform(-30, 30), cz + rng.uniform(-30, 30)
                for q in range(12):
                    parts.append(((x, q * 3.2 + 1.6, z), (3.2 - q * .1, 3.2, 3.2 - q * .1), 0)); parts.append(((x, q * 3.2 + 1.6, z), (3.2 - q * .1, 3.2, 3.2 - q * .1), 45))
        for _ in range(2600):           # and heaps of it on the ground between
            r, a = 34 + (far - 34) * rng.random() ** 1.6, rng.uniform(0, 6.283)
            k = rng.uniform(.4, 2.6) * (.6 + r / 110)
            parts.append(((math.sin(a) * r * 1.15, -.15 + k * .1, math.cos(a) * r), (k * rng.uniform(.6, 1.8), k * rng.uniform(.25, .8), k), rng.uniform(0, 180)))
        self.boxes("ruins", parts, concrete, 3.0)

    def sky(self, sun, turn):
        """An evening sky, turned so that its brightest part is where the sun is. sun: yaw and height, degrees."""
        w = bpy.data.worlds.new("sky")
        self.scene.world = w
        w.use_nodes = True
        nt = w.node_tree
        back = nt.nodes["Background"]
        where, turned, e = (nt.nodes.new(n) for n in ("ShaderNodeTexCoord", "ShaderNodeMapping", "ShaderNodeTexEnvironment"))
        e.image = bpy.data.images.load(os.path.join(self.files, "ph", "sky", "belfast_sunset_puresky.hdr"))
        e.interpolation = "Cubic"
        # The picture's own sun is at u = .513 + a little: Blender's u .5 looks along +x ... -x is u 0.
        have = (.5 - .5270) * 2 * math.pi
        want = math.atan2(math.cos(math.radians(sun[0])), math.sin(math.radians(sun[0])))
        turned.inputs["Rotation"].default_value = (0, 0, have - want + math.radians(turn))
        nt.links.new(where.outputs[0], turned.inputs[0]); nt.links.new(turned.outputs[0], e.inputs[0]); nt.links.new(e.outputs[0], back.inputs[0])
        back.inputs[1].default_value = .50
        self.sun = np.array([math.sin(math.radians(sun[0])) * math.cos(math.radians(sun[1])), math.cos(math.radians(sun[0])) * math.cos(math.radians(sun[1])), math.sin(math.radians(sun[1]))])
        l = bpy.data.lights.new("sun", "SUN")
        l.energy, l.color, l.angle = 3.6, (1.0, .56, .27), math.radians(1.6)
        o = bpy.data.objects.new("sun", l)
        o.rotation_euler = Vector(self.sun).to_track_quat("Z", "Y").to_euler()
        self.stage.objects.link(o)
        self.sunlight = l

    def lamp(self, at, power, colour, size=.3, kind="POINT"):
        l = bpy.data.lights.new("lamp", kind)
        l.energy, l.color = power, colour
        if kind == "POINT": l.shadow_soft_size = size
        o = bpy.data.objects.new("lamp", l)
        o.location = B(at)
        o.visible_glossy = o.visible_camera = False     # (or there is a white disc where the lamp hangs, there and in wet ground)
        self.stage.objects.link(o)
        return o

    def prop(self, name, at, yaw=0.0, scale=1.0, tilt=(0, 0)):
        """One of Poly Haven's free models."""
        if name not in self.loaded:
            before = set(bpy.data.objects)
            bpy.ops.import_scene.gltf(filepath=os.path.join(self.files, "ph", "models", name, name + ".gltf"))
            made = [o for o in bpy.data.objects if o not in before]
            bpy.context.view_layer.update()
            self.loaded[name] = [(o.name, o.data, o.matrix_world.copy()) for o in made if o.type == "MESH" and o.name != "Icosphere"]
            for o in made:
                bpy.data.objects.remove(o)
        turn = Matrix.Translation(B(at)) @ Matrix.Rotation(-math.radians(yaw), 4, "Z") @ Matrix.Rotation(math.radians(tilt[0]), 4, "X") @ Matrix.Rotation(math.radians(tilt[1]), 4, "Y") @ Matrix.Scale(scale, 4)
        out = []
        for title, mesh, matrix in self.loaded[name]:
            o = bpy.data.objects.new(title, mesh)
            o.matrix_world = turn @ matrix
            self.stage.objects.link(o)
            out.append(o)
        return out

    def rubble(self, at, wide, many, seed=1, size=(.05, .22)):
        """Broken concrete strewn about."""
        rng = random.Random(seed)
        for _ in range(many):
            r, a = wide * rng.random() ** .7, rng.uniform(0, 6.283)
            k = rng.uniform(*size) * (1.6 if rng.random() < .12 else 1)
            self.prop("moon_rock_0%d" % rng.choice((1, 3, 5, 7)), (at[0] + math.cos(a) * r, at[1] + k * .1, at[2] + math.sin(a) * r), rng.uniform(0, 360), k, (rng.uniform(-40, 40), rng.uniform(-40, 40)))

    # ---- smoke and fire: pictures that turn to the camera

    def sprite(self, name, at, wide, tall, look, foot=False, middle=.5, upright=True):
        """A picture standing at a place: its middle there, or its foot (which is `middle` of the way across it)."""
        low, left, right = 0 if foot else -tall / 2, -wide * middle, wide * (1 - middle)
        ob = self.mesh(name, [(left, 0, low), (right, 0, low), (right, 0, low + tall), (left, 0, low + tall)], [(0, 1, 2), (0, 2, 3)], look, uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
        ob.location = B(at)
        if upright:
            c = ob.constraints.new("LOCKED_TRACK"); c.target = self.eye; c.track_axis = "TRACK_NEGATIVE_Y"; c.lock_axis = "LOCK_Z"
        else:
            c = ob.constraints.new("DAMPED_TRACK"); c.target = self.eye; c.track_axis = "TRACK_NEGATIVE_Y"
        ob.visible_shadow = ob.visible_diffuse = ob.visible_transmission = ob.visible_volume_scatter = False
        return ob

    def smoke(self, path, frames=0, start=0, sun=(1.0, .52, .22), sky=(.30, .34, .42), dark=.30, fire=0.0, much=1.0, flip=False, hold=1.0):
        """The look of one of smoke.py's pictures. `dark`: how much light the smoke gives back. The object's own colour tints and thins it."""
        m = bpy.data.materials.new("smoke")
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        new, link = nt.nodes.new, nt.links.new
        t = new("ShaderNodeTexImage"); t.image = self.picture(path, True, frames); t.extension = "CLIP"
        if frames:
            t.image_user.frame_duration, t.image_user.frame_start, t.image_user.frame_offset = frames, 1 - start, -1          # (an offset comes after going round, and would run past the end)
            t.image_user.use_cyclic = t.image_user.use_auto_refresh = True
        if flip:
            uv, back = new("ShaderNodeTexCoord"), new("ShaderNodeMapping")
            back.inputs["Scale"].default_value, back.inputs["Location"].default_value = (-1, 1, 1), (1, 0, 0)
            link(uv.outputs["UV"], back.inputs[0]); link(back.outputs[0], t.inputs[0])
        split = new("ShaderNodeSeparateColor"); link(t.outputs[0], split.inputs[0])
        def scaled(colour, by, k):
            n = new("ShaderNodeVectorMath"); n.operation = "SCALE"; n.inputs[0].default_value = tuple(c * k for c in colour); link(by, n.inputs[3]); return n.outputs[0]
        def add(a, b):
            n = new("ShaderNodeVectorMath"); n.operation = "ADD"; link(a, n.inputs[0]); link(b, n.inputs[1]); return n.outputs[0]
        lit = add(scaled(sun, split.outputs[0], dark * 2.1), scaled(sky, split.outputs[2], dark))
        info = new("ShaderNodeObjectInfo")
        tint = new("ShaderNodeVectorMath"); tint.operation = "MULTIPLY"; link(lit, tint.inputs[0]); link(info.outputs["Color"], tint.inputs[1])
        cover = new("ShaderNodeMath"); cover.operation = "MULTIPLY"; link(t.outputs[1], cover.inputs[0]); link(info.outputs["Alpha"], cover.inputs[1])
        thin = new("ShaderNodeMath"); thin.operation = "MULTIPLY"; link(cover.outputs[0], thin.inputs[0]); thin.inputs[1].default_value = much
        glow = new("ShaderNodeEmission"); link(tint.outputs[0], glow.inputs[0])
        mix = new("ShaderNodeMixShader"); link(thin.outputs[0], mix.inputs[0]); link(new("ShaderNodeBsdfTransparent").outputs[0], mix.inputs[1]); link(glow.outputs[0], mix.inputs[2])
        last = mix.outputs[0]
        if fire:
            ramp = new("ShaderNodeValToRGB")
            for p, c in ((.0, (0, 0, 0)), (.18, (.10, .012, .002)), (.42, (.85, .13, .012)), (.72, (1.0, .32, .04)), (1.0, (1.0, .64, .20))):
                e = ramp.color_ramp.elements.new(p) if p not in (0.0, 1.0) else ramp.color_ramp.elements[0 if p == 0 else -1]
                e.position, e.color = p, (*c, 1)
            link(split.outputs[1], ramp.inputs[0])
            strong = new("ShaderNodeMath"); strong.operation = "MULTIPLY"; link(split.outputs[1], strong.inputs[0]); strong.inputs[1].default_value = fire
            hot = new("ShaderNodeEmission"); link(ramp.outputs[0], hot.inputs[0]); link(strong.outputs[0], hot.inputs[1])
            both = new("ShaderNodeAddShader"); link(last, both.inputs[0]); link(hot.outputs[0], both.inputs[1]); last = both.outputs[0]
        link(last, new("ShaderNodeOutputMaterial").inputs[0])
        return m

    def column(self, at, tall, start=0, flip=False, dark=.16, much=1.0):
        """A column of smoke."""
        look = self.smoke(self.files + "/fx/plume_0000.png", 150, start, dark=dark, flip=flip, much=much)
        return self.sprite("column", at, tall * 448 / 1008, tall, look, foot=True, middle=.73 if flip else .27)

    def fire(self, at, tall, start=0, light=600, power=2.4):
        """A fire, and the light it throws, never quite steady."""
        look = self.smoke(self.files + "/fx/flames_0000.png", 60, start, fire=power)
        ob = self.sprite("fire", at, tall * 384 / 654, tall, look, foot=True)
        if light:
            l = self.lamp((at[0], at[1] + tall * .3, at[2]), light, (1.0, .42, .12), tall * .22)
            rng = random.Random(start + 7)
            self.keys(l.data, "energy", [(f, light * (.72 + .2 * math.sin(f * .9 + start) * math.sin(f * .37) + .28 * rng.random())) for f in range(0, 200, 2)])
        return ob

    def drift(self, at, wide, move=(.4, 0, 0), kind=0, much=.5, dark=.5, tint=(1, 1, 1), flip=False, frames=200, grow=.05):
        """A bank of thin smoke going by."""
        look = self.smoke(self.files + "/fx/puff_%d.png" % kind, dark=dark, flip=flip, much=much)
        ob = self.sprite("drift", at, wide, wide, look, upright=False)
        ob.color = (*tint, 1)
        a, b = Vector(at), Vector(at) + Vector(move) * (frames / FPS)
        self.keys(ob, "location", [(0, B(a)), (frames, B(b))])
        self.keys(ob, "scale", [(0, (1, 1, 1)), (frames, (1 + grow * frames / FPS,) * 3)])
        return ob

    def blast(self, at, wide, frame, speed=1.0, light=9000, power=1.5, dark=.42, name="blast", many=72, flip=False):
        """An explosion that starts at a frame. speed: pictures to a frame of film (1.33 is life)."""
        shown = int(many / speed)
        for k in range(shown):
            pic = min(int(k * speed), many - 1)
            look = self.smoke(self.files + "/fx/%s_%04d.png" % (name, pic), dark=dark, fire=power, flip=flip)
            ob = self.sprite("blast", at, wide, wide * 686 / 768, look, foot=True)
            self.only(ob, frame + k, frame + k + 1)
        if light:
            l = self.lamp((at[0], at[1] + wide * .22, at[2]), 0, (1.0, .52, .2), wide * .12)
            self.keys(l.data, "energy", [(frame - 1, 0), (frame, light)] + [(frame + k, light * math.exp(-k * speed / 7.5)) for k in range(1, int(40 / speed))] + [(frame + int(40 / speed), 0)])

    def rocket(self, gun, g, frame, way, smoke=26):
        """What a launcher (its place g, in the game's axes) sends off on this frame: the round itself, its flame behind it, and the smoke it leaves. way: metres out of the launcher, frame by frame."""
        q = self.squad
        model = next(v for k, v in q["read"]("Weapons/" + gun + ".bytes")[1].items() if k.endswith(".Mag"))
        tris = np.concatenate([t for _, t in model["parts"]])
        ob = self.mesh("rocket", model["pos"][:, [0, 2, 1]], tris if q["WIND"] else tris[:, [0, 2, 1]], q["gun_material"](gun), model["nrm"][:, [0, 2, 1]], model["uv"])
        m = Matrix((SWAP @ g @ SWAP).tolist())
        out = (m.to_3x3() @ Vector((0, 1, 0))).normalized()
        tail, last = float(model["pos"][:, 2].min()), frame + len(way)
        ob.rotation_euler = m.to_euler()
        self.keys(ob, "location", [(frame + k, m.to_translation() + out * d) for k, d in enumerate(way)])
        self.only(ob, frame, last)
        for k in range(3):
            w, long_ = .10, .85
            f = self.mesh("jet", [(-w, 0, 0), (-w, -long_, 0), (w, -long_, 0), (w, 0, 0)], [(0, 1, 2), (0, 2, 3)], self.flash_look("side%d" % k), uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
            f.parent = ob; f.location = (0, tail + .04, 0); f.rotation_euler = (0, k * math.pi / 3, 0)
            f.visible_shadow = f.visible_diffuse = False
            self.only(f, frame + 1, last)
        l = self.lamp((0, 0, 0), 0, (1.0, .62, .28), .08)
        l.parent = ob; l.location = (0, tail - .25, 0)
        self.keys(l.data, "energy", [(-1, 0.0), (frame + 1, 90.0), (last, 0.0)], True)
        # The smoke stands where the round has been.
        at, step = .75, .17
        while at < way[-1]:
            k = next(k for k, d in enumerate(way) if d > at)
            p = m @ Vector((0, tail, 0)) + out * at
            self.puff((p.x, p.z, p.y), self.rng.uniform(.6, .95), frame + k, smoke, (1, .96, .92), .6, .12, dark=.8)
            at += step

    # ---- things that move

    def keys(self, thing, path, values, step=False):
        """Lays keys straight down: [(frame, value or values)]."""
        thing.animation_data or thing.animation_data_create()
        action = thing.animation_data.action or bpy.data.actions.new("keys")
        thing.animation_data.action = action
        many = len(values[0][1]) if hasattr(values[0][1], "__len__") else 0
        for k in range(max(many, 1)):
            c = action.fcurves.find(path, index=k) or action.fcurves.new(path, index=k)
            c.keyframe_points.add(len(values))
            c.keyframe_points.foreach_set("co", np.array([(f, v[k] if many else v) for f, v in values], float).ravel())
            for p in c.keyframe_points:
                p.interpolation = "CONSTANT" if step else "LINEAR"
            c.update()

    def only(self, ob, first, last):
        """Seen only from one frame until another."""
        # (Put away on the frame before the film starts, so nothing may be shown before that.)
        self.keys(ob, "hide_render", [(-1, 1.0)] + ([(max(first, 0), 0.0), (last, 1.0)] if last > 0 else []), True)

    def flash_look(self, kind):
        """A gun's flash, from the side or from in front, drawn here."""
        key = "flash" + kind
        if key in self.looks:
            return self.looks[key]
        rng = np.random.default_rng(int(kind[-1]) + 3)
        high, wide = (256, 512) if kind.startswith("side") else (384, 384)
        y, x = np.mgrid[0:high, 0:wide].astype(float)
        if kind.startswith("side"):
            x, y = x / wide, (y / high - .5) * 2
            a = np.zeros_like(x)
            for _ in range(26):
                along, way, thick = rng.uniform(.35, .97), rng.normal() * .38, rng.uniform(.05, .12)
                d = np.abs(y - way * x ** .8) / (thick * (1 - x / along * .9).clip(.05) * (.25 + 2.3 * x).clip(0, 1.1))
                a += np.exp(-d ** 2) * (1 - x / along).clip(0) ** .7 * rng.uniform(.3, .8)
            a += 1.8 * np.exp(-(x / .22) ** 2 - (y / .26) ** 2)
            a *= np.clip(x / .02, 0, 1)
        else:
            x, y = x / wide * 2 - 1, y / high * 2 - 1
            r, w = np.hypot(x, y), np.arctan2(y, x)
            a = 1.6 * np.exp(-(r / .20) ** 2) + .25 * np.exp(-(r / .5) ** 2)
            for k in range(7):
                at = k * 2 * math.pi / 7 + rng.uniform(-.3, .3); long_ = rng.uniform(.45, .98)
                d = np.abs((w - at + math.pi) % (2 * math.pi) - math.pi) * r / (.05 + .10 * r)
                a += np.exp(-d ** 2) * (1 - r / long_).clip(0) ** .8 * 1.1
            a *= np.clip((1 - r) / .1, 0, 1)
        a = a.clip(0, 2.2)
        rgba = np.stack([a * 1.0, a ** 1.35 * .52, a ** 1.9 * .20, np.ones_like(a)], -1).astype(np.float32)
        i = bpy.data.images.new(key, wide, high, float_buffer=True)
        i.colorspace_settings.name = "Non-Color"
        i.pixels.foreach_set(rgba.ravel()); i.update(); i.pack()
        m = bpy.data.materials.new(key)
        m.use_nodes = True
        nt = m.node_tree
        nt.nodes.clear()
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = i; t.extension = "CLIP"
        e = nt.nodes.new("ShaderNodeEmission"); e.inputs[1].default_value = 26.0; nt.links.new(t.outputs[0], e.inputs[0])
        s = nt.nodes.new("ShaderNodeAddShader"); nt.links.new(e.outputs[0], s.inputs[0]); nt.links.new(nt.nodes.new("ShaderNodeBsdfTransparent").outputs[0], s.inputs[1])
        nt.links.new(s.outputs[0], nt.nodes.new("ShaderNodeOutputMaterial").inputs[0])
        self.looks[key] = m
        return m

    def flash(self, muzzle, frame, size=.55, light=260, seen=1):
        """The burst at a muzzle (a matrix in Blender's axes whose y runs out of the barrel) for one frame."""
        k = self.rng.randrange(3)
        look, star = self.flash_look("side%d" % k), self.flash_look("face%d" % k)
        size *= self.rng.uniform(.8, 1.2)
        for q in range(3):
            turn = muzzle @ Matrix.Rotation(self.rng.uniform(0, .6) + q * math.pi / 3, 4, "Y")
            w = size * .28
            ob = self.mesh("flash", [(-w, 0, 0), (-w, size, 0), (w, size, 0), (w, 0, 0)], [(0, 1, 2), (0, 2, 3)], look, uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
            ob.matrix_world = turn
            ob.visible_shadow = ob.visible_diffuse = False
            self.only(ob, frame, frame + seen)
        w = size * .42
        ob = self.mesh("star", [(-w, 0, -w), (w, 0, -w), (w, 0, w), (-w, 0, w)], [(0, 1, 2), (0, 2, 3)], star, uv=[(0, 0), (1, 0), (1, 1), (0, 1)])
        ob.matrix_world = muzzle @ Matrix.Translation((0, size * .12, 0)) @ Matrix.Rotation(self.rng.uniform(0, 6.28), 4, "Y")
        ob.visible_shadow = ob.visible_diffuse = False
        self.only(ob, frame, frame + seen)
        if light:
            l = self.lamp((0, 0, 0), 0, (1.0, .62, .28), .05)
            l.location = (muzzle @ Vector((0, size * .3, 0)))
            self.keys(l.data, "energy", [(-1, 0.0), (frame, light), (frame + seen, 0.0)], True)

    def tracer(self, a, b, frame, pace=150.0, long_=5.0, thick=.011, glow=26.0, colour=(1.0, .30, .06)):
        """A glowing round from one place to another."""
        a, b = B(a), B(b)
        way = (b - a)
        far = way.length
        way.normalize()
        look = self.plain("tracer%s%.0f" % (colour, glow), (0, 0, 0), 1, 0, colour, glow)
        long_ = min(long_, far * .6)
        ps = [(math.cos(k * 2.0944) * thick, 0, math.sin(k * 2.0944) * thick) for k in range(3)] + [(0, long_, 0)] + [(0, -.05, 0)]
        ob = self.mesh("tracer", ps, [(0, 1, 3), (1, 2, 3), (2, 0, 3), (1, 0, 4), (2, 1, 4), (0, 2, 4)], look)
        ob.rotation_euler = way.to_track_quat("Y", "Z").to_euler()
        ob.visible_shadow = ob.visible_diffuse = False
        frames = max(1.0, (far - long_) / pace * FPS)
        self.keys(ob, "location", [(frame, a), (frame + frames, a + way * (far - long_))])
        self.only(ob, frame, math.ceil(frame + frames))

    def cases(self, port, right, frame, size=(.0055, .045), life=40):
        """A spent case thrown out to the right, tumbling to the floor."""
        r, h = size
        if "case" not in self.flat:
            ring = [(math.cos(k * math.pi / 5) * r, math.sin(k * math.pi / 5) * r) for k in range(10)]
            ps = [(x, y, z) for z in (-h / 2, h * .32) for x, y in ring] + [(x * .65, y * .65, h / 2) for x, y in ring]
            ts = [t for a in (0, 10) for k in range(10) for t in ((a + k, a + (k + 1) % 10, a + 10 + (k + 1) % 10), (a + k, a + 10 + (k + 1) % 10, a + 10 + k))] + [(0, k + 1, k) for k in range(1, 9)]
            self.flat["case"] = self.mesh("case", ps, ts, self.plain("brass", (.80, .50, .16), .28, 1.0))
            self.flat["case"].hide_render = True
        ob = bpy.data.objects.new("case", self.flat["case"].data)
        self.stage.objects.link(ob)
        rng = self.rng
        v = right * rng.uniform(1.9, 2.8) + Vector((rng.uniform(-.3, .3), rng.uniform(-.3, .3), rng.uniform(1.2, 2.0)))
        p, spin, turn = port.copy(), Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))).normalized(), rng.uniform(0, 6)
        rate, at = rng.uniform(18, 34), []
        face = []
        for f in range(life):
            at.append((frame + f, p.copy())); face.append((frame + f, Quaternion(spin, turn)))
            for _ in range(4):
                v.z -= 9.81 / FPS / 4; p = p + v / FPS / 4
                if p.z < .012 and v.z < 0:
                    p.z = .012; v = Vector((v.x * .55, v.y * .55, -v.z * .38)); rate *= .6
                turn += rate / FPS / 4
        for k in range(1, len(face)):
            if face[k][1].dot(face[k - 1][1]) < 0: face[k][1].negate()
        ob.rotation_mode = "QUATERNION"
        self.keys(ob, "location", at); self.keys(ob, "rotation_quaternion", face)
        self.only(ob, frame, 9999)

    def puff(self, at, wide, frame, life=16, tint=(1, 1, 1), much=.8, rise=.25, kind=None, dark=.55):
        """Dust knocked up: it jumps out, hangs and thins away."""
        look = self.smoke(self.files + "/fx/puff_%d.png" % (self.rng.randrange(5) if kind is None else kind), dark=dark, much=much, flip=self.rng.random() < .5)
        ob = self.sprite("puff", at, wide, wide, look, upright=False)
        self.keys(ob, "location", [(frame + k, B((at[0], at[1] + rise * (k / life) ** .6, at[2]))) for k in range(life + 1)])
        self.keys(ob, "scale", [(frame + k, (.18 + .82 * (1 - math.exp(-4.5 * k / life)),) * 3) for k in range(life + 1)])
        self.keys(ob, "color", [(frame + k, (*tint, (1 - k / life) ** 1.4)) for k in range(life + 1)])
        self.only(ob, frame, frame + life)
        return ob

    def impact(self, at, out, frame, wide=.5, sparks=5, tint=(.95, .9, .82)):
        """Where a round strikes: dust, a few sparks, chips of concrete."""
        at, out = np.array(at, float), np.array(out, float)
        self.puff(tuple(at + out * wide * .25), wide, frame, 15, tint)
        for _ in range(sparks):
            way = out + np.array([self.rng.gauss(0, .55), self.rng.gauss(.25, .5), self.rng.gauss(0, .55)])
            way /= np.linalg.norm(way)
            self.tracer(tuple(at), tuple(at + way * self.rng.uniform(.5, 1.6)), frame, 9, .07, .0018, 30.0, (1.0, .42, .12))

    def thrown(self, make, at, speed, frame, spin=(4, 12), slow=1.0, floor=.1, last=200, bounce=.32, tumble=None):
        """Something flung through the air, tumbling and bouncing. make: an object or list of them, modelled round their own middle.
        tumble: (axis, how fast) when it has to be just so."""
        rng = self.rng
        p, v = B(at), B(speed)
        axis, turn, rate = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1))).normalized(), 0.0, rng.uniform(*spin)
        if tumble: axis, rate = Vector(tumble[0]).normalized(), tumble[1]
        where, face = [(frame - 1, p.copy())], [(frame - 1, Quaternion())]
        dt = slow / FPS / 4
        for f in range(frame, last):
            for _ in range(4):
                v.z -= 9.81 * dt; p = p + v * dt; turn += rate * dt
                if p.z < floor and v.z < 0:
                    p.z = floor; v = Vector((v.x * .6, v.y * .6, -v.z * bounce)); rate *= .55
            where.append((f, p.copy())); face.append((f, Quaternion(axis, turn)))
        for k in range(1, len(face)):
            if face[k][1].dot(face[k - 1][1]) < 0: face[k][1].negate()
        root = bpy.data.objects.new("thrown", None)
        self.stage.objects.link(root)
        root.rotation_mode = "QUATERNION"
        self.keys(root, "location", where); self.keys(root, "rotation_quaternion", face)
        for o in (make if isinstance(make, list) else [make]):
            o.matrix_world = Matrix.Translation(-B(at)) @ o.matrix_world
            o.parent = root
        root["end"] = [where[-1][1].x, where[-1][1].z, where[-1][1].y]
        return root

    def model(self, file, name, look, scale=1.0):
        """A rigid model out of one of the game's files. look: a material by zone."""
        m = self.squad["read"](file)[1][name]
        pos, nrm = m["pos"] * scale, m["nrm"]
        T = np.concatenate([t for _, t in m["parts"]]); Z = np.concatenate([np.full(len(t), k) for k, (_, t) in enumerate(m["parts"])])
        f = pos[T]; out = (np.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0]) * nrm[T].sum(1)).sum()
        ob = self.mesh(name, pos[:, [0, 2, 1]], T[:, [0, 2, 1]] if out > 0 else T, [look.get(z) or look[None] for z, _ in m["parts"]], nrm[:, [0, 2, 1]], m["uv"])
        ob.data.polygons.foreach_set("material_index", Z.astype(np.int32))
        return ob

    # ---- the camera

    def camera(self):
        c = bpy.data.cameras.new("eye")
        c.sensor_width, c.clip_start, c.clip_end = 36, .02, 1200
        self.eye = bpy.data.objects.new("eye", c)
        self.stage.objects.link(self.eye)
        self.scene.camera = self.eye

    def film(self, path, first, last, shake=0.0, seed=1, jolts=(), focus=None):
        """path(t) -> (eye, what it looks at, roll, field of view across), t in seconds; every frame from first to last."""
        rng = np.random.default_rng(seed)
        waves = [(rng.uniform(.5, 1.4), rng.uniform(0, 6.3)) for _ in range(6)] + [(rng.uniform(2.2, 4.6), rng.uniform(0, 6.3)) for _ in range(6)]
        place, face, lens, sharp, before = [], [], [], [], None
        for f in range(first - 2, last + 3):
            t = f / FPS
            eye, to, roll, fov = path(t)
            sway = [math.sin(6.283 * w[0] * t + w[1]) * (1.0 if k < 6 else .28) for k, w in enumerate(waves)]
            jolt = [0.0, 0.0, 0.0]
            for at, much in jolts:
                s = t - at
                if s >= 0:
                    e = much * math.exp(-s * 7)
                    jolt = [j + e * math.sin(s * w + q) for j, w, q in zip(jolt, (61, 47, 53), (0, 1.3, 2.1))]
            m = (B(to) - B(eye)).to_track_quat("-Z", "Y").to_matrix().to_4x4()
            turn = Matrix.Rotation(math.radians(roll + shake * .5 * (sway[4] + sway[10]) + jolt[2] * 1.5), 4, "Z") @ Matrix.Rotation(math.radians(shake * (sway[0] + sway[6]) + jolt[0]), 4, "X") @ Matrix.Rotation(math.radians(shake * (sway[1] + sway[7]) + jolt[1]), 4, "Y")
            q = (m @ turn).to_quaternion()
            if before and before.dot(q) < 0: q.negate()
            before = q
            place.append((f, B(eye) + Vector((sway[2] + sway[8], sway[3] + sway[9], sway[5] + sway[11])) * shake * .012)); face.append((f, q)); lens.append((f, 18 / math.tan(math.radians(fov) / 2)))
            if focus: sharp.append((f, max(.1, focus[0](t) if callable(focus[0]) else focus[0])))
        self.eye.rotation_mode = "QUATERNION"
        self.keys(self.eye, "location", place); self.keys(self.eye, "rotation_quaternion", face); self.keys(self.eye.data, "lens", lens)
        if focus:
            self.eye.data.dof.use_dof = True; self.eye.data.dof.aperture_fstop = focus[1]
            self.keys(self.eye.data.dof, "focus_distance", sharp) if False else self.keys(self.eye.data, "dof.focus_distance", sharp)
        self.scene.frame_start, self.scene.frame_end = first, last


# ---------------------------------------------------------------------------- the soldiers

ARMIES = {
    "olive": dict(tones=[(.36, .38, .24), (.22, .27, .16), (.34, .25, .17), (.10, .11, .09)], gear=(.30, .31, .22), tone=(.72, .52, .40), seed=3),
    "olive2": dict(tones=[(.36, .38, .24), (.22, .27, .16), (.34, .25, .17), (.10, .11, .09)], gear=(.27, .27, .20), tone=(.46, .31, .22), seed=3),
    "night": dict(tones=[(.25, .27, .30), (.17, .19, .22), (.33, .36, .39), (.09, .10, .12)], gear=(.13, .14, .15), tone=(.82, .64, .53), seed=11),
    "sand": dict(tones=[(.62, .54, .41), (.50, .42, .30), (.70, .64, .51), (.36, .29, .20)], gear=(.44, .37, .27), tone=(.56, .38, .28), seed=7),
}


def curve(points, u):
    """A smooth loop through (when, how much), u from 0 to 1."""
    u %= 1.0
    n = len(points)
    for k in range(n):
        a, b = points[k], points[(k + 1) % n]
        bx = b[0] + (1 if k == n - 1 else 0)
        x = u if u >= a[0] else u + 1
        if a[0] <= x < bx:
            before, after = points[k - 1], points[(k + 2) % n]
            s = (x - a[0]) / (bx - a[0])
            wrap = lambda p, q: p - q if p - q > 0 else p - q + 1
            ma = (b[1] - before[1]) / (wrap(b[0], before[0]) or 1) * (bx - a[0])
            mb = (after[1] - a[1]) / (wrap(after[0], a[0]) or 1) * (bx - a[0])
            return (2 * s ** 3 - 3 * s * s + 1) * a[1] + (s ** 3 - 2 * s * s + s) * ma + (-2 * s ** 3 + 3 * s * s) * b[1] + (s ** 3 - s * s) * mb
    return points[0][1]


# Thigh forward, knee folded, toes down, round one stride of one leg from when the foot lands.
GAITS = {
    "run": dict(stride=2.9, lean=13, thigh=[(0, 30), (.12, 12), (.30, -20), (.40, -22), (.55, 12), (.72, 50), (.88, 44)], knee=[(0, 20), (.12, 36), (.30, 18), (.40, 32), (.55, 98), (.72, 92), (.88, 34)], foot=[(0, -6), (.10, 2), (.26, 28), (.38, 42), (.55, 24), (.75, 0), (.90, -8)], air=.05, sway=7),
    "jog": dict(stride=2.1, lean=9, thigh=[(0, 26), (.14, 12), (.36, -14), (.46, -14), (.60, 14), (.76, 38), (.90, 34)], knee=[(0, 16), (.14, 32), (.36, 18), (.46, 34), (.60, 78), (.76, 66), (.90, 26)], foot=[(0, -8), (.10, 0), (.34, 24), (.45, 34), (.60, 18), (.80, -2), (.92, -10)], air=.025, sway=6),
    "walk": dict(stride=1.5, lean=4, thigh=[(0, 24), (.15, 17), (.35, 2), (.55, -13), (.65, -5), (.80, 20), (.92, 27)], knee=[(0, 5), (.15, 18), (.35, 8), (.55, 28), (.68, 60), (.82, 42), (.94, 7)], foot=[(0, -14), (.10, 0), (.40, 2), (.55, 24), (.65, 20), (.82, -4), (.94, -14)], air=0, sway=4),
    "sneak": dict(stride=1.2, lean=12, thigh=[(0, 42), (.15, 36), (.35, 24), (.55, 8), (.65, 18), (.80, 42), (.92, 47)], knee=[(0, 34), (.15, 46), (.35, 44), (.55, 52), (.68, 84), (.82, 68), (.94, 38)], foot=[(0, -10), (.10, 0), (.40, 4), (.55, 22), (.65, 16), (.82, -4), (.94, -12)], air=0, sway=3),
}


class Soldier:
    """One of the game's soldiers, armed, as one skin over the game's own bones and one more for the gun."""

    def __init__(self, world, army, gun, armor=1, head=("Helmet",), back=None, far=False, red=False, seed=0, without=()):
        self.world, self.gun, self.seed = world, gun, seed
        q = world.squad
        key = "army" + army
        if key not in world.flat:
            a = ARMIES[army]
            if "SOLDIER" not in q:
                q["BONES"], q["SOLDIER"] = q["read"]("Soldier.bytes")
                _, q["ARMOR"] = q["read"]("Armor.bytes")
                _, q["GEAR"] = q["read"]("Gear.bytes")
                q["HANDS"] = {s: q["read"]("Hand" + s + ".bytes")[1] for s in "RL"}
                p, n, t = q["SOLDIER"]["Body"]["pos"], q["SOLDIER"]["Body"]["nrm"], q["SOLDIER"]["Body"]["parts"][0][1]
                facing = (np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]) * n[t].sum(1)).sum(1)
                q["WIND"] = bool((facing < 0).sum() > (facing > 0).sum())
                q["UNIFORM_PRINT"] = q["texel_scale"](q["SOLDIER"]["Uniform"]) / .62
                q["KIT_PRINT"] = q["texel_scale"](q["SOLDIER"]["Kit"]) / .62
            world.flat[key] = q["army"](army, a["tones"], a["gear"], a["tone"], a["seed"])
        looks = world.flat[key]
        self.bones = list(q["BONES"])
        order = self.bones + ["Gun"]
        pieces = []                                             # model, looks by zone, (bone, bone, share) or one bone
        S = q["SOLDIER"]
        pieces += [(S["Body"], looks["Body"], None, None), (S["Uniform"], looks["Uniform"], None, None), (S["Kit"], looks["Kit"], None, None)]
        for part, model in q["ARMOR"].items():
            if part.startswith("Armor") and int(part[-1]) <= armor and not (part.startswith("ArmorHead") and "Helmet" not in head and armor < 2):
                pieces.append((model, looks["Armor"], None, None))
        wearing = [h for h in head if not (h == "Helmet" and armor >= 1)]
        for thing in wearing:
            own = dict(looks["Kit plain"])
            if thing.startswith("Hair"): own = {8: looks["hair"], 1: looks["Kit plain"][1]}
            pieces.append((q["GEAR"][thing], own, self.bones.index("Head"), None))
        if back:
            pieces.append((q["GEAR"][back], dict(looks["Kit plain"]), self.bones.index("Torso"), None))
        hold = world.holds[gun]
        for side, title in (("R", "Grip"), ("L", "Support")):
            if title in hold:
                model = q["HANDS"][side]["HandFar" if far else "Hand"]
                b = np.array(hold[title]["bones"]).reshape(-1, 4, 4)
                pos, nrm = q["posed"](model, b)
                pieces.append((dict(model, pos=pos, nrm=nrm), looks["Hands"], len(self.bones), None))
        self.points = {}
        if gun.startswith("melee"):
            source = {k: v for k, v in q["read"]("Guns.bytes")[1].items() if k == gun or k.startswith(gun + ".")}
        else:
            source = q["read"]("Weapons/" + gun + ".bytes")[1]
        for part, model in source.items():
            self.points.update({(part.split(".")[1] + "." if "." in part else "") + k: v for k, v in model["points"].items()})
            if part.endswith((".Mount", ".Round", *without)): continue
            if gun.startswith("melee"):
                look = {zone: looks["Kit plain"].get(zone, looks["Kit plain"][2]) for zone, _ in model["parts"]}
            else:
                finish = q["gun_material"](gun)
                look = {zone: finish for zone, _ in model["parts"]}
            pieces.append((model, look, len(self.bones), None))
        # All of it one mesh.
        P, N, U, T, Z, G, mats, at = [], [], [], [], [], [], [], 0
        groups = [{} for _ in order]
        for model, look, bone, _ in pieces:
            pos, nrm, n = model["pos"], model["nrm"], len(model["pos"])
            P.append(pos); N.append(nrm); U.append(model["uv"])
            for zone, tris in model["parts"]:
                m = look.get(zone) or next(iter(look.values()))
                if m not in mats: mats.append(m)
                T.append(tris + at); Z.append(np.full(len(tris), mats.index(m)))
            if bone is not None:
                groups[bone].setdefault(1.0, []).append(np.arange(at, at + n))
            else:
                b0, b1, w = model["hold"]
                w = np.round(w * 50) / 50
                for bones_, share in ((b0, 1 - w), (b1, w)):
                    for b in np.unique(bones_):
                        for s in np.unique(share[bones_ == b]):
                            if s > 0: groups[b].setdefault(float(s), []).append(np.where((bones_ == b) & (share == s))[0] + at)
            at += n
        P, N, U, T, Z = (np.concatenate(v) for v in (P, N, U, T, Z))
        T = T if q["WIND"] else T[:, [0, 2, 1]]
        ob = world.mesh("soldier", P[:, [0, 2, 1]], T, mats, N[:, [0, 2, 1]], U)
        ob.data.polygons.foreach_set("material_index", Z.astype(np.int32))
        for name, shares in zip(order, groups):
            g = ob.vertex_groups.new(name=name)
            for s, lists in shares.items():
                g.add(np.concatenate(lists).tolist(), s, "ADD")
        if far:
            # Far away a third of it is plenty.
            m = ob.modifiers.new("less", "DECIMATE"); m.ratio = .30
            bpy.context.view_layer.update()
            graph = bpy.context.evaluated_depsgraph_get()
            less = bpy.data.meshes.new_from_object(ob.evaluated_get(graph), preserve_all_data_layers=True, depsgraph=graph)
            ob.modifiers.clear(); ob.data = less
            less.use_auto_smooth = True; less.auto_smooth_angle = 1.0
            print("far soldier", len(P), "->", len(less.vertices), "points,", len(ob.vertex_groups), "groups,", sum(1 for v in less.vertices if not v.groups), "loose,", len(less.materials), "looks")
        rig = bpy.data.objects.new("bones", bpy.data.armatures.new("bones"))
        world.stage.objects.link(rig)
        bpy.context.view_layer.objects.active = rig
        bpy.ops.object.mode_set(mode="EDIT")
        for name in order:
            e = rig.data.edit_bones.new(name)
            e.head, e.tail = (0, 0, 0), (0, .1, 0)
        bpy.ops.object.mode_set(mode="OBJECT")
        for b in rig.pose.bones: b.rotation_mode = "QUATERNION"
        m = ob.modifiers.new("bones", "ARMATURE"); m.object = rig
        ob.parent = rig
        self.skin, self.rig, self.order, self.track = ob, rig, order, {}
        for slot in mats:               # the band on the arm: whose side this one is on
            if "armband" in slot.name:
                for n in slot.node_tree.nodes:
                    if n.type == "MIX" and not n.inputs[6].is_linked: n.inputs[6].default_value = (*linear((.60, .12, .08) if red else (.12, .22, .47)), 1)
        wrist = {s: (None, np.array(hold[t]["wrist"]).reshape(4, 4)) for s, t in (("R", "Grip"), ("L", "Support")) if t in hold}
        self.profile = dict(points=dict(self.points), hands=wrist, held="blade" if gun.startswith("melee") else "handgun" if gun.startswith(("pistol", "sg_sawed", "melee")) else "shoulder")

    def pose(self, gait=None, phase=0.0, pitch=0.0, stance="stand", kick=0.0, blade=None, carry=None, look=None, lean=0.0, drop=0.0, twist=0.0, seat=None):
        """The bones (over their places at rest) for a moment, in the game's axes. phase: strides gone, left foot landing at 0."""
        if gait and not carry: pitch -= GAITS[gait]["lean"] + lean          # (running leans the whole body forward: the gun is held level all the same)
        motion = dict(speed=0 if not gait else 5.6, phase=math.pi / 2, pitch=pitch, stance=stance)
        if blade is not None: motion["blade"] = blade
        if carry: motion["carry"] = carry
        if look: motion["look"] = look
        if seat: motion["seat"] = seat
        profile = self.profile
        world, gun = R.pose_bones(motion, profile)
        bones = {n: np.array(world[n] @ Matrix.Translation(-R.PIVOT[n])) for n in self.bones}
        bones["Gun"] = np.array(gun) @ np.array(Matrix.Translation((0, kick * .25, -kick)) @ Matrix.Rotation(-kick * 1.1, 4, "X"))
        if not gait and not (lean or drop or twist):
            return bones
        g = GAITS[gait] if gait else None
        hip = np.array(world["Pelvis"].to_translation())
        if g:
            s = 2 * math.pi * phase
            sway, bend = g["sway"], g["lean"] + lean
            turn = R.unity_euler(bend + 1.6 * math.cos(2 * s), sway * math.sin(s) + twist, 2.2 * math.cos(s))
            hips = R.unity_euler(bend * .35, -sway * 1.2 * math.sin(s) + twist * .6, -2.4 * math.cos(s))
        else:
            turn, hips = R.unity_euler(lean, twist, 0), R.unity_euler(lean * .35, twist * .6, 0)
        rest = {n: np.array(R.PIVOT[n]) for n in self.bones}
        lower, low = {}, 9.0
        base = np.eye(4)
        old_hips = np.array(world["Pelvis"])[:3, :3]
        if g:
            for side, off in (("L", 0.0), ("R", .5)):
                u = phase + off
                thigh, knee, toe = curve(g["thigh"], u), curve(g["knee"], u), curve(g["foot"], u)
                h = np.array(hips)[:3, :3]
                a = h @ np.array(R.unity_euler(-thigh, 0, 1.5 if side == "R" else -1.5))[:3, :3]
                b = a @ np.array(R.unity_euler(knee, 0, 0))[:3, :3]
                c = np.array(R.unity_euler(toe, 0, 0))[:3, :3]
                top = hip + h @ (rest["Thigh" + side] - rest["Pelvis"])
                mid = top + a @ (rest["Shin" + side] - rest["Thigh" + side])
                end = mid + b @ (rest["Foot" + side] - rest["Shin" + side])
                for n, r, at in (("Thigh", a, top), ("Shin", b, mid), ("Foot", c, end)):
                    m = np.eye(4); m[:3, :3] = r; m[:3, 3] = at - r @ rest[n + side]
                    lower[n + side] = m
                # The lowest of heel and toes.
                ankle = rest["Foot" + side]
                for q in ((0, 0, -.075), (0, 0, .17)):
                    low = min(low, (end + c @ (np.array((0, -ankle[1], 0)) + np.array(q)))[1])
            fly = g["air"] * max(0.0, math.sin(2 * s * 1.0 - 1.9)) if g["air"] else 0.0
            up = -low + fly
            m = np.eye(4); m[:3, :3] = np.array(hips)[:3, :3]; m[:3, 3] = hip - m[:3, :3] @ rest["Pelvis"]
            lower["Pelvis"] = m
        else:
            up = 0.0
        whole = np.eye(4); whole[:3, :3] = np.array(turn)[:3, :3]; whole[:3, 3] = hip - whole[:3, :3] @ hip
        lift = np.eye(4); lift[1, 3] = up - drop
        out = {}
        for n, m in bones.items():
            if n in lower: out[n] = lift @ lower[n]
            elif n in ("Pelvis", "ThighL", "ShinL", "FootL", "ThighR", "ShinR", "FootR"): out[n] = m
            else: out[n] = lift @ whole @ m
        return out

    def play(self, first, last, how):
        """how(t) -> (where, yaw, pose): keys for every frame from first to last."""
        places, turns = [], []
        tracks = {n: ([], [], []) for n in self.order}
        for f in range(first - 1, last + 2):
            at, yaw, bones = how(f / FPS)
            root = np.array(Matrix.Translation(at) @ Matrix.Rotation(math.radians(yaw), 4, "Y"))
            self.track[f] = (root, bones)
            places.append((f, B(at))); turns.append((f, (0.0, 0.0, -math.radians(yaw))))
            for n in self.order:
                m = SWAP @ bones[n] @ SWAP
                size = np.linalg.norm(m[:3, 0])
                q = Matrix((m[:3, :3] / max(size, 1e-9)).tolist()).to_quaternion()
                t = tracks[n]
                if t[1] and t[1][-1][1].dot(q) < 0: q.negate()
                t[0].append((f, m[:3, 3])); t[1].append((f, q)); t[2].append((f, (size,) * 3))
        self.world.keys(self.rig, "location", places); self.world.keys(self.rig, "rotation_euler", turns)
        for n, (l, q, s) in tracks.items():
            path = 'pose.bones["%s"].' % n
            self.world.keys(self.rig, path + "location", l); self.world.keys(self.rig, path + "rotation_quaternion", q); self.world.keys(self.rig, path + "scale", s)

    def gun_at(self, frame):
        """The gun's place then, in the game's axes."""
        root, bones = self.track[min(max(frame, min(self.track)), max(self.track))]
        return root @ bones["Gun"]

    def shoot(self, frames, size=.55, light=260, far=None, every=1, cases=True, pace=150.0, seen=1, dark=(), until=None, dust=(.42, 3)):
        """
        Fires on these frames: the flash, the light it throws, a case, and a glowing round (but for the `dark`
        ones) seen for `far` metres. A round leaves straight along the barrel, always: aim the soldier, not the round.
        until(from, towards) -> where it meets something: seen all the way there, and striking it (dust: how wide, how many sparks).
        """
        w = self.world
        for k, f in enumerate(frames):
            g = self.gun_at(f)
            m = SWAP @ g @ SWAP
            muzzle = Vector((m @ np.array([self.points["Muzzle"][0], self.points["Muzzle"][2], self.points["Muzzle"][1], 1]))[:3])
            turn = Matrix((m[:3, :3] / np.linalg.norm(m[:3, 0])).tolist()).to_4x4()
            w.flash(Matrix.Translation(muzzle) @ turn, f, size, light, seen)
            if cases:
                port = Vector((m @ np.array([.02, 0.0, .02, 1]))[:3])
                w.cases(port, turn @ Vector((1, 0, 0)), f)
            if far is not None and k % every == 0:
                at = np.array(muzzle)[[0, 2, 1]]
                along = g[:3, 2] / np.linalg.norm(g[:3, 2]) + np.array([w.rng.gauss(0, .005) for _ in range(3)])
                if until:
                    there = np.array(until(tuple(at), tuple(at + along * far)))
                    off = np.linalg.norm(there - at)
                    if f not in dark and off > 1: w.tracer(at, there, f, pace)
                    if off < far - .5: w.impact(there, (-along[0] * .9, .15, -along[2] * .9), int(math.ceil(f + off / pace * FPS)), *dust)
                elif f not in dark: w.tracer(at, at + along * far, f, pace)


class Hands(Soldier):
    """The player's own arms and gun, before the camera, where the game puts them (Client/Weapons/ViewModelBuilder.cs, FirstPersonArms.cs)."""

    SHOULDER = {"R": (.20, -.26, -.12), "L": (-.18, -.28, -.06)}
    POLE = {"R": (.7, -1, -.2), "L": (-.6, -1, .2)}

    def __init__(self, world, army, gun, armor=0):
        # Only the arms of the uniform and what is strapped to them.
        q = world.squad
        super().__init__(world, army, gun, armor, head=())
        keep = {self.skin.vertex_groups[n].index for n in ("UpperArmL", "ForearmL", "HandL", "UpperArmR", "ForearmR", "HandR", "Gun")}
        import bmesh
        b = bmesh.new(); b.from_mesh(self.skin.data)
        layer = b.verts.layers.deform.active
        gone = [v for v in b.verts if sum(m for g, m in v[layer].items() if g in keep) < .99]
        bmesh.ops.delete(b, geom=gone, context="VERTS")
        b.to_mesh(self.skin.data); b.free()
        self.skin.data.use_auto_smooth = True

    def hold(self, at, turn, kick=0.0):
        """The gun's own place before the eye, and the arms reaching it."""
        gun = Matrix.Translation(at) @ R.unity_euler(*turn) @ Matrix.Translation((0, kick * .22, -kick)) @ Matrix.Rotation(-kick * 1.3, 4, "X")
        bones = {n: np.eye(4) for n in self.bones}
        bones["Gun"] = np.array(gun)
        for side in "RL":
            if side not in self.profile["hands"]: continue
            rest = {k: Vector(R.PIVOT[k + side]) for k in ("UpperArm", "Forearm", "Hand")}
            wrist = (gun @ Matrix(self.profile["hands"][side][1].tolist())).to_translation()
            top = Vector(self.SHOULDER[side])
            a, b = (rest["Forearm"] - rest["UpperArm"]).length, (rest["Hand"] - rest["Forearm"]).length
            to = wrist - top
            far = min(max(to.length, .05), a + b - .002)
            way = to.normalized()
            c = clamp((a * a + far * far - b * b) / (2 * a * far), -1, 1)
            pole = Vector(self.POLE[side]); pole = (pole - way * pole.dot(way)).normalized()
            elbow = top + way * (c * a) + pole * (math.sqrt(1 - c * c) * a)
            up = (rest["Forearm"] - rest["UpperArm"]).rotation_difference(elbow - top).to_matrix().to_4x4()
            low = (rest["Hand"] - rest["Forearm"]).rotation_difference(wrist - elbow).to_matrix().to_4x4()
            bones["UpperArm" + side] = np.array(Matrix.Translation(top) @ up @ Matrix.Translation(-rest["UpperArm"]))
            bones["Forearm" + side] = np.array(Matrix.Translation(elbow) @ low @ Matrix.Translation(-rest["Forearm"]))
            # (The uniform's own open hand is drawn in to the wrist: the glove on the gun is the one seen.)
            bones["Hand" + side] = np.array(Matrix.Translation(wrist) @ low @ Matrix.Diagonal((1e-4, 1e-4, 1e-4, 1)) @ Matrix.Translation(-rest["Hand"]))
        return bones

    def carry(self, first, last, how):
        """how(t) -> (gun's place, its turn, kick). It all rides on the camera."""
        self.play(first, last, lambda t: ((0, 0, 0), 0, self.hold(*how(t))))
        self.rig.animation_data.action.fcurves.remove(self.rig.animation_data.action.fcurves.find("location", index=0))
        self.rig.parent = self.world.eye
        # (The camera looks down its own -z with y up.)
        self.rig.matrix_parent_inverse = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))


# ---------------------------------------------------------------------------- drawing it

def render(world, out, frames, size=(1280, 536), samples=16, threads=2, blur=.5):
    scene = world.scene
    scene.render.engine = "CYCLES"
    c = scene.cycles
    c.samples, c.use_adaptive_sampling, c.use_denoising = samples, False, False
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces, c.transparent_max_bounces = eval(os.environ.get("BOUNCES", "4, 2, 3, 2, 48"))
    c.sample_clamp_indirect, c.sample_clamp_direct = 3.0, 40.0
    c.caustics_reflective = c.caustics_refractive = False
    c.use_light_tree = "TREE" in os.environ
    c.blur_glossy = 1.0
    r = scene.render
    r.film_transparent, r.use_persistent_data, r.resolution_x, r.resolution_y, r.resolution_percentage, r.fps = False, True, *size, 100, FPS
    r.threads_mode, r.threads = "FIXED", threads
    r.use_motion_blur, r.motion_blur_shutter = blur > 0 and "NOBLUR" not in os.environ, blur
    c.motion_blur_position = "CENTER"
    view = scene.view_layers[0]
    view.use_pass_mist = True
    view.cycles.denoising_store_passes = True
    scene.world.mist_settings.start, scene.world.mist_settings.depth, scene.world.mist_settings.falloff = 0, 400, "LINEAR"
    scene.use_nodes = True
    tree = scene.node_tree
    tree.nodes.clear()
    made, save = tree.nodes.new("CompositorNodeRLayers"), tree.nodes.new("CompositorNodeOutputFile")
    save.base_path = out
    save.format.file_format, save.format.color_depth, save.format.exr_codec = "OPEN_EXR", "16", "ZIP"
    save.file_slots.clear()
    tree.links.new(made.outputs["Image"], tree.nodes.new("CompositorNodeComposite").inputs[0])
    for k, (name, socket) in enumerate((("raw", "Image"), ("alb", "Denoising Albedo"), ("nrm", "Denoising Normal"), ("mist", "Mist"))):
        save.file_slots.new(name + "_")
        tree.links.new(made.outputs[socket], save.inputs[k])
    os.makedirs(out, exist_ok=True)
    eyes = {}
    import time
    for f in frames:
        t = time.time()
        scene.frame_set(f)
        e = world.eye.matrix_world
        eyes[f] = dict(turn=[list(v)[:3] for v in e.to_3x3()], lens=world.eye.data.lens / 36, at=list(e.to_translation()), sun=list(world.sun))
        with open(os.path.join(out, "eye_%04d.json" % f), "w") as h:
            json.dump(eyes[f], h)
        bpy.ops.render.render()
        print("FRAME", f, "%.1f s" % (time.time() - t), flush=True)
