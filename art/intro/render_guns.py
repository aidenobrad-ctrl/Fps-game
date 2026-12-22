"""
Pictures of the game's own guns for the start-up film, rendered in Blender (Cycles).

  blender -b --python render_guns.py -- OUT_FOLDER [SCALE [SAMPLES [NAME ...]]]

One picture for each gun that fires at the camera's side or into it (HEROES), and two rows of guns
as they hang on the wall behind RECOIL (ROWS). No colour is kept: the film has its own lights, so
a picture holds how bright the gun is under each of two of them, and where it is.

  red    a hero: lit by its own muzzle. A row: lit by the lamp over the wall.
  green  a hero: a thin light along its top edge. A row: soft light from in front.
  blue   1 where there is gun, 0 where there is none

atlas() in build_intro.py packs them into Resources/Surfaces/IntroGuns.jpg.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "blender"))

import bpy
from mathutils import Matrix, Vector

# Which gun, from where (metres, in the gun's own frame: +z out of the muzzle, +y up, +x its right),
# towards what, through how long a lens, and how far the camera is tipped.
HEROES = {
    "pistol": dict(gun="pistol_m1911", eye=(-0.235, 0.035, 0.300), look=(0.0, -0.034, 0.050), lens=46, roll=-4, bore=0.0058, flash=5.0),
    "shotgun": dict(gun="sg_m870", eye=(0.36, 0.09, 0.93), look=(0.0, -0.030, 0.330), lens=40, roll=5, bore=0.0092, flash=15.0),
    "carbine": dict(gun="ar_m4a1", eye=(-0.44, -0.09, 0.66), look=(0.0, -0.010, 0.200), lens=36, roll=-7, bore=0.0040, flash=16.0),
    "rifle": dict(gun="ar_ak47", eye=(0.46, 0.05, 0.74), look=(0.0, -0.035, 0.225), lens=35, roll=6, bore=0.0042, flash=16.0),
    "sniper": dict(gun="sr_m107", eye=(-0.50, 0.15, 1.36), look=(0.0, 0.005, 0.600), lens=36, roll=-5, bore=0.0066, flash=34.0),
    "revolver": dict(gun="pistol_357", eye=(0.032, 0.016, 0.345), look=(0.0, -0.010, 0.000), lens=50, roll=3, bore=0.0047, flash=1.6),
}
# The wall: two rows, left to right, muzzles to the left; how many metres of wall a picture covers.
ROWS = {
    "row_top": ("ar_ak47", "smg_mp5", "ar_m4a1", "mr_svd"),
    "row_low": ("sg_m870", "smg_p90", "lmg_pkm", "sr_m24"),
}
ROW_WIDE, ROW_HIGH = 4.90, 0.3828
HERO_SIZE, ROW_SIZE = (2048, 1152), (4096, 320)

# What the game shows: Unity's hand, not Blender's, so everything is mirrored on the way in.
TO_BLENDER = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))


def put(p):
    return (TO_BLENDER @ Vector(p).to_4d()).to_3d()


def steel(name, base, metallic, rough, worn, bright):
    """A finish with the wear a used gun has: rubbed edges, fine scratches, smudges."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    n, link = mat.node_tree.nodes, mat.node_tree.links.new
    bsdf = n["Principled BSDF"]
    where = n.new("ShaderNodeTexCoord")

    def noise(scale, detail=4.0, stretch=(1, 1, 1)):
        spread = n.new("ShaderNodeMapping")
        spread.inputs["Scale"].default_value = stretch
        link(where.outputs["Object"], spread.inputs["Vector"])
        tex = n.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = scale
        tex.inputs["Detail"].default_value = detail
        link(spread.outputs["Vector"], tex.inputs["Vector"])
        return tex.outputs["Fac"]

    def sums(kind, a, b, clamp=False):
        node = n.new("ShaderNodeMath")
        node.operation, node.use_clamp = kind, clamp
        for socket, value in zip(node.inputs, (a, b)):
            if isinstance(value, (int, float)):
                socket.default_value = value
            else:
                link(value, socket)
        return node.outputs[0]

    # An edge is where the rounded-off surface and the real one disagree.
    round_ = n.new("ShaderNodeBevel")
    round_.samples = 6
    round_.inputs["Radius"].default_value = 0.0014
    real = n.new("ShaderNodeNewGeometry")
    agree = n.new("ShaderNodeVectorMath")
    agree.operation = "DOT_PRODUCT"
    link(round_.outputs["Normal"], agree.inputs[0])
    link(real.outputs["Normal"], agree.inputs[1])
    edge = sums("MULTIPLY", sums("SUBTRACT", 1.0, agree.outputs["Value"]), 9.0, True)
    wear = sums("MULTIPLY", sums("MULTIPLY", edge, worn), sums("MULTIPLY", noise(60.0), 1.7), True)
    link(round_.outputs["Normal"], bsdf.inputs["Normal"])

    mix = n.new("ShaderNodeMixRGB")
    mix.inputs["Color1"].default_value = (base, base, base, 1)
    mix.inputs["Color2"].default_value = (bright, bright, bright, 1)
    link(wear, mix.inputs["Fac"])
    link(mix.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Metallic"].default_value = metallic
    smudge = sums("ADD", rough - 0.13, sums("MULTIPLY", noise(26.0, 6.0), 0.26))
    link(sums("ADD", smudge, sums("MULTIPLY", noise(300.0, 2.0, (1, 0.06, 1)), 0.05), True), bsdf.inputs["Roughness"])
    return mat


def finishes(R):
    made = {
        "primary": steel("primary", 0.115, 0.85, 0.36, 0.9, 0.62),
        "dark": steel("dark", 0.050, 0.25, 0.44, 0.35, 0.22),
        "metal": steel("metal", 0.46, 1.0, 0.27, 0.8, 0.80),
        "glow": steel("glow", 0.060, 0.0, 0.18, 0.0, 0.10),
        "trim": steel("trim", 0.200, 0.0, 0.40, 0.3, 0.32),
        "brass": steel("brass", 0.62, 1.0, 0.24, 0.5, 0.85),
        "hull": steel("hull", 0.22, 0.0, 0.42, 0.2, 0.34),
    }
    order = sorted(R.ZONES, key=R.ZONES.get)
    return [made.get(zone, made["dark"]) for zone in order]


def lamp(name, group, at, look, power, size, long_=None):
    light = bpy.data.lights.new(name, "AREA")
    light.energy, light.size = power, size
    if long_:
        light.shape, light.size_y = "RECTANGLE", long_
    obj = bpy.data.objects.new(name, light)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = put(at)
    obj.rotation_euler = (put(look) - obj.location).to_track_quat("-Z", "Y").to_euler()
    obj.lightgroup = group
    obj.visible_camera = False
    return obj


def scene_for(size, scale, samples):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 4
    scene.render.film_transparent = True
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.resolution_percentage = int(scale * 100)
    scene.render.use_persistent_data = True
    scene.view_settings.view_transform = "Raw"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "16"
    world = bpy.data.worlds.new("none")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0, 0, 0, 1)
    scene.world = world
    layer = scene.view_layers[0]
    for group in ("one", "two"):
        if group not in layer.lightgroups:
            layer.lightgroups.add(name=group)
    layer.cycles.denoising_store_passes = True

    # Each light's picture cleaned of noise, then red, green and blue made of the two and the outline.
    scene.use_nodes = True
    tree = scene.node_tree
    tree.nodes.clear()
    made = tree.nodes.new("CompositorNodeRLayers")
    join = tree.nodes.new("CompositorNodeCombineColor")
    for group, channel in (("one", "Red"), ("two", "Green")):
        clean = tree.nodes.new("CompositorNodeDenoise")
        tree.links.new(made.outputs["Combined_" + group], clean.inputs["Image"])
        tree.links.new(made.outputs["Denoising Normal"], clean.inputs["Normal"])
        tree.links.new(made.outputs["Denoising Albedo"], clean.inputs["Albedo"])
        grey = tree.nodes.new("CompositorNodeRGBToBW")
        tree.links.new(clean.outputs["Image"], grey.inputs["Image"])
        # Bright parts bent over rather than cut off: x / (1 + x) keeps every highlight.
        one = tree.nodes.new("CompositorNodeMath")
        one.operation = "ADD"
        one.inputs[1].default_value = 1.0
        tree.links.new(grey.outputs[0], one.inputs[0])
        bent = tree.nodes.new("CompositorNodeMath")
        bent.operation = "DIVIDE"
        tree.links.new(grey.outputs[0], bent.inputs[0])
        tree.links.new(one.outputs[0], bent.inputs[1])
        tree.links.new(bent.outputs[0], join.inputs[channel])
    tree.links.new(made.outputs["Alpha"], join.inputs["Blue"])
    tree.links.new(join.outputs[0], tree.nodes.new("CompositorNodeComposite").inputs[0])
    return scene


