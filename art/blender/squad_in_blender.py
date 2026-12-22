"""
Shows a squad of Recoil's soldiers, whole and armed, in the Blender that is open on this
computer, ray traced on its graphics card. They come in a scene of their own ("Recoil army"):
nothing in the scene that was open is changed, and Ctrl+Z takes them out again. With --armor
it is four soldiers side by side instead ("Recoil armor"), wearing no armor, then one, two and
three layers of it.

    python squad_in_blender.py MODELS_FOLDER [--armor] [--picture OUT.png]

MODELS_FOLDER is game/Assets/_Project/Resources/Models, or anywhere with a copy of its files.
Needs Blender's MCP add-on running (it listens on this computer only, port 9876). The poses
are in squad_poses.json beside this file, worked out by recoil_models.py -- --squad-poses
(to be run again when a gun or the way it is held changes).

IN_BLENDER is sent to Blender as it stands and run there.
"""
import json, os, socket, sys


def send(code, wait=300):
    """Runs a script in the open Blender and returns what it leaves in `result`."""
    link = socket.create_connection(("127.0.0.1", 9876), timeout=wait)
    link.sendall(json.dumps({"type": "execute", "code": code, "strict_json": True}).encode("utf-8") + b"\0")
    answer = b""
    while not answer.endswith(b"\0"):
        part = link.recv(65536)
        if not part:
            break
        answer += part
    return answer.rstrip(b"\0").decode("utf-8", "replace")


PICTURE = """
import bpy
scene = bpy.data.scenes[NAME]
kept = scene.render.filepath, scene.cycles.samples
scene.render.filepath, scene.cycles.samples = OUT, 128
bpy.ops.render.render(write_still=True, scene=scene.name)
scene.render.filepath, scene.cycles.samples = kept
result = {"written": OUT, "device": scene.cycles.device}
"""


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    inside = IN_BLENDER
    name = "Recoil armor" if "--armor" in sys.argv else "Recoil army"
    folder = os.path.abspath(sys.argv[1]).replace(os.sep, "/") + "/"
    with open(os.path.join(here, "squad_poses.json"), encoding="utf-8") as f:
        poses = f.read()
    if "--picture" in sys.argv:
        out = os.path.abspath(sys.argv[sys.argv.index("--picture") + 1]).replace(os.sep, "/")
        print(send("NAME, OUT = %r, %r\n" % (name, out) + PICTURE)[:4000])
    else:
        print(send("NAME, FOLDER = %r, %r\nPOSES = %s\n" % (name, folder, poses) + inside)[:4000])


