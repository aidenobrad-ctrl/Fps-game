"""
The room behind the main menu: the armoury the start-up film ends in, rendered in Blender (Cycles).

  blender -b --python build_room.py -- props FOLDER       fetches the free models and pictures it is furnished with (Poly Haven, CC0)
  blender -b --python build_room.py -- render FOLDER OUT [PERCENT [SAMPLES [LAYER ...]]]
  python3 build_room.py pack OUT [oidnDenoise]            cleans the grain out and packs the game's pictures

The wall is the film's wall: RECOIL hangs on it under the same row of guns, so when the film's
camera pulls back the two are one place. What matters to the menu is where things are, so it is
all set out from a screen 1920 by 1080 (`at`, below): the title and the buttons down the left on
bare concrete, the soldiers right of the middle, the racks and the bench behind them.

Three layers, so that near things move past far ones: the room, two soldiers, and the one in
front. Each is kept once for every group of lights (LIGHTS), as light, not as a finished picture:
Resources/Shaders/MenuRoom.hlsl adds them up, so each lamp can come on by itself.
"""
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(HERE, "..", "..", "game", "Assets", "_Project", "Resources", "Models") + os.sep
UI = os.path.join(HERE, "..", "..", "game", "Assets", "_Project", "Resources", "UI")

# ---------------------------------------------------------------------------- where things are

FAR, EYE = 6.4, 1.35              # the camera: how far from the wall, how high
PER_METRE = 245.0                 # pixels of a 1920 x 1080 screen to a metre of the wall
MARGIN = 1.07                     # the picture is this much larger than the screen, for the camera to move in
SIZE = (2560, 1440)
LIGHTS = ("title", "bench", "rack", "front")
LAYERS = ("room", "pair", "leader")
# How bright each group of lights is when it is on.
GAINS = (0.85, 1.0, 1.0, 1.25)
# The middle of the title; and the two hanging lamps: where across the screen, metres off the wall, metres up.
TITLE = (434, 250)
LAMPS = ((1010, 2.05, 2.60), (1640, 1.75, 2.62))
# How far each layer is from the camera (MenuRoom.hlsl moves them by it).
PAIR, LEADER = 4.2, 2.6

PROPS = ("hanging_industrial_lamp wooden_military_crate old_military_crate ammo_box metal_jerrycan_green metal_toolbox bench_vice_01 "
         "worn_metal_rack vintage_radio_transceiver metal_stool_02 small_oil_can_01 binoculars").split()
CONCRETE = ("concrete_wall_008", "concrete_floor_worn_001", "hangar_concrete_floor")


def at(px, py, away=0.0):
    """Where a point of the screen is, this far in front of the wall: Blender's x, y, z."""
    scale = PER_METRE * FAR / (FAR - away)
    return ((px - 960) / scale, -away, EYE + (540 - py) / scale)


# ---------------------------------------------------------------------------- the free things in it