def camera(scene, eye, look, lens, roll=0.0, wide=None):
    data = bpy.data.cameras.new("camera")
    data.lens, data.clip_start = lens, 0.005
    if wide:
        data.type, data.ortho_scale = "ORTHO", wide
    obj = bpy.data.objects.new("camera", data)
    scene.collection.objects.link(obj)
    obj.location = put(eye)
    aim = (put(look) - obj.location).to_track_quat("-Z", "Y").to_matrix().to_4x4()
    obj.matrix_world = Matrix.Translation(obj.location) @ aim @ Matrix.Rotation(math.radians(roll), 4, "Z")
    scene.camera = obj
    return obj


def parts(gun):
    """Its meshes, without the ones the game keeps out of sight until they are wanted."""
    kept = []
    for obj in gun.objects():
        if obj.name.endswith((".Mount", ".Round")):
            bpy.data.objects.remove(obj)
        else:
            kept.append(obj)
    return kept


def bore(at, radius):
    """The black of an open barrel: the game's barrels are closed just inside the mouth."""
    bpy.ops.mesh.primitive_circle_add(vertices=40, radius=radius, fill_type="NGON")
    disc = bpy.context.object
    mat = bpy.data.materials.new("bore")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0, 0, 0, 1)
    bsdf.inputs["Specular IOR Level"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 1.0
    disc.data.materials.append(mat)
    disc.matrix_world = TO_BLENDER @ Matrix.Translation(at)


def place(R, objects, zones, matrix=Matrix.Identity(4)):
    for obj in objects:
        slots = [p.material_index for p in obj.data.polygons]
        obj.data.materials.clear()
        for mat in zones:
            obj.data.materials.append(mat)
        obj.data.polygons.foreach_set("material_index", slots)
        obj.matrix_world = TO_BLENDER @ matrix


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    out, scale, samples = args[0], float(args[1]) if len(args) > 1 else 1.0, int(args[2]) if len(args) > 2 else 96
    only = args[3:]
    import recoil_models as R
    import guns
    os.makedirs(out, exist_ok=True)
    for name in list(HEROES) + list(ROWS):
        if only and name not in only:
            continue
        bpy.ops.wm.read_factory_settings(use_empty=True)
        made = {g.id: g for g in guns.all_weapons(R.Part)}
        zones = finishes(R)
        if name in HEROES:
            h = HEROES[name]
            gun = made[h["gun"]]
            place(R, parts(gun), zones)
            scene = scene_for(HERO_SIZE, scale, samples)
            eye, look = Vector(h["eye"]), Vector(h["look"])
            cam = camera(scene, eye, look, h["lens"], h["roll"])
            muzzle = Vector(gun.points["Muzzle"][0])
            side = 1.0 if eye.x > 0 else -1.0
            bore(muzzle + Vector((0, 0, 0.0004)), h["bore"])
            # The flash: a ball of light just ahead of the muzzle, on the camera's side.
            ball = bpy.data.lights.new("flash", "POINT")
            ball.energy, ball.shadow_soft_size = h["flash"], 0.045
            flash = bpy.data.objects.new("flash", ball)
            scene.collection.objects.link(flash)
            flash.location = put(muzzle + Vector((side * h.get("aside", 0.13), 0.06, 0.09)))
            flash.lightgroup = "one"
            # The thin light: long, narrow, above and behind, so that only edges answer.
            middle = Vector((0, 0.0, look.z))
            lamp("edge", "two", middle + Vector((-side * 0.35, 0.55, 0.0)), middle, 14.0, 0.05, 1.8)
            lamp("under", "two", middle + Vector((side * 0.30, -0.50, 0.30)), middle, 1.2, 0.05, 1.2)
            bpy.context.view_layer.update()
            from bpy_extras.object_utils import world_to_camera_view
            at = world_to_camera_view(scene, cam, put(muzzle))
            print("MUZZLE %s %.4f %.4f %.4f" % (name, at.x, at.y, at.z), flush=True)
        else:
            row = [made[i] for i in ROWS[name]]
            sizes = []
            for gun in row:
                objects = parts(gun)
                corners = [v.co for o in objects for v in o.data.vertices]
                sizes.append((objects, min(c.z for c in corners), max(c.z for c in corners), min(c.y for c in corners), max(c.y for c in corners)))
            gap = (ROW_WIDE - sum(s[2] - s[1] for s in sizes)) / len(row)
            at = -ROW_WIDE / 2 + gap / 2
            for objects, z0, z1, y0, y1 in sizes:
                # Along x with the muzzle to the left, facing the camera.
                place(R, objects, zones, Matrix.Translation((at, -(y0 + y1) / 2, 0)) @ Matrix.Translation((z1, 0, 0)) @ Matrix(((0, 0, -1, 0), (0, 1, 0, 0), (1, 0, 0, 0), (0, 0, 0, 1))))
                at += z1 - z0 + gap
                print("ROW", name, "%.3f high" % (y1 - y0), flush=True)
            scene = scene_for(ROW_SIZE, scale, samples)
            camera(scene, (0, 0, 3), (0, 0, 0), 50, 0, ROW_WIDE)
            lamp("lamp", "one", (-0.3, 2.2, 1.3), (0, 0, 0), 260.0, 0.5)
            lamp("front", "two", (0.4, 0.2, 3.5), (0, 0, 0), 130.0, 2.5)
        scene.render.filepath = os.path.join(out, name + ".png")
        bpy.ops.render.render(write_still=True)
        print("DONE", name, flush=True)


main()