IN_BLENDER = r'''
import bpy, math, struct
import numpy as np
from mathutils import Matrix, Vector

GAME = Matrix(((-1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))   # the game's y is up and z forward, and it is left-handed


def read(file):
    """Every mesh of a Recoil model file (Client/Visuals/ModelFile.cs says how they are laid out)."""
    with open(FOLDER + file, "rb") as f:
        data = f.read()
    kind = data[:4]
    bones, at = [], 4
    text = lambda a: data[a + 1:a + 1 + data[a]].decode("utf-8")
    if kind != b"RCM1":                 # (the guns' files, RCM4, have none)
        many = data[at]
        at += 1
        for _ in range(many):
            name = text(at)
            at += 1 + data[at]
            bones.append((name, struct.unpack_from("<b", data, at)[0]))
            at += 13
    count = struct.unpack_from("<H", data, at)[0]
    at += 2
    models = {}
    for _ in range(count):
        name = text(at)
        at += 1 + data[at]
        pivot = np.array(struct.unpack_from("<3f", data, at))
        at += 12
        skinned = False
        if kind != b"RCM1":
            skinned = bool(data[at] & 1)
            at += 1
        if kind == b"RCM4":
            box = np.array(struct.unpack_from("<6f", data, at))
            at += 24
        n = struct.unpack_from("<H", data, at)[0]
        at += 2
        size = 16 if kind == b"RCM4" else 38 if skinned else 32
        raw = np.frombuffer(data, np.uint8, n * size, at).reshape(n, size)
        if kind == b"RCM4":
            packed = np.frombuffer(raw.tobytes(), np.dtype([("p", "<u2", 3), ("n", "<i2", 3), ("t", "<u2", 2)]))
            values = np.concatenate([box[:3] + packed["p"] / 65535 * box[3:], packed["n"] / 32767, packed["t"] / 65535], 1)
        else:
            values = np.frombuffer(raw[:, :32].tobytes(), "<f4").reshape(n, 8).astype(float)
        hold = (raw[:, 32].astype(int), raw[:, 33].astype(int), np.frombuffer(raw[:, 34:].tobytes(), "<f4").astype(float)) if skinned else None
        at += n * size
        parts, zones = [], data[at]
        at += 1
        for _ in range(zones):
            zone, many = struct.unpack_from("<BI", data, at)
            at += 5
            parts.append((zone, np.frombuffer(data, "<u2", many, at).astype(int).reshape(-1, 3)))
            at += many * 2
        points = {}
        if kind in (b"RCM3", b"RCM4"):
            many = data[at]
            at += 1
            for _ in range(many):
                points[text(at)] = struct.unpack_from("<3f", data, at + 1 + data[at])
                at += 1 + data[at] + 24
        models[name] = dict(pos=values[:, :3] + pivot, nrm=values[:, 3:6], uv=values[:, 6:8], parts=parts, hold=hold, points=points)
    return [b[0] for b in bones], models


# ---- looks

PICTURES = {}


def picture(nt, file, data):
    node = nt.nodes.new("ShaderNodeTexImage")
    if file not in PICTURES:
        image = bpy.data.images.load(FOLDER + file)
        image.name = "Recoil " + file
        if data:
            image.colorspace_settings.name = "Non-Color"
        image.pack()                    # kept inside the .blend, if it is saved
        PICTURES[file] = image
    node.image = PICTURES[file]
    return node


def smooth_noise(size, cells, rng):
    """Noise that tiles, by adding a few waves round a circle of random strengths."""
    f = np.fft.fftfreq(size) * size
    r = np.hypot(*np.meshgrid(f, f))
    spectrum = np.fft.fft2(rng.standard_normal((size, size))) * np.exp(-(r / cells) ** 2)
    n = np.fft.ifft2(spectrum).real
    return (n - n.mean()) / n.std()


def camo(name, tones, seed, size=1024, stretch=1.7, digital=False):
    """A tiling camouflage picture: patches of each tone laid one over another, longer across than up."""
    rng = np.random.default_rng(seed)
    picked = np.tile(np.array(tones[0], float), (size, size, 1))
    for k, tone in enumerate(tones[1:]):
        n = smooth_noise(size, 9 + 3 * k, rng) + 0.45 * smooth_noise(size, 26, rng) + 0.16 * smooth_noise(size, 80, rng)
        if digital:
            n = np.kron(n[::16, ::16], np.ones((16, 16)))
        picked[n > (0.35, 0.75, 1.05, 1.35)[k]] = tone
    image = bpy.data.images.new(name, size, size)
    rgba = np.ones((size, size, 4), np.float32)
    rgba[..., :3] = picked                      # the numbers are the screen colours; Blender reads them as sRGB
    image.pixels.foreach_set(rgba.ravel())
    image.update()
    image.pack()
    return image


def linear(c):
    return tuple((v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c)


def material(name, colour, rough, metal=0.0, maps=None, print_=None, print_scale=1.0, skin=False, eye=False, relief=None):
    m = bpy.data.materials.new("Recoil " + name)
    m.use_nodes = True
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    colour = (*colour, 1)
    b.inputs["Base Color"].default_value = colour
    chain = None

    def times(a, c):
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs[0].default_value = 1.0
        for v, slot in ((a, 6), (c, 7)):
            if isinstance(v, tuple):
                mix.inputs[slot].default_value = v
            else:
                nt.links.new(v, mix.inputs[slot])
        return mix.outputs[2]

    if print_:
        uv = nt.nodes.new("ShaderNodeUVMap")
        size = nt.nodes.new("ShaderNodeVectorMath")
        size.operation = "SCALE"
        size.inputs[3].default_value = print_scale
        nt.links.new(uv.outputs[0], size.inputs[0])
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = print_
        nt.links.new(size.outputs[0], tex.inputs[0])
        chain = tex.outputs[0]
    if skin:
        chain = times(picture(nt, "SkinAlbedo.png", False).outputs[0], colour)
        b.inputs["Subsurface Weight"].default_value = 0.06
        b.inputs["Subsurface Scale"].default_value = 0.004
        relief = "SkinNormal.jpg"
    if eye:
        chain = picture(nt, "EyeAlbedo.png", False).outputs[0]
    if maps:
        chain = times(chain or colour, picture(nt, maps + "Shade.jpg", False).outputs[0])
        relief = maps + "Normal.jpg"
    if chain:
        nt.links.new(chain, b.inputs["Base Color"])
    if relief:
        bump = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(picture(nt, relief, True).outputs[0], bump.inputs[1])
        nt.links.new(bump.outputs[0], b.inputs["Normal"])
    return m


def gun_material(gid):
    """A gun in its own four pictures' finish."""
    name = "Recoil gun " + gid
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    mask = picture(nt, "Weapons/" + gid + "Mask.png", True)
    mask.image.alpha_mode = "CHANNEL_PACKED"
    split = nt.nodes.new("ShaderNodeSeparateColor")
    rough = nt.nodes.new("ShaderNodeMath")
    rough.operation = "SUBTRACT"
    rough.inputs[0].default_value = 1.0
    bump = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(picture(nt, "Weapons/" + gid + "Albedo.jpg", False).outputs[0], b.inputs["Base Color"])
    nt.links.new(mask.outputs[0], split.inputs[0])
    nt.links.new(split.outputs[0], b.inputs["Metallic"])
    nt.links.new(mask.outputs[1], rough.inputs[1])
    nt.links.new(rough.outputs[0], b.inputs["Roughness"])
    nt.links.new(picture(nt, "Weapons/" + gid + "Normal.jpg", True).outputs[0], bump.inputs[1])
    nt.links.new(bump.outputs[0], b.inputs["Normal"])
    return m


# ---- the soldiers

def add(name, model, looks, home, pos=None, nrm=None):
    pos = model["pos"] if pos is None else pos
    nrm = model["nrm"] if nrm is None else nrm
    tris = np.concatenate([t for _, t in model["parts"]])
    me = bpy.data.meshes.new(name)
    me.from_pydata(pos.tolist(), [], (tris[:, [0, 2, 1]] if WIND else tris).tolist())
    for zone, _ in model["parts"]:
        me.materials.append(looks[zone])
    me.polygons.foreach_set("material_index", np.concatenate([np.full(len(t), k) for k, (_, t) in enumerate(model["parts"])]).astype(np.int32))
    layer = me.uv_layers.new(name="UVMap")
    corner = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", corner)
    layer.data.foreach_set("uv", model["uv"][corner].astype(np.float32).ravel())
    me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), bool))
    length = np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-6)
    me.normals_split_custom_set_from_vertices((nrm / length).tolist())
    me.update()
    o = bpy.data.objects.new(name, me)
    home.objects.link(o)
    return o


def posed(model, bones, bone=None):
    """A mesh's points and normals with the skeleton posed; `bone` for a rigid thing worn on one."""
    if bone is not None:
        m = bones[bone]
        return model["pos"] @ m[:3, :3].T + m[:3, 3], model["nrm"] @ m[:3, :3].T
    b0, b1, w = model["hold"]
    w = w[:, None]
    def with_(b, v, move):
        m = bones[b]
        return np.einsum("nij,nj->ni", m[:, :3, :3], v) + (m[:, :3, 3] if move else 0)
    return tuple(with_(b0, model[k], k == "pos") * (1 - w) + with_(b1, model[k], k == "pos") * w for k in ("pos", "nrm"))


def soldier(name, pose, looks, worn, place, yaw, home, armor=0):
    root = bpy.data.objects.new(name, None)
    root.empty_display_size = 0.25
    home.objects.link(root)
    bones = np.array([np.array(POSES[pose]["bones"][n]).reshape(4, 4) for n in BONES])
    parts = []
    for part in ("Body", "Uniform", "Kit"):
        parts.append(add(name + " " + part.lower(), SOLDIER[part], looks[part], home, *posed(SOLDIER[part], bones)))
    for part, model in ARMOR.items():
        if part.startswith("Armor") and int(part[-1]) <= armor:
            parts.append(add(name + " " + part.lower(), model, looks["Armor"], home, *posed(model, bones)))
    for thing, bone in worn:
        own = dict(looks["Kit plain"])
        if thing.startswith("Hair"):
            own = {8: looks["hair"], 1: looks["Kit plain"][1]}
        parts.append(add(name + " " + thing.lower(), GEAR[thing], own, home, *posed(GEAR[thing], bones, BONES.index(bone))))
    for side, at in POSES[pose]["hands"].items():
        parts.append(add(name + " hand " + side.lower(), HANDS[side], looks["Hands"], home, *posed(HANDS[side], np.array(at).reshape(-1, 4, 4))))
    gun = POSES[pose]["gun"]
    hold = np.array(POSES[pose]["root"]).reshape(4, 4)
    for part, model in read("Weapons/" + gun + ".bytes")[1].items():
        if not part.endswith((".Mount", ".Round")):
            finish = gun_material(gun)
            parts.append(add(name + " " + part, model, {zone: finish for zone, _ in model["parts"]}, home,
                             model["pos"] @ hold[:3, :3].T + hold[:3, 3], model["nrm"] @ hold[:3, :3].T))
    for p in parts:
        p.parent = root
    root.matrix_world = Matrix.Translation(place) @ Matrix.Rotation(math.radians(yaw), 4, "Z") @ GAME
    return root


def army(tag, tones, gear, tone, seed, digital=False):
    """One army suit: camouflage cloth, webbing in one colour, and a skin tone."""
    print_ = camo("Recoil camo " + tag, tones, seed, digital=digital)
    dark, metal = linear((0.13, 0.13, 0.14)), (0.42, 0.43, 0.45)
    skin = tuple(c / 0.75 for c in linear(tone))
    def cloth(maps, scale):
        return {0: material(tag + " camo " + maps, (1, 1, 1), 0.88, maps=maps, print_=print_, print_scale=scale),
                1: material(tag + " gloves " + maps, dark, 0.75, maps=maps),
                2: material(tag + " buckles " + maps, metal, 0.35, 0.9, maps=maps),
                4: material(tag + " webbing " + maps, linear(gear), 0.8, maps=maps),
                5: material(tag + " armband " + maps, linear((0.18, 0.34, 0.72)), 0.7, maps=maps),
                6: material(tag + " plates " + maps, tuple(c * 0.42 for c in linear(gear)), 0.45, 0.3, maps=maps),
                12: material(tag + " boots " + maps, linear((0.33, 0.25, 0.17)), 0.6, maps=maps),
                13: material(tag + " visor " + maps, (0.012, 0.014, 0.018), 0.06, 0.3)}
    plain = {0: material(tag + " camo", (1, 1, 1), 0.88, print_=print_, print_scale=1.0),
             1: material(tag + " dark", dark, 0.7), 2: material(tag + " metal", metal, 0.35, 0.9),
             4: material(tag + " gear", linear(gear), 0.8)}
    body = {7: material(tag + " skin", skin, 0.5, skin=True), 8: material(tag + " lashes", (0.03, 0.02, 0.015), 0.7),
            9: material(tag + " eyes", (1, 1, 1), 0.1, eye=True)}
    return {"Body": body, "Uniform": cloth("Uniform", UNIFORM_PRINT), "Kit": cloth("Kit", KIT_PRINT), "Armor": cloth("Armor", 1.0), "Kit plain": plain, "Hands": cloth("Hands", 1.0),
            "hair": material(tag + " hair", (0.05, 0.035, 0.025), 0.6, relief="HairCrewNormal.jpg")}


def texel_scale(model):
    """Metres of cloth to one unit of its texture coordinates, so camouflage prints the same size on every piece."""
    t = np.concatenate([t for _, t in model["parts"]])
    p, u = model["pos"][t], model["uv"][t]
    area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1).sum()
    e, f = u[:, 1] - u[:, 0], u[:, 2] - u[:, 0]
    return math.sqrt(area / np.abs(e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]).sum())


def build():
    global BONES, SOLDIER, ARMOR, GEAR, HANDS, WIND, UNIFORM_PRINT, KIT_PRINT
    BONES, SOLDIER = read("Soldier.bytes")
    _, ARMOR = read("Armor.bytes")
    _, GEAR = read("Gear.bytes")
    HANDS = {side: next(iter(read("Hand" + side + ".bytes")[1].values())) for side in "RL"}
    p, n, t = SOLDIER["Body"]["pos"], SOLDIER["Body"]["nrm"], SOLDIER["Body"]["parts"][0][1]
    facing = (np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]) * n[t].sum(1)).sum(1)
    WIND = bool((facing < 0).sum() > (facing > 0).sum())
    UNIFORM_PRINT = texel_scale(SOLDIER["Uniform"]) / 0.62
    KIT_PRINT = texel_scale(SOLDIER["Kit"]) / 0.62

    scene = bpy.data.scenes.new(NAME)
    squad = bpy.data.collections.new("Soldiers")
    stage = bpy.data.collections.new("Stage")
    scene.collection.children.link(squad)
    scene.collection.children.link(stage)

    woodland = army("woodland", [(0.36, 0.38, 0.24), (0.22, 0.27, 0.16), (0.34, 0.25, 0.17), (0.10, 0.11, 0.09)], (0.30, 0.31, 0.22), (0.72, 0.52, 0.40), 3)
    desert = army("desert", [(0.72, 0.63, 0.47), (0.60, 0.49, 0.34), (0.80, 0.73, 0.58), (0.44, 0.34, 0.24)], (0.55, 0.45, 0.32), (0.44, 0.29, 0.20), 7, digital=True)
    night = army("night", [(0.25, 0.27, 0.30), (0.17, 0.19, 0.22), (0.33, 0.36, 0.39), (0.09, 0.10, 0.12)], (0.13, 0.14, 0.15), (0.87, 0.70, 0.59), 11)
    line_up = NAME == "Recoil armor"
    made = [
        soldier(("No armor", "One layer", "Two layers", "Three layers")[k], "rifle", woodland, [("HairCrew", "Head")] if k == 0 else [], ((k - 1.5) * 0.92, 0, 0), -16, squad, k)
        for k in range(4)
    ] if line_up else [
        soldier("Rifleman", "rifle", woodland, [("Helmet", "Head"), ("AssaultPack", "Torso")], (0, 0, 0), -16, squad),
        soldier("Scout", "run", desert, [("Cap", "Head"), ("Headset", "Head"), ("RadioPack", "Torso")], (1.1, 0.75, 0), -4, squad),
        soldier("Gunner", "crouch", night, [("Helmet", "Head"), ("HelmetHeadset", "Head")], (-0.95, 0.15, 0), 14, squad),
    ]

    # Ground, and a low sun with a sky to light the shadows.
    me = bpy.data.meshes.new("Ground")
    me.from_pydata([(-40, -40, 0), (40, -40, 0), (40, 40, 0), (-40, 40, 0)], [], [(0, 1, 2, 3)])
    ground = bpy.data.objects.new("Ground", me)
    stage.objects.link(ground)
    earth = bpy.data.materials.new("Recoil ground")
    earth.use_nodes = True
    nt = earth.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Roughness"].default_value = 0.55
    where = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 1.1
    noise.inputs["Detail"].default_value = 12.0
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.3, (0.045, 0.043, 0.04, 1)
    ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.72, (0.11, 0.1, 0.088, 1)
    wet = nt.nodes.new("ShaderNodeMapRange")
    wet.inputs[1].default_value, wet.inputs[2].default_value, wet.inputs[3].default_value, wet.inputs[4].default_value = 0.36, 0.56, 0.12, 0.7
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25
    bump.inputs["Distance"].default_value = 0.03
    nt.links.new(where.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs[0], ramp.inputs[0])
    nt.links.new(noise.outputs[0], wet.inputs[0])
    nt.links.new(noise.outputs[0], bump.inputs["Height"])
    nt.links.new(ramp.outputs[0], b.inputs["Base Color"])
    nt.links.new(wet.outputs[0], b.inputs["Roughness"])
    nt.links.new(bump.outputs[0], b.inputs["Normal"])
    me.materials.append(earth)

    def lamp(name, kind, at, look, energy, colour, **more):
        data = bpy.data.lights.new(name, kind)
        data.energy, data.color = energy, colour
        for k, v in more.items():
            setattr(data, k, v)
        o = bpy.data.objects.new(name, data)
        o.location = at
        o.rotation_euler = (Vector(look) - Vector(at)).to_track_quat("-Z", "Y").to_euler()
        stage.objects.link(o)
    lamp("Sun", "SUN", (-6, -5, 7), (0, 0, 0.8), 4.2, (1.0, 0.89, 0.74), angle=math.radians(1.2))
    lamp("Rim", "AREA", (3.5, 5.5, 4.0), (0, 0, 1.2), 420, (0.62, 0.78, 1.0), size=3.0)

    world = bpy.data.worlds.new("Recoil sky")
    world.use_nodes = True
    nt = world.node_tree
    back = next(n for n in nt.nodes if n.type == "BACKGROUND")
    where = nt.nodes.new("ShaderNodeTexCoord")
    split = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[0].color = 0.0, (0.60, 0.60, 0.58, 1)
    ramp.color_ramp.elements[1].position, ramp.color_ramp.elements[1].color = 0.55, (0.13, 0.22, 0.38, 1)
    nt.links.new(where.outputs["Generated"], split.inputs[0])
    nt.links.new(split.outputs[2], ramp.inputs[0])
    nt.links.new(ramp.outputs[0], back.inputs[0])
    back.inputs[1].default_value = 0.55
    scene.world = world

    eye = bpy.data.cameras.new("Recoil camera")
    eye.lens = 50
    camera = bpy.data.objects.new("Recoil camera", eye)
    camera.location = (0.0, -5.4, 1.35) if line_up else (-0.35, -4.3, 1.25)
    camera.rotation_euler = (Vector((0.0, 0.0, 0.92) if line_up else (0.08, 0.2, 0.95)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    stage.objects.link(camera)
    scene.camera = camera
    scene.render.resolution_x, scene.render.resolution_y = 1600, 1200
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    return scene, made

if NAME in bpy.data.scenes:
    result = {"already there": NAME}
else:
    before = {s.name: [o.name for o in s.objects] for s in bpy.data.scenes}
    scene, made = build()
    # Ray tracing on the graphics card: Cycles, with the RTX cores (OptiX) doing the rays.
    scene.render.engine = "CYCLES"
    cards = []
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for way in ("OPTIX", "CUDA"):
            try:
                prefs.compute_device_type = way
            except TypeError:
                continue
            prefs.get_devices()
            cards = [d for d in prefs.devices if d.type == way]
            if cards:
                for d in prefs.devices:
                    d.use = d.type == way
                break
        if cards:
            scene.cycles.device = "GPU"
    except Exception as e:
        cards = [str(e)]
    scene.cycles.samples = 256
    scene.cycles.use_denoising = True
    scene.cycles.preview_samples = 128
    scene.cycles.use_preview_denoising = True
    views = 0
    for window in bpy.context.window_manager.windows:
        window.scene = scene
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.shading.type = "RENDERED"
                space.region_3d.view_perspective = "CAMERA"
                space.overlay.show_overlays = False
                area.tag_redraw()
                views += 1
    try:
        bpy.ops.ed.undo_push(message="Add " + NAME)
        undo = True
    except Exception as e:
        undo = str(e)
    result = {"scenes before": before, "scenes now": [s.name for s in bpy.data.scenes], "objects": len(scene.objects),
              "ray tracing on": [getattr(c, "name", c) for c in cards], "views": views, "undo step": undo, "wind": WIND}
'''

if __name__ == "__main__":
    main()