def fetch(folder):
    def get(url, out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if not os.path.exists(out):
            subprocess.run(["curl", "-sf", "--retry", "3", "-A", "asset-fetch", "-o", out, url], check=True)
        return out
    for name in PROPS + list(CONCRETE):
        with open(get("https://api.polyhaven.com/files/" + name, os.path.join(folder, "info", name + ".json"))) as f:
            info = json.load(f)
        if "gltf" in info:
            whole = info["gltf"]["2k" if "2k" in info["gltf"] else "1k"]["gltf"]
            get(whole["url"], os.path.join(folder, "models", name, name + ".gltf"))
            for path, part in whole["include"].items():
                get(part["url"], os.path.join(folder, "models", name, path))
        else:
            for kind in ("Diffuse", "Rough", "nor_gl"):
                url = (info[kind]["2k"].get("jpg") or info[kind]["2k"]["png"])["url"]
                get(url, os.path.join(folder, "tex", name, kind + "." + url.rsplit(".", 1)[1]))
    print("fetched", len(PROPS), "props")


# ---------------------------------------------------------------------------- the room

def build(folder):
    import bpy
    from mathutils import Matrix, Vector
    sys.path.insert(0, os.path.join(HERE, "..", "blender"))
    import squad_in_blender

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    with open(os.path.join(HERE, "poses.json"), encoding="utf-8") as f:
        poses = json.load(f)
    # The script that puts the game's soldiers in Blender, up to where it sets out a scene of its own.
    squad = dict(NAME="Recoil armoury", FOLDER=os.path.abspath(MODELS) + os.sep, POSES=poses)
    exec(squad_in_blender.IN_BLENDER.split("if NAME in bpy.data.scenes:")[0], squad)

    sets = {}
    for name in LAYERS + ("stage",):
        sets[name] = bpy.data.collections.new(name)
        scene.collection.children.link(sets[name])

    def material(name, colour, rough, metal=0.0, glow=None):
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        b = m.node_tree.nodes["Principled BSDF"]
        b.inputs["Base Color"].default_value = (*colour, 1)
        b.inputs["Roughness"].default_value = rough
        b.inputs["Metallic"].default_value = metal
        if glow:
            b.inputs["Emission Color"].default_value = (*glow[0], 1)
            b.inputs["Emission Strength"].default_value = glow[1]
        return m

    def concrete(name, source, metres, tint, bump, gloss=(0.0, 1.0)):
        """One of the free concretes, this many metres to a repeat, on the mesh's own UVs (in metres)."""
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        nt = m.node_tree
        b = nt.nodes["Principled BSDF"]
        uv = nt.nodes.new("ShaderNodeUVMap")
        size = nt.nodes.new("ShaderNodeVectorMath")
        size.operation = "SCALE"
        size.inputs[3].default_value = 1.0 / metres
        nt.links.new(uv.outputs[0], size.inputs[0])
        def picture(kind, data):
            path = next(os.path.join(folder, "tex", source, f) for f in os.listdir(os.path.join(folder, "tex", source)) if f.startswith(kind))
            node = nt.nodes.new("ShaderNodeTexImage")
            node.image = bpy.data.images.load(path)
            if data:
                node.image.colorspace_settings.name = "Non-Color"
            nt.links.new(size.outputs[0], node.inputs[0])
            return node
        # Large, slow stains, so that the repeat is not seen.
        stain = nt.nodes.new("ShaderNodeTexNoise")
        stain.inputs["Scale"].default_value = 0.55
        stain.inputs["Detail"].default_value = 6.0
        nt.links.new(uv.outputs[0], stain.inputs["Vector"])
        level = nt.nodes.new("ShaderNodeMapRange")
        level.inputs[1].default_value, level.inputs[2].default_value, level.inputs[3].default_value, level.inputs[4].default_value = 0.3, 0.7, 0.55, 1.15
        nt.links.new(stain.outputs[0], level.inputs[0])
        paint = nt.nodes.new("ShaderNodeVectorMath")
        paint.operation = "SCALE"
        nt.links.new(picture("Diffuse", False).outputs[0], paint.inputs[0])
        nt.links.new(level.outputs[0], paint.inputs[3])
        dye = nt.nodes.new("ShaderNodeVectorMath")
        dye.operation = "MULTIPLY"
        dye.inputs[1].default_value = tint
        nt.links.new(paint.outputs[0], dye.inputs[0])
        nt.links.new(dye.outputs[0], b.inputs["Base Color"])
        rough = nt.nodes.new("ShaderNodeMapRange")
        rough.inputs[3].default_value, rough.inputs[4].default_value = gloss
        nt.links.new(picture("Rough", True).outputs[0], rough.inputs[0])
        nt.links.new(rough.outputs[0], b.inputs["Roughness"])
        relief = nt.nodes.new("ShaderNodeNormalMap")
        relief.inputs[0].default_value = bump
        nt.links.new(picture("nor_gl", True).outputs[0], relief.inputs[1])
        nt.links.new(relief.outputs[0], b.inputs["Normal"])
        return m

    def sheet(name, corners, uvs, look):
        me = bpy.data.meshes.new(name)
        me.from_pydata(corners, [], [(0, 1, 2, 3)])
        layer = me.uv_layers.new(name="UVMap")
        for loop, uv in zip(layer.data, uvs):
            loop.uv = uv
        me.materials.append(look)
        o = bpy.data.objects.new(name, me)
        sets["room"].objects.link(o)
        return o

    def box(name, lo, hi, look, soft=0.004, turn=None):
        import bmesh
        me = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        middle, size = [(a + b) / 2 for a, b in zip(lo, hi)], [b - a for a, b in zip(lo, hi)]
        for v in bm.verts:
            v.co = [c * s for c, s in zip(v.co, size)]
        if soft:
            bmesh.ops.bevel(bm, geom=bm.edges[:], offset=soft, segments=2, affect="EDGES", profile=0.7)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(look)
        o = bpy.data.objects.new(name, me)
        o.location = middle
        if turn:
            o.rotation_euler = turn
        sets["room"].objects.link(o)
        return o

    def rod(name, a, b, radius, look, sides=16):
        import bmesh
        a, b = Vector(a), Vector(b)
        me = bpy.data.meshes.new(name)
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=sides, radius1=radius, radius2=radius, depth=(b - a).length)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(look)
        for p in me.polygons:
            p.use_smooth = len(p.vertices) == 4
        o = bpy.data.objects.new(name, me)
        o.matrix_world = Matrix.Translation((a + b) / 2) @ (b - a).to_track_quat("Z", "Y").to_matrix().to_4x4()
        sets["room"].objects.link(o)
        return o

    loaded = {}

    def prop(name, place, yaw=0.0, scale=1.0, only=None, tilt=(0.0, 0.0), where="room"):
        """One of the free models, standing at a place."""
        if name not in loaded:
            before = set(bpy.data.objects)
            bpy.ops.import_scene.gltf(filepath=os.path.join(folder, "models", name, name + ".gltf"))
            made = [o for o in bpy.data.objects if o not in before]
            bpy.context.view_layer.update()
            loaded[name] = [(o.name, o.data, o.matrix_world.copy()) for o in made if o.type == "MESH" and o.name != "Icosphere"]
            for o in made:
                bpy.data.objects.remove(o)
            if name == "wooden_military_crate":
                # (Too red for this company.)
                for m in {m for _, mesh, _ in loaded[name] for m in mesh.materials}:
                    nt = m.node_tree
                    link = nt.nodes["Principled BSDF"].inputs["Base Color"].links[0]
                    less = nt.nodes.new("ShaderNodeHueSaturation")
                    less.inputs["Saturation"].default_value, less.inputs["Value"].default_value = 0.55, 0.62
                    nt.links.new(link.from_socket, less.inputs["Color"])
                    nt.links.new(less.outputs[0], nt.nodes["Principled BSDF"].inputs["Base Color"])
        turn = Matrix.Translation(place) @ Matrix.Rotation(math.radians(yaw), 4, "Z") @ Matrix.Rotation(math.radians(tilt[0]), 4, "X") @ Matrix.Rotation(math.radians(tilt[1]), 4, "Y") @ Matrix.Scale(scale, 4)
        out = []
        for title, mesh, matrix in loaded[name]:
            if only and not any(k in title for k in only):
                continue
            o = bpy.data.objects.new(title, mesh)
            o.matrix_world = turn @ matrix
            sets[where].objects.link(o)
            out.append(o)
        return out

    guns = {}

    def gun(gid, x, z, away=0.075, yaw=-90.0, tilt=0.0, roll=0.0, hooks=True):
        """A gun hung on the wall by its middle, muzzle to the left; or, with hooks=False, put down somewhere."""
        if gid not in guns:
            guns[gid] = {k: v for k, v in squad["read"]("Weapons/" + gid + ".bytes")[1].items() if not k.endswith((".Mount", ".Round"))}
        every = np.concatenate([m["pos"] for m in guns[gid].values()])
        lo, hi = every.min(0), every.max(0)
        middle = Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2))
        turn = (Matrix.Translation((x, -away, z)) @ Matrix.Rotation(math.radians(tilt), 4, "Y") @ Matrix.Rotation(math.radians(roll), 4, "X")
                @ Matrix.Rotation(math.radians(yaw), 4, "Z") @ squad["GAME"] @ Matrix.Translation(-middle))
        finish = squad["gun_material"](gid)
        for part, model in guns[gid].items():
            o = squad["add"](gid + " " + part, model, {zone: finish for zone, _ in model["parts"]}, sets["room"])
            o.matrix_world = turn
        long_, high = hi[2] - lo[2], hi[1] - lo[1]
        if hooks:
            # Two pegs it lies on, under the barrel and under the stock: where its underside is highest there.
            for shares in ((0.12, 0.34), (0.66, 0.88)):
                def underside(z0):
                    near = every[np.abs(every[:, 2] - z0) < 0.010]
                    return near[:, 1].min() if len(near) else lo[1]
                z0 = max((lo[2] + long_ * share for share in np.linspace(*shares, 9)), key=underside)
                under = underside(z0)
                px = x + (z0 - middle.z) * -1
                pz = z + (under - middle.y) - 0.006
                rod("peg", (px, 0.0, pz), (px, -away - 0.035, pz + 0.004), 0.006, steel, 10)
                rod("peg end", (px, -away - 0.035, pz), (px, -away - 0.037, pz + 0.028), 0.006, steel, 10)
        return long_, high

    import numpy as np
    squad["BONES"], squad["SOLDIER"] = squad["read"]("Soldier.bytes")
    squad["ARMOR"], squad["GEAR"] = squad["read"]("Armor.bytes")[1], squad["read"]("Gear.bytes")[1]
    squad["HANDS"] = {side: next(iter(squad["read"]("Hand" + side + ".bytes")[1].values())) for side in "RL"}
    body = squad["SOLDIER"]["Body"]
    p, n, t = body["pos"], body["nrm"], body["parts"][0][1]
    facing = (np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]) * n[t].sum(1)).sum(1)
    squad["WIND"] = bool((facing < 0).sum() > (facing > 0).sum())
    squad["UNIFORM_PRINT"] = squad["texel_scale"](squad["SOLDIER"]["Uniform"]) / 0.62
    squad["KIT_PRINT"] = squad["texel_scale"](squad["SOLDIER"]["Kit"]) / 0.62

    steel = material("steel", (0.16, 0.165, 0.17), 0.42, 0.9)
    dark = material("dark steel", (0.035, 0.037, 0.04), 0.5, 0.6)
    wood = material("bench top", (0.10, 0.062, 0.036), 0.55)

    # ---- the shell: a wall, a floor, and enough of the rest to keep the light in
    wall = concrete("wall", "concrete_wall_008", 4.2, (0.27, 0.29, 0.345), 1.15, (0.40, 0.95))
    floor = concrete("floor", "hangar_concrete_floor", 3.2, (1.5, 1.6, 1.75), 0.8, (0.02, 0.50))
    sheet("Wall", [(-9, 0, 0), (9, 0, 0), (9, 0, 5.2), (-9, 0, 5.2)], [(-9.35, 0.55), (8.65, 0.55), (8.65, 5.75), (-9.35, 5.75)], wall)
    sheet("Floor", [(-9, -9, 0), (9, -9, 0), (9, 0, 0), (-9, 0, 0)], [(-9, -9), (9, -9), (9, 0), (-9, 0)], floor)
    sheet("Ceiling", [(-9, 0, 5.2), (9, 0, 5.2), (9, -9, 5.2), (-9, -9, 5.2)], [(0, 0), (18, 0), (18, 9), (0, 9)], dark)
    sheet("Left", [(-9, -9, 0), (-9, 0, 0), (-9, 0, 5.2), (-9, -9, 5.2)], [(0, 0), (9, 0), (9, 5.2), (0, 5.2)], wall)
    sheet("Right", [(9, 0, 0), (9, -9, 0), (9, -9, 5.2), (9, 0, 5.2)], [(0, 0), (9, 0), (9, 5.2), (0, 5.2)], wall)
    box("skirting", (-9, -0.03, 0), (9, 0, 0.11), dark, 0.006)

    # ---- the film's row over the title, gun for gun (ROWS in art/intro/render_guns.py)
    x0, _, title_z = at(*TITLE)
    row = ("ar_ak47", "smg_mp5", "ar_m4a1", "mr_svd")
    lengths = {}
    for gid in row:
        every = np.concatenate([m["pos"] for k, m in squad["read"]("Weapons/" + gid + ".bytes")[1].items() if not k.endswith((".Mount", ".Round"))])
        lengths[gid] = every[:, 2].max() - every[:, 2].min()
    gap = (4.90 - sum(lengths.values())) / len(row)
    x = x0 - 2.45 + gap / 2
    for gid in row:
        gun(gid, x + lengths[gid] / 2, title_z + 0.706)
        x += lengths[gid] + gap

    # ---- the racks: rails on the wall, right across the right-hand side
    for z in (2.93, 2.42, 1.90, 1.40):
        box("rail", (0.62, -0.022, z - 0.03), (4.55, 0, z + 0.03), dark, 0.003)
    for x in (0.70, 1.95, 3.2, 4.45):
        box("upright", (x - 0.022, -0.030, 1.25), (x + 0.022, 0, 3.55), dark, 0.003)
    for gid, x, z in (("sr_m107", 1.45, 3.02), ("rl_rpg7", 2.95, 3.02), ("ar_ak47", 4.15, 3.02),
                      ("lmg_pkm", 1.33, 2.50), ("sg_aa12", 2.42, 2.50), ("gl_m32", 3.30, 2.50), ("smg_p90", 4.05, 2.50),
                      ("ar_m4a1", 1.15, 1.97), ("sg_m870", 2.12, 1.97), ("smg_mp5", 2.98, 1.97), ("sr_m24", 3.95, 1.97),
                      ("pistol_deagle", 0.92, 1.47), ("pistol_m1911", 1.27, 1.47), ("pistol_357", 1.62, 1.47), ("pistol_m17", 1.97, 1.47), ("pistol_93r", 2.32, 1.47), ("sg_sawed_off", 2.85, 1.47), ("pistol_skorpion", 3.4, 1.47), ("pistol_deagle", 3.85, 1.47), ("pistol_m1911", 4.2, 1.47)):
        gun(gid, x, z, 0.085)

    # ---- the bench under them
    top = 0.94
    box("bench top", (0.45, -0.80, top - 0.055), (4.75, -0.03, top), wood, 0.006)
    box("bench edge", (0.45, -0.815, top - 0.075), (4.75, -0.80, top + 0.004), dark, 0.003)
    for x in (0.55, 1.95, 3.35, 4.65):
        for y in (-0.74, -0.09):
            box("leg", (x - 0.03, y - 0.03, 0), (x + 0.03, y + 0.03, top - 0.055), dark, 0.004)
    box("shelf", (0.5, -0.74, 0.24), (4.7, -0.08, 0.27), dark, 0.004)
    prop("metal_toolbox", (2.55, -0.36, top), 8)
    prop("ammo_box", (1.05, -0.40, top), 74)
    prop("ammo_box", (1.17, -0.24, top), 96)
    prop("ammo_box", (1.09, -0.30, top + 0.182), 86)
    prop("vintage_radio_transceiver", (3.75, -0.34, top), 14)
    prop("small_oil_can_01", (1.52, -0.52, top), 160)
    prop("binoculars", (2.10, -0.58, top), 60)
    gun("pistol_357", 1.82, top + 0.02, 0.50, -60, 0, 90, False)
    for k, x in enumerate((0.95, 2.25, 3.9)):
        prop("old_military_crate", (x + 0.45, -0.42, 0.27), 2 - 3 * k, 1.0, ("_a",))
    # ---- on the floor
    prop("wooden_military_crate", (-0.62, -0.42, 0.0), 3)
    prop("wooden_military_crate", (-0.55, -0.44, 0.465), -5)
    prop("ammo_box", (-0.90, -0.50, 0.93), 60)
    prop("ammo_box", (-0.72, -0.40, 0.93), 100)
    prop("metal_jerrycan_green", (-1.50, -0.32, 0.0), 12)
    prop("metal_jerrycan_green", (-1.88, -0.28, 0.0), -9)
    prop("worn_metal_rack", (-3.95, -0.36, 0.0), 0)
    for k, (x, z) in enumerate(((-4.15, 0.51), (-3.86, 0.51), (-3.70, 0.94), (-4.12, 0.94))):
        prop("ammo_box", (x, -0.36, z), 80 + 9 * k)
    prop("metal_stool_02", (0.18, -1.05, 0.0), 20)
    # Pipes along the wall, over the racks.
    for z, r in ((3.86, 0.045), (3.98, 0.028)):
        rod("pipe", (-9, -0.12, z), (9, -0.12, z), r, steel, 24)
    rod("conduit", (0.36, -0.02, 0.3), (0.36, -0.02, 3.86), 0.013, steel)

    # ---- the lamps
    def lamp(name, group, kind, place, look, power, colour, **more):
        data = bpy.data.lights.new(name, kind)
        data.energy, data.color = power, colour
        for k, v in more.items():
            setattr(data, k, v)
        o = bpy.data.objects.new(name, data)
        o.location = place
        o.rotation_euler = (Vector(look) - Vector(place)).to_track_quat("-Z", "Y").to_euler()
        o.lightgroup = group
        o.visible_camera = False
        sets["stage"].objects.link(o)
        return o

    def bulb(group, place, radius, colour, power):
        import bmesh
        me = bpy.data.meshes.new("bulb")
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=radius)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(material("bulb " + group, (0, 0, 0), 1.0, 0.0, (colour, power)))
        o = bpy.data.objects.new("bulb", me)
        o.location = place
        o.lightgroup = group
        o.visible_shadow = False
        sets["room"].objects.link(o)

    cold, warm = (0.74, 0.86, 1.0), (1.0, 0.70, 0.40)
    lamp("over the title", "title", "SPOT", (x0 - 0.3, -1.55, 4.55), (x0, 0, title_z - 0.35), 640, cold, spot_size=math.radians(84), spot_blend=0.9, shadow_soft_size=0.09)
    for group, (px, off, low) in zip(("bench", "rack"), LAMPS):
        x, y, _ = at(px, 0, off)
        prop("hanging_industrial_lamp", (x, y, low + 1.335), 30 if group == "bench" else 160)
        lamp(group + " lamp", group, "SPOT", (x, y, low + 0.03), (x, y, 0), 760, warm, spot_size=math.radians(122), spot_blend=0.55, shadow_soft_size=0.11)
        bulb(group, (x, y, low + 0.10), 0.085, warm, 60.0)
    # A strip over each half of the racks, washing down the guns.
    for group, x in (("bench", 1.55), ("rack", 3.55)):
        box("strip", (x - 0.85, -0.62, 3.70), (x + 0.85, -0.54, 3.75), dark, 0.003)
        lamp(group + " strip", group, "AREA", (x, -0.58, 3.68), (x, -0.02, 2.2), 46, (1.0, 0.80, 0.56), shape="RECTANGLE", size=1.6, size_y=0.05)
    # From the camera's side: a large soft one high on the left, and a thin cold edge from the right.
    lamp("key", "front", "AREA", (-2.6, -6.6, 3.1), (0.35, -3.7, 1.25), 78, (0.84, 0.92, 1.0), size=1.5)
    lamp("edge", "front", "AREA", (2.9, -2.6, 2.5), (0.3, -3.8, 1.35), 46, (0.62, 0.80, 1.0), size=0.7)
    lamp("fill", "front", "AREA", (3.6, -7.0, 1.2), (0.4, -3.7, 1.1), 9, (0.60, 0.74, 1.0), size=2.4)
    world = bpy.data.worlds.new("night")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.10, 0.14, 0.20, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.05
    world.lightgroup = "front"
    scene.world = world

    # ---- the soldiers
    night = squad["army"]("night", [(0.25, 0.27, 0.30), (0.17, 0.19, 0.22), (0.33, 0.36, 0.39), (0.09, 0.10, 0.12)], (0.17, 0.175, 0.18), (0.72, 0.52, 0.40), 11)
    olive = squad["army"]("olive", [(0.34, 0.35, 0.27), (0.24, 0.26, 0.19), (0.30, 0.26, 0.20), (0.12, 0.13, 0.11)], (0.31, 0.29, 0.22), (0.50, 0.34, 0.25), 3)
    sand = squad["army"]("sand", [(0.50, 0.46, 0.38), (0.40, 0.36, 0.29), (0.60, 0.56, 0.48), (0.28, 0.25, 0.20)], (0.36, 0.32, 0.25), (0.86, 0.68, 0.56), 7)
    def stand(name, pose, looks, worn, px, away, yaw, layer, armor):
        x, y, _ = at(px, 0, away)
        root = squad["soldier"](name, pose, looks, worn, (x, y, 0), yaw, sets[layer], armor)
        return root
    stand("Leader", "leader", night, [("Helmet", "Head"), ("AssaultPack", "Torso")], 1150, FAR - LEADER, -10, "leader", 3)
    stand("Second", "second", olive, [("Helmet", "Head"), ("HelmetHeadset", "Head")], 815, FAR - 4.35, 12, "pair", 1)
    stand("Third", "third", sand, [("Cap", "Head"), ("Headset", "Head")], 1500, FAR - 4.05, -24, "pair", 2)

    # ---- the camera
    eye = bpy.data.cameras.new("camera")
    eye.sensor_width = 36.0
    eye.lens = 36.0 * FAR / (1920 / PER_METRE * MARGIN)
    camera = bpy.data.objects.new("camera", eye)
    camera.location = (0, -FAR, EYE)
    camera.rotation_euler = (math.radians(90), 0, 0)
    sets["stage"].objects.link(camera)
    scene.camera = camera
    return scene, sets


