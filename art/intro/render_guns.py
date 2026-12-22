"""
Pictures of the game's own guns for the start-up film, rendered in Blender (Cycles).

  blender -b --python render_guns.py -- OUT_FOLDER [SCALE [SAMPLES [NAME ...]]]

One picture for each gun that fires at the camera's side or into it, or is being loaded (HEROES), and
two rows of guns as they hang on the wall behind RECOIL (ROWS). No colour is kept: the film has its own lights, so
a picture holds how bright the gun is under each of two of them, and where it is.

  red    a hero: lit by its own muzzle, or, being loaded, by a wide lamp beside the camera. A row: lit by the lamp over the wall.
  green  a hero: a thin light along its top edge. A row: soft light from in front.
  blue   1 where there is gun, 0 where there is none

guns() in build_intro.py packs them into Resources/UI/IntroGuns.jpg and IntroGuns2.jpg.
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "blender"))

import bpy
from mathutils import Matrix, Vector

import firearms
import gun_finish

# Which gun, from where (metres, in the gun's own frame: +z out of the muzzle, +y up, +x its right),
# towards what, through how long a lens, and how far the camera is tipped.
HEROES = {
    "pistol": dict(gun="pistol_m1911", eye=(-0.235, 0.035, 0.300), look=(0.0, -0.034, 0.050), lens=46, roll=-4, flash=16.0),
    "shotgun": dict(gun="sg_m870", eye=(0.36, 0.09, 0.93), look=(0.0, -0.030, 0.330), lens=40, roll=5, flash=36.0),
    "carbine": dict(gun="ar_m4a1", eye=(-0.44, -0.09, 0.66), look=(0.0, -0.010, 0.200), lens=36, roll=-7, flash=42.0),
    "rifle": dict(gun="ar_ak47", eye=(0.46, 0.05, 0.74), look=(0.0, -0.035, 0.225), lens=35, roll=6, flash=38.0),
    "sniper": dict(gun="sr_m107", eye=(-0.50, 0.15, 1.36), look=(0.0, 0.005, 0.600), lens=36, roll=-5, flash=80.0),
    "revolver": dict(gun="pistol_357", eye=(0.032, 0.016, 0.345), look=(0.0, -0.010, 0.000), lens=50, roll=3, flash=2.6),
    "lmg": dict(gun="lmg_pkm", eye=(0.52, 0.13, 1.06), look=(0.0, -0.020, 0.530), lens=32, roll=-6, flash=52.0),
    "smg": dict(gun="smg_mp5", eye=(-0.36, 0.03, 0.56), look=(0.0, -0.045, 0.130), lens=38, roll=6, flash=26.0),
    # Hands-on, close: one part of the gun moved from where it sits (metres), and its picture once it is home.
    "mag_out": dict(gun="ar_m4a1", eye=(-0.33, -0.150, 0.235), look=(0.0, -0.075, 0.070), lens=52, roll=5, moved=("Mag", (0, -0.069, 0.0085))),
    "mag_in": dict(gun="ar_m4a1", eye=(-0.33, -0.150, 0.235), look=(0.0, -0.075, 0.070), lens=52, roll=5, moved=("Mag", (0, 0, 0))),
    "bolt_back": dict(gun="ar_ak47", eye=(0.225, 0.085, 0.175), look=(0.010, 0.000, 0.010), lens=50, roll=-6, moved=("Bolt", (0, 0, -0.078))),
    "bolt_home": dict(gun="ar_ak47", eye=(0.225, 0.085, 0.175), look=(0.010, 0.000, 0.010), lens=50, roll=-6, moved=("Bolt", (0, 0, 0))),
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
    if any(obj.name.endswith((".Mount", ".Round")) for obj in gun.objects()):
        kept = [obj for obj in gun.objects() if not obj.name.endswith((".Mount", ".Round"))]
        for obj in gun.objects():
            if obj not in kept:
                bpy.data.objects.remove(obj)
        gun.made = kept
    return gun.made


def place(gun, matrix=Matrix.Identity(4)):
    """Paints a gun with its own finishes (gun_finish.py) and puts it where it goes. Returns its meshes."""
    objects = parts(gun)
    for obj in objects:
        obj.matrix_world = TO_BLENDER @ matrix
    gun_finish.dress(objects, gun.marks)
    return objects


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    out, scale, samples = args[0], float(args[1]) if len(args) > 1 else 1.0, int(args[2]) if len(args) > 2 else 96
    only = args[3:]
    os.makedirs(out, exist_ok=True)
    for name in list(HEROES) + list(ROWS):
        if only and name not in only:
            continue
        bpy.ops.wm.read_factory_settings(use_empty=True)
        if name in HEROES:
            h = HEROES[name]
            gun = firearms.make(h["gun"])
            if "moved" in h:
                for obj in gun.objects():
                    if obj.name.endswith("." + h["moved"][0]):
                        for v in obj.data.vertices:
                            v.co += Vector(h["moved"][1])
            place(gun)
            scene = scene_for(HERO_SIZE, scale, samples)
            eye, look = Vector(h["eye"]), Vector(h["look"])
            cam = camera(scene, eye, look, h["lens"], h["roll"])
            muzzle = Vector(gun.points["Muzzle"][0])
            side = 1.0 if eye.x > 0 else -1.0
            middle = Vector((0, 0.0, look.z))

            def seen(p):
                """Where a point of the gun is in the picture: across and up, 0 to 1."""
                from bpy_extras.object_utils import world_to_camera_view
                bpy.context.view_layer.update()
                at = world_to_camera_view(scene, cam, put(p))
                return Vector((at.x, at.y))
            if "moved" in h:
                here = Vector(gun.points["Mag"][0])
                print("MOVED %s %.4f %.4f" % ((name,) + tuple(seen(here + Vector(h["moved"][1])) - seen(here))), flush=True)
                lamp("beside", "one", eye + Vector((side * 0.02, 0.24, 0.16)), look, 3.4, 0.16)
                lamp("edge", "two", look + Vector((-side * 0.16, 0.34, -0.10)), look, 5.5, 0.04, 0.7)
                lamp("under", "two", look + Vector((side * 0.10, -0.32, 0.22)), look, 1.0, 0.04, 0.6)
                scene.render.filepath = os.path.join(out, name + ".png")
                bpy.ops.render.render(write_still=True)
                print("DONE", name, flush=True)
                continue
            # The flash: a ball of light just ahead of the muzzle, on the camera's side.
            ball = bpy.data.lights.new("flash", "POINT")
            ball.energy, ball.shadow_soft_size = h["flash"], 0.045
            flash = bpy.data.objects.new("flash", ball)
            scene.collection.objects.link(flash)
            flash.location = put(muzzle + Vector((side * h.get("aside", 0.13), 0.06, 0.09)))
            flash.lightgroup = "one"
            # The thin light: long, narrow, above and behind, so that only edges answer.
            lamp("edge", "two", middle + Vector((-side * 0.35, 0.55, 0.0)), middle, 32.0, 0.05, 1.8)
            lamp("under", "two", middle + Vector((side * 0.30, -0.50, 0.30)), middle, 2.6, 0.05, 1.2)
            along = seen(muzzle + Vector((0, 0, 0.05))) - seen(muzzle)
            along.x *= HERO_SIZE[0] / HERO_SIZE[1]
            print("MUZZLE %s %.4f %.4f %.3f %.3f" % ((name,) + tuple(seen(muzzle)) + tuple(along.normalized())), flush=True)
        else:
            row = [firearms.make(i) for i in ROWS[name]]
            sizes = []
            for gun in row:
                corners = [v.co for o in parts(gun) for v in o.data.vertices]
                sizes.append((gun, min(c.z for c in corners), max(c.z for c in corners), min(c.y for c in corners), max(c.y for c in corners)))
            gap = (ROW_WIDE - sum(s[2] - s[1] for s in sizes)) / len(row)
            at = -ROW_WIDE / 2 + gap / 2
            for gun, z0, z1, y0, y1 in sizes:
                # Along x with the muzzle to the left, facing the camera.
                place(gun, Matrix.Translation((at, -(y0 + y1) / 2, 0)) @ Matrix.Translation((z1, 0, 0)) @ Matrix(((0, 0, -1, 0), (0, 1, 0, 0), (1, 0, 0, 0), (0, 0, 0, 1))))
                at += z1 - z0 + gap
                print("ROW", name, "%.3f high" % (y1 - y0), flush=True)
            scene = scene_for(ROW_SIZE, scale, samples)
            camera(scene, (0, 0, 3), (0, 0, 0), 50, 0, ROW_WIDE)
            lamp("lamp", "one", (-0.3, 2.2, 1.3), (0, 0, 0), 570.0, 0.5)
            lamp("front", "two", (0.4, 0.2, 3.5), (0, 0, 0), 290.0, 2.5)
        scene.render.filepath = os.path.join(out, name + ".png")
        bpy.ops.render.render(write_still=True)
        print("DONE", name, flush=True)


main()