def render(folder, out, percent=100, samples=160, layers=LAYERS):
    import bpy
    os.makedirs(out, exist_ok=True)
    scene, sets = build(folder)
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.015
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 6
    scene.cycles.sample_clamp_indirect = 4.0
    scene.cycles.caustics_reflective = scene.cycles.caustics_refractive = False
    scene.render.film_transparent = True
    scene.render.use_persistent_data = True
    scene.render.resolution_x, scene.render.resolution_y = SIZE
    scene.render.resolution_percentage = percent
    view = scene.view_layers[0]
    for group in LIGHTS:
        view.lightgroups.add(name=group)
    view.cycles.denoising_store_passes = True
    scene.use_nodes = True
    tree = scene.node_tree
    tree.nodes.clear()
    made = tree.nodes.new("CompositorNodeRLayers")
    save = tree.nodes.new("CompositorNodeOutputFile")
    save.base_path = out
    save.format.file_format = "OPEN_EXR"
    save.format.color_depth = "16"
    save.file_slots.clear()
    tree.links.new(made.outputs["Image"], tree.nodes.new("CompositorNodeComposite").inputs[0])
    outputs = [(g, "Combined_" + g) for g in LIGHTS] + [("albedo", "Denoising Albedo"), ("normal", "Denoising Normal"), ("alpha", "Alpha")]
    for name, socket in outputs:
        save.file_slots.new(name)
    for layer in layers:
        for name in LAYERS:
            for o in sets[name].all_objects:
                o.visible_camera = name == layer
        for slot, (name, socket) in zip(save.file_slots, outputs):
            slot.path = layer + "_" + name + "_"
        for link in list(tree.links):
            if link.to_node == save:
                tree.links.remove(link)
        for k, (name, socket) in enumerate(outputs):
            tree.links.new(made.outputs[socket], save.inputs[k])
        bpy.ops.render.render()
        print("LAYER", layer, flush=True)


# ---------------------------------------------------------------------------- the game's pictures

SHADERS = os.path.join(UI, "..", "Shaders")


def read_exr(path):
    """An EXR's red, green and blue, as numbers."""
    import numpy as np
    size = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-of", "csv=p=0", path], check=True, capture_output=True, text=True).stdout
    wide, high = (int(v) for v in size.strip().split(","))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "rawvideo", "-pix_fmt", "gbrpf32le", "-"], check=True, capture_output=True).stdout
    g, b, r = np.frombuffer(raw, "<f4").reshape(3, high, wide)
    return np.stack([r, g, b], -1)


def pack(out, cleaner=None):
    """The renders, cleaned (by Intel's Open Image Denoise, if its program is given), as Room*.jpg and MenuRoomParts.hlsl."""
    import glob
    from concurrent.futures import ThreadPoolExecutor
    import numpy as np
    from PIL import Image

    def load(layer, name):
        return read_exr(glob.glob(os.path.join(out, "%s_%s_[0-9]*.exr" % (layer, name)))[0])

    def pfm(path, a):
        with open(path, "wb") as f:
            f.write(b"PF\n%d %d\n-1.0\n" % (a.shape[1], a.shape[0]) + a[::-1].astype("<f4").tobytes())

    def clean(layer, group):
        a = load(layer, group)
        if not cleaner:
            return a
        base = os.path.join(out, layer + "_" + group)
        pfm(base + ".pfm", a)
        subprocess.run([cleaner, "--hdr", base + ".pfm", "--alb", os.path.join(out, layer + "_a.pfm"), "--nrm", os.path.join(out, layer + "_n.pfm"), "-o", base + "_clean.pfm", "--threads", "2"], check=True, stdout=subprocess.DEVNULL)
        with open(base + "_clean.pfm", "rb") as f:
            made = np.frombuffer(f.read()[-a.size * 4:], "<f4").reshape(a.shape)[::-1].copy()
        for end in (".pfm", "_clean.pfm"):
            os.remove(base + end)
        return made

    def encode(a, rng=np.random.default_rng(5)):
        a = np.maximum(a, 0)
        a = a / (1 + a)
        a = np.where(a <= 0.0031308, a * 12.92, 1.055 * np.maximum(a, 1e-9) ** (1 / 2.4) - 0.055) * 255
        # (A little noise, so that smooth dark walls do not band.)
        return np.clip(np.where(a > 0.5, a + rng.random(a.shape[:2])[..., None] - 0.5, a) + 0.5, 0, 255).astype(np.uint8)

    masks, places, total = {}, {}, None
    for layer in LAYERS:
        if cleaner:
            pfm(os.path.join(out, layer + "_a.pfm"), np.clip(load(layer, "albedo"), 0, 1))
            pfm(os.path.join(out, layer + "_n.pfm"), load(layer, "normal"))
        with ThreadPoolExecutor(2) as pool:
            lights = list(pool.map(lambda g: clean(layer, g), LIGHTS))
        high, wide = lights[0].shape[:2]
        alpha = np.clip(load(layer, "alpha")[..., 0], 0, 1)
        whole = sum(k * a for k, a in zip(GAINS, lights))
        total = whole if layer == "room" else total * (1 - alpha[..., None]) + whole
        if layer == "room":
            for k, a in enumerate(lights):
                Image.fromarray(encode(a)).save(os.path.join(UI, "Room%d.jpg" % k), quality=91, subsampling=0, optimize=True)
            continue
        # Only the part with somebody in it, with room to spare, in sizes a texture can be packed in.
        rows, columns = np.where(alpha.max(1) > 0.01)[0], np.where(alpha.max(0) > 0.01)[0]
        x0, x1 = max(columns[0] - 24, 0) // 4 * 4, min(-(-(columns[-1] + 24) // 4) * 4, wide)
        y0, y1 = max(rows[0] - 24, 0) // 4 * 4, min(-(-(rows[-1] + 24) // 4) * 4, high)
        places[layer] = (x0 / wide, 1 - y1 / high, x1 / wide, 1 - y0 / high)
        cut = [encode(a[y0:y1, x0:x1]) for a in lights]
        sheet = np.vstack([np.hstack(cut[:2]), np.hstack(cut[2:])])
        Image.fromarray(sheet).save(os.path.join(UI, "Room%s.jpg" % layer.capitalize()), quality=91, subsampling=0, optimize=True)
        masks[layer] = Image.fromarray((alpha[y0:y1, x0:x1] * 255 + 0.5).astype(np.uint8))
    size = tuple(max(masks[layer].size[k] for layer in masks) for k in (0, 1))
    joined = [masks[layer].resize(size, Image.LANCZOS) for layer in ("leader", "pair")]
    Image.merge("RGB", (*joined, Image.new("L", size))).save(os.path.join(UI, "RoomMask.png"), optimize=True)
    # All of it at once, for a computer that cannot draw the shader.
    x = total * (1 + total * 0.12) / (1 + total * 0.62 + total * total * 0.12) * 1.22
    x = np.clip(x, 0, 1)
    x = np.where(x <= 0.0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - 0.055)
    Image.fromarray((x * 255 + 0.5).astype(np.uint8)).resize((1920, 1080), Image.LANCZOS).save(os.path.join(UI, "MenuBackdrop.jpg"), quality=88, optimize=True)

    def r(px, py):
        """A point of the 1920 x 1080 screen in half-heights from its middle."""
        return ((px - 960) / 540, (540 - py) / 540)
    lamp = lambda px, high, away: r(px, 540 - (high - EYE) * PER_METRE * FAR / (FAR - away))
    pair = lambda v: "float2(%.5f, %.5f)" % tuple(v)
    lines = ["// Made by art/menu/build_room.py: change it there. Where things are in the menu's room.", "#ifndef RECOIL_MENU_ROOM_PARTS", "#define RECOIL_MENU_ROOM_PARTS", "",
             "// Metres from the camera: the wall, the two further back, the one in front.",
             "#define FAR %.2f" % FAR, "#define PAIR %.2f" % PAIR, "#define LEADER %.2f" % LEADER,
             "// How much larger the pictures are than a 16:9 screen.", "#define MARGIN %.3f" % MARGIN,
             "// How bright each group of lamps is.", "#define GAINS float4(%.2f, %.2f, %.2f, %.2f)" % GAINS,
             "// In half-heights of the screen from its middle: the place for the title, the lamps, and each layer of people.",
             "#define TITLE_AT " + pair(r(*TITLE)),
             "#define LAMP_TITLE " + pair(r(TITLE[0], -150)),
             "#define LAMP_BENCH " + pair(lamp(LAMPS[0][0], LAMPS[0][2] + 0.10, LAMPS[0][1])), "#define LAMP_RACK " + pair(lamp(LAMPS[1][0], LAMPS[1][2] + 0.10, LAMPS[1][1]))]
    for layer in ("pair", "leader"):
        x0, y0, x1, y1 = places[layer]
        lines.append("#define %s_FROM %s" % (layer.upper(), pair(((x0 * 2 - 1) * MARGIN * 16 / 9, (y0 * 2 - 1) * MARGIN))))
        lines.append("#define %s_SIZE %s" % (layer.upper(), pair(((x1 - x0) * 2 * MARGIN * 16 / 9, (y1 - y0) * 2 * MARGIN))))
    with open(os.path.join(SHADERS, "MenuRoomParts.hlsl"), "w", newline="\n") as f:
        f.write("\n".join(lines + ["", "#endif", ""]))
    print("packed:", ", ".join("%s %.0f KB" % (f, os.path.getsize(os.path.join(UI, f)) / 1000) for f in sorted(os.listdir(UI)) if f.startswith(("Room", "MenuB")) and not f.endswith(".meta")))


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    if args[0] == "props":
        fetch(args[1])
    elif args[0] == "render":
        render(args[1], args[2], *[int(v) for v in args[3:5]], *([args[5:]] if len(args) > 5 else []))
    elif args[0] == "pack":
        pack(*args[1:3])
