"""
Texture maps for the soldier, baked in Blender.

Each skinned mesh but the face (the uniform, and the kit) gets one UV layout shared by all
its pieces, and two maps over it:

  <Mesh>Normal.jpg  a tangent-space normal map: the weave of the cloth (Poly Haven height
                    maps, at their real size, in art/polyhaven), a ripstop grid, stitching
                    along every hem and seam, leather grain on the boots, neoprene on the
                    gloves, nylon on the carrier and pouches, twill on the webbing;
  <Mesh>Shade.jpg   ambient occlusion: the shade in folds, under straps, pouches and pads,
                    where the body and kit come close.

The face gets SkinNormal.jpg (pores, fine lines round the eyes and on the forehead); its
skin is painted, shaded and given its relief by paint_face.py.

The game multiplies a zone's colour by the shade map and lights it with the normal map; the
uniform's pattern is laid over the top at its own scale (see Client/Visuals/ModelLibrary.cs).
"""
import math, os
import bpy, bmesh

HERE = os.path.dirname(os.path.abspath(__file__))
HEIGHTS = os.path.normpath(os.path.join(HERE, "..", "polyhaven"))


# ---------------------------------------------------------------------------- UVs

def unwrap_together(objects, margin=0.004):
    """One UV layout for several objects: cut where the surface turns sharply, every island at the same scale, packed together."""
    for obj in objects:
        if not obj.data.uv_layers:
            obj.data.uv_layers.new(name="UVMap")
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=margin, area_weight=0.0,
                             correct_aspect=True, scale_to_bounds=False)
    bpy.ops.object.mode_set(mode='OBJECT')
    for obj in objects:
        obj["own_uv"] = True


def mark_creases(obj, crease=0.4, limit=0.03):
    """A "hem" attribute on a built piece (a pouch, a plate): how far each vertex is from its nearest sharp edge."""
    import outfit
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    outfit.distance_from_edges(bm, limit=limit, crease=crease)
    if bm.verts.layers.float.get("seam") is None:
        layer = bm.verts.layers.float.new("seam")
        for v in bm.verts:
            v[layer] = 1.0
    bm.to_mesh(obj.data)
    bm.free()


# ---------------------------------------------------------------------------- bake materials

class Nodes:
    """A little help building a node tree: sockets in, sockets out."""

    def __init__(self, mat):
        self.nt = mat.node_tree
        self.n, self.l = self.nt.nodes, self.nt.links
        self.coords = self.n.new("ShaderNodeTexCoord")
        self.xyz = self.n.new("ShaderNodeSeparateXYZ")
        self.l.new(self.coords.outputs["Object"], self.xyz.inputs[0])
        self.nrm = self.n.new("ShaderNodeSeparateXYZ")
        self.l.new(self.coords.outputs["Normal"], self.nrm.inputs[0])

    def link(self, a, b):
        if isinstance(a, (int, float)):
            b.default_value = a
        else:
            self.l.new(a, b)

    def math(self, op, a, b=None, clamp=False):
        m = self.n.new("ShaderNodeMath")
        m.operation = op
        m.use_clamp = clamp
        self.link(a, m.inputs[0])
        if b is not None:
            self.link(b, m.inputs[1])
        return m.outputs[0]

    def ramp(self, value, lo, hi, smooth=True):
        """0 below lo, 1 above hi (or the other way when lo > hi), smoothly between."""
        r = self.n.new("ShaderNodeMapRange")
        if smooth:
            r.interpolation_type = 'SMOOTHSTEP'
        r.inputs["From Min"].default_value = lo
        r.inputs["From Max"].default_value = hi
        self.link(value, r.inputs["Value"])
        return r.outputs["Result"]

    def attribute(self, name):
        a = self.n.new("ShaderNodeAttribute")
        a.attribute_name = name
        return a.outputs["Fac"]

    def image(self, path, tile):
        """A height map laid over the surface from three sides, `tile` metres across."""
        mapping = self.n.new("ShaderNodeMapping")
        mapping.inputs["Scale"].default_value = (1 / tile, 1 / tile, 1 / tile)
        self.l.new(self.coords.outputs["Object"], mapping.inputs["Vector"])
        tex = self.n.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(path, check_existing=True)
        tex.image.colorspace_settings.name = 'Non-Color'
        tex.projection = 'BOX'
        tex.projection_blend = 0.25
        tex.interpolation = 'Cubic'
        self.l.new(mapping.outputs[0], tex.inputs["Vector"])
        return tex.outputs["Color"]

    def noise(self, scale, detail=3.0, stretch=(1, 1, 1)):
        mapping = self.n.new("ShaderNodeMapping")
        mapping.inputs["Scale"].default_value = (scale * stretch[0], scale * stretch[1], scale * stretch[2])
        self.l.new(self.coords.outputs["Object"], mapping.inputs["Vector"])
        tex = self.n.new("ShaderNodeTexNoise")
        tex.inputs["Detail"].default_value = detail
        self.l.new(mapping.outputs[0], tex.inputs["Vector"])
        return tex.outputs["Fac"]

    def voronoi(self, scale):
        mapping = self.n.new("ShaderNodeMapping")
        mapping.inputs["Scale"].default_value = (scale, scale, scale)
        self.l.new(self.coords.outputs["Object"], mapping.inputs["Vector"])
        tex = self.n.new("ShaderNodeTexVoronoi")
        self.l.new(mapping.outputs[0], tex.inputs["Vector"])
        return tex.outputs["Distance"]

    def lines(self, spacing, width):
        """A grid of fine raised lines every `spacing` metres, on whichever two axes run across the surface."""
        total = None
        for axis in ("X", "Y", "Z"):
            c = self.math('FRACT', self.math('DIVIDE', self.xyz.outputs[axis], spacing))
            line = self.ramp(self.math('ABSOLUTE', self.math('SUBTRACT', c, 0.5)), 0.5 - width / spacing, 0.5)
            across = self.math('SUBTRACT', 1.0, self.math('ABSOLUTE', self.nrm.outputs[axis]))
            line = self.math('MULTIPLY', line, self.ramp(across, 0.25, 0.7))
            total = line if total is None else self.math('MAXIMUM', total, line)
        return total

    def dashes(self, length):
        """Stitches: short dashes along whatever line they are masked to."""
        along = self.math('ADD', self.math('ADD', self.xyz.outputs["X"], self.math('MULTIPLY', self.xyz.outputs["Y"], 0.83)),
                          self.math('MULTIPLY', self.xyz.outputs["Z"], 1.21))
        wave = self.math('SINE', self.math('MULTIPLY', along, 2 * math.pi / length))
        return self.ramp(wave, -0.1, 0.45)

    def rows(self, distance, offsets, width=0.0006):
        """Rows of stitching `offsets` metres from an edge or seam (distance is that measure)."""
        total = None
        for o in offsets:
            row = self.ramp(self.math('ABSOLUTE', self.math('SUBTRACT', distance, o)), width, 0.0)
            total = row if total is None else self.math('MAXIMUM', total, row)
        return self.math('MULTIPLY', total, self.dashes(0.0042))

    def bump(self, height, distance, normal=None, strength=1.0):
        b = self.n.new("ShaderNodeBump")
        b.inputs["Distance"].default_value = distance
        b.inputs["Strength"].default_value = strength
        self.link(height, b.inputs["Height"])
        if normal is not None:
            self.l.new(normal, b.inputs["Normal"])
        return b.outputs["Normal"]


def bake_material(name, kind, target):
    """
    A material for baking one kind of surface: its detail as a chain of bumps feeding the
    shader's normal, and the target image as the active node.
    """
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    g = Nodes(mat)
    bsdf = g.n["Principled BSDF"]
    H = lambda f: os.path.join(HEIGHTS, f)
    hem = g.attribute("hem")
    seam = g.attribute("seam")
    normal = None
    if kind in ("cloth", "pad"):
        weave = g.image(H("stretch_poplin_disp_512.png"), 0.16) if kind == "cloth" else g.image(H("hessian_230_disp_512.png"), 0.07)
        normal = g.bump(weave, 0.0005)
        if kind == "cloth":
            normal = g.bump(g.lines(0.0065, 0.0005), 0.00035, normal)
        # Fine creases in the cloth.
        normal = g.bump(g.noise(90.0, 4.0, (1.0, 3.0, 1.0)), 0.0007, normal, 0.6)
        # A rolled hem, stitched; seams sunk between two rows of stitching.
        roll = g.ramp(hem, 0.0035, 0.0)
        normal = g.bump(roll, 0.0008, normal)
        normal = g.bump(g.rows(hem, (0.0055, 0.0085)), 0.0005, normal)
        groove = g.math('SUBTRACT', 1.0, g.ramp(seam, 0.0, 0.0018))
        normal = g.bump(g.math('MULTIPLY', groove, -1.0), 0.0009, normal)
        normal = g.bump(g.rows(seam, (0.0035, 0.0062)), 0.0005, normal)
    elif kind == "nylon":
        normal = g.bump(g.image(H("hessian_230_disp_512.png"), 0.075), 0.0005)
        # Binding round every edge, stitched.
        normal = g.bump(g.ramp(hem, 0.004, 0.0), 0.0006, normal)
        normal = g.bump(g.rows(hem, (0.0055,)), 0.0005, normal)
    elif kind == "webbing":
        normal = g.bump(g.image(H("denim_fabric_03_disp_512.png"), 0.05), 0.0006)
        normal = g.bump(g.rows(hem, (0.003,)), 0.0004, normal)
    elif kind == "leather":
        normal = g.bump(g.image(H("brown_leather_disp_512.png"), 0.22), 0.0009)
        normal = g.bump(g.noise(140.0, 4.0), 0.0003, normal, 0.6)
        normal = g.bump(g.rows(hem, (0.004, 0.0065)), 0.0005, normal)
    elif kind == "glove":
        normal = g.bump(g.image(H("scuba_suede_disp_512.png"), 0.09), 0.0006)
        normal = g.bump(g.rows(hem, (0.004,)), 0.0004, normal)
    elif kind in ("handback", "handpalm"):
        # The hands on the gun, seen from very close: woven cloth or suede, each panel rolled over and stitched down at its seams.
        if kind == "handback":
            normal = g.bump(g.image(H("hessian_230_disp_512.png"), 0.034), 0.00035)
            normal = g.bump(g.noise(120.0, 3.0), 0.0004, normal, 0.6)
        else:
            normal = g.bump(g.image(H("scuba_suede_disp_512.png"), 0.05), 0.0004)
            normal = g.bump(g.noise(160.0, 4.0), 0.0005, normal, 0.7)
            # Creases across the palm and the fingers, where leather folds.
            normal = g.bump(g.math('MULTIPLY', g.ramp(g.noise(26.0, 3.0, (0.35, 1.0, 2.6)), 0.56, 0.62), -1.0), 0.0005, normal, 0.7)
        normal = g.bump(g.ramp(hem, 0.0, 0.0016), 0.0007, normal)
        normal = g.bump(g.rows(hem, (0.0028,), 0.0005), 0.0004, normal)
    elif kind == "rubber":
        ridges = g.math('SINE', g.math('MULTIPLY', g.xyz.outputs["Y"], 2 * math.pi / 0.005))
        normal = g.bump(g.ramp(ridges, -0.3, 0.6), 0.0006)
        normal = g.bump(g.noise(300.0, 2.0), 0.0002, normal)
    elif kind == "quilt":
        # Padding: cloth sewn through in squares, stitched along the seams, wherever "qa" or "qb" is a whole number.
        normal = g.bump(g.image(H("stretch_poplin_disp_512.png"), 0.16), 0.0005)
        normal = g.bump(g.noise(70.0, 4.0), 0.0009, normal, 0.6)
        seams = None
        for name in ("qa", "qb"):
            off = g.math('ABSOLUTE', g.math('SUBTRACT', g.math('FRACT', g.math('ADD', g.attribute(name), 0.5)), 0.5))
            off = g.math('MULTIPLY', off, 0.0495)
            seams = off if seams is None else g.math('MINIMUM', seams, off)
        normal = g.bump(g.ramp(seams, 0.0, 0.009), 0.0045, normal)
        normal = g.bump(g.math('MULTIPLY', g.ramp(seams, 0.0009, 0.0), g.dashes(0.0045)), 0.0008, normal)
        normal = g.bump(g.ramp(hem, 0.0035, 0.0), 0.0008, normal)
        normal = g.bump(g.rows(hem, (0.0055,)), 0.0005, normal)
    elif kind == "plate":
        # Painted armor: the grain of the paint, dents, and scratches running one way and another.
        normal = g.bump(g.noise(260.0, 2.0), 0.00016)
        normal = g.bump(g.noise(26.0, 2.0), 0.0009, normal, 0.7)
        for stretch in ((3.0, 60.0, 9.0), (70.0, 4.0, 40.0)):
            normal = g.bump(g.math('MULTIPLY', g.ramp(g.noise(6.0, 2.0, stretch), 0.72, 0.78), -1.0), 0.0003, normal)
    elif kind == "plastic":
        normal = g.bump(g.noise(220.0, 2.0), 0.0002)
        normal = g.bump(g.ramp(hem, 0.003, 0.0), 0.0005, normal)
    elif kind == "skin":
        # Pores, fine lines round the eyes and on the forehead, and lines on the lips.
        pores = g.voronoi(2600.0)
        normal = g.bump(g.math('MULTIPLY', g.ramp(pores, 0.0, 0.32), -1.0), 0.00012)
        normal = g.bump(g.noise(700.0, 3.0), 0.0001, normal, 0.7)
        y, x, z = g.xyz.outputs["Y"], g.xyz.outputs["X"], g.xyz.outputs["Z"]
        forehead = g.math('MULTIPLY', g.ramp(y, 1.662, 1.672), g.ramp(y, 1.705, 1.69))
        forehead = g.math('MULTIPLY', forehead, g.ramp(z, 0.08, 0.11))
        lines = g.ramp(g.math('SINE', g.math('ADD', g.math('MULTIPLY', y, 2 * math.pi / 0.0075),
                                                  g.math('MULTIPLY', g.noise(30.0, 2.0), 3.0))), 0.7, 1.0)
        normal = g.bump(g.math('MULTIPLY', g.math('MULTIPLY', lines, forehead), -0.5), 0.0001, normal)
        side = g.ramp(g.math('ABSOLUTE', x), 0.046, 0.056)
        corner = g.math('MULTIPLY', side, g.math('MULTIPLY', g.ramp(y, 1.615, 1.625), g.ramp(y, 1.655, 1.645)))
        corner = g.math('MULTIPLY', corner, g.ramp(z, 0.07, 0.095))
        crow = g.ramp(g.math('SINE', g.math('MULTIPLY', g.math('ADD', y, g.math('MULTIPLY', z, 0.6)), 2 * math.pi / 0.004)), 0.6, 1.0)
        normal = g.bump(g.math('MULTIPLY', g.math('MULTIPLY', crow, corner), -1.0), 0.0002, normal)
    if normal is not None:
        g.l.new(normal, bsdf.inputs["Normal"])
    tex = g.n.new("ShaderNodeTexImage")
    tex.image = target
    g.n.active = tex
    return mat


# What each piece is made of, by its zones.
KINDS = {
    "Shirt": {"primary": "cloth"}, "Collar": {"primary": "cloth"}, "Cuffs": {"primary": "cloth"},
    "GloveCuffs": {"dark": "glove"}, "Armbands": {"team": "cloth"}, "ElbowPads": {"trim": "pad"},
    "Trousers": {"primary": "cloth"}, "PocketFlaps": {"primary": "cloth"}, "Gloves": {"dark": "glove"},
    "Boots": {"boots": "leather", "dark": "webbing"}, "Soles": {"dark": "rubber"}, "Laces": {"dark": "webbing"},
    "Carrier": {"trim": "nylon", "dark": "webbing", "team": "cloth", "metal": None},
    "Belt": {"dark": "webbing"}, "BeltKit": {"trim": "nylon", "dark": "webbing", "metal": None},
    "KneePads": {"trim": "plastic"}, "KneeStraps": {"dark": "webbing"},
    # The hands that hold the weapons (glove.py).
    "HandR": {"trim": "handback", "dark": "handpalm", "helmet": "plastic"},
    # The armor (armor.py).
    "CombatHelmet": {"helmet": "plate", "dark": "plastic", "metal": None}, "JawGuards": {"helmet": "plate", "dark": "plastic", "metal": None},
    "BlastVisor": {"helmet": "plate", "dark": "plastic", "metal": None},
    "PaddedVest": {"trim": "quilt"}, "VestPads": {"trim": "quilt", "dark": "webbing", "metal": None},
    "StrikePlates": {"helmet": "plate", "team": "cloth", "dark": "cloth", "metal": None},
    "HeavyPlates": {"helmet": "plate", "team": "cloth", "dark": "plastic", "metal": None},
    "ArmPads": {"trim": "quilt"}, "ShoulderPlates": {"helmet": "plate", "metal": None}, "ArmGuards": {"helmet": "plate", "dark": "webbing", "metal": None},
    "LegPads": {"trim": "quilt", "dark": "webbing"}, "ShinGuards": {"helmet": "plate", "dark": "webbing", "metal": None},
    "FPArmorArms1": {"trim": "quilt"}, "FPArmorArms3": {"helmet": "plate", "dark": "webbing", "metal": None},
    "KneeCups": {"helmet": "plate", "metal": None}, "ThighPlates": {"helmet": "plate", "dark": "webbing", "metal": None},
}


def with_materials(objects, zones, image, prefix):
    """Gives each object bake materials for the image (kept zone by zone), and returns how to put them back."""
    names = {v: k for k, v in zones.items()}
    made = {}
    saved = []
    for obj in objects:
        piece = obj.name.split(".")[0]
        kinds = KINDS.get(piece, {})
        saved.append((obj, [p.material_index for p in obj.data.polygons]))
        indices = [p.material_index for p in obj.data.polygons]
        obj.data.materials.clear()
        for zone in range(len(zones)):
            kind = kinds.get(names.get(zone), None) if piece in KINDS else None
            key = (kind, image.name)
            if key not in made:
                made[key] = bake_material("%s_%s_%s" % (prefix, kind or "plain", image.name), kind, image)
            obj.data.materials.append(made[key])
        for p, i in zip(obj.data.polygons, indices):
            p.material_index = i

    def restore():
        for obj, indices in saved:
            obj.data.materials.clear()
            for p, i in zip(obj.data.polygons, indices):
                p.material_index = i
        for mat in made.values():
            bpy.data.materials.remove(mat)
    return restore


def bake(objects, kind, image, samples, clear=True, margin=6):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    if kind == 'NORMAL':
        bpy.ops.object.bake(type='NORMAL', normal_space='TANGENT', margin=margin, use_clear=clear)
    else:
        bpy.ops.object.bake(type=kind, margin=margin, use_clear=clear)


def occlusion(nt, distance, strength):
    """Nodes giving 1 in the open, falling towards 1 - strength where the surface is enclosed."""
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.samples = 16
    ao.inputs["Distance"].default_value = distance
    soft = nt.nodes.new("ShaderNodeMapRange")
    soft.inputs["From Min"].default_value = 0.0
    soft.inputs["From Max"].default_value = 1.0
    soft.inputs["To Min"].default_value = 1.0 - strength
    soft.inputs["To Max"].default_value = 1.0
    nt.links.new(ao.outputs["AO"], soft.inputs["Value"])
    return soft.outputs["Result"]


def with_shade(objects, image, distance=0.12, strength=0.82, wear=0.0):
    """
    Gives objects one material that glows with how open each point is, for an EMIT bake into
    image. wear: how much darker everything is than its edges, which rub bare in patches.
    """
    mat = bpy.data.materials.new("shade_" + image.name)
    mat.use_nodes = True
    nt = mat.node_tree
    for node in list(nt.nodes):
        nt.nodes.remove(node)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    emit = nt.nodes.new("ShaderNodeEmission")
    light = occlusion(nt, distance, strength)
    if wear > 0:
        g = Nodes(mat)
        rubbed = g.math('MULTIPLY', g.ramp(g.attribute("hem"), 0.006, 0.0005), g.ramp(g.noise(55.0, 4.0), 0.42, 0.6))
        grime = g.math('MULTIPLY', g.ramp(g.noise(9.0, 5.0), 0.35, 0.65), wear * 0.6)
        light = g.math('MULTIPLY', light, g.math('SUBTRACT', g.math('ADD', 1.0 - wear, g.math('MULTIPLY', rubbed, wear)), grime), clamp=True)
    nt.links.new(light, emit.inputs["Color"])
    nt.links.new(emit.outputs[0], out.inputs[0])
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = image
    nt.nodes.active = tex
    saved = []
    for obj in objects:
        indices = [p.material_index for p in obj.data.polygons]
        saved.append((obj, indices))
        obj.data.materials.clear()
        obj.data.materials.append(mat)
        for p in obj.data.polygons:
            p.material_index = 0

    def restore():
        for obj, indices in saved:
            obj.data.materials.clear()
            for p, i in zip(obj.data.polygons, indices):
                p.material_index = i
        bpy.data.materials.remove(mat)
    return restore


def ensure_world(distance=0.12):
    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("bake")
    scene.world.light_settings.distance = distance


def save(image, path, quality=92):
    image.filepath_raw = path
    image.file_format = 'JPEG'
    scene = bpy.context.scene
    scene.render.image_settings.quality = quality
    image.save()


def bake_maps(objects, zones, name, out_dir, size=2048, hide=()):
    """
    The normal and shade maps for a mesh made of these objects (already sharing one UV
    layout): <name>Normal.jpg and <name>Shade.jpg in out_dir. Objects in `hide` cast no shade.
    """
    ensure_world()
    for obj in objects:
        if obj.data.attributes.get("hem") is None:
            mark_creases(obj)
    for obj in hide:
        obj.hide_render = True

    normal = bpy.data.images.new(name + "Normal", size, size, alpha=False)
    normal.colorspace_settings.name = 'Non-Color'
    restore = with_materials(objects, zones, normal, name + "N")
    bake(objects, 'NORMAL', normal, 6)
    restore()
    save(normal, os.path.join(out_dir, name + "Normal.jpg"))

    # The shade: ambient occlusion, softened so the deepest folds are shaded rather than
    # black, baked as colour (sRGB), as the game reads it.
    shade = bpy.data.images.new(name + "Shade", size // 2, size // 2, alpha=False)
    restore = with_shade(objects, shade)
    bake(objects, 'EMIT', shade, 32)
    restore()
    save(shade, os.path.join(out_dir, name + "Shade.jpg"))
    for obj in hide:
        obj.hide_render = False
    return os.path.join(out_dir, name + "Normal.jpg"), os.path.join(out_dir, name + "Shade.jpg")


# The armor's plain corner: the backs of plates, which are seen only from underneath, share one
# small square of the maps, and bolts, buckles and the like another beside it.
PLAIN = 0.05


def unwrap_armor(objects, least=0.0035):
    """
    One UV layout for the armor. Sheets (armor.Flat) are laid out as they were made, one piece
    each; helmets, collars and the vest are cut where they turn sharply; anything with less
    surface than `least` square metres, and the backs of plates, go to the plain corner.
    """
    def attribute(mesh, name):
        a = mesh.attributes.get(name)
        return [d.value for d in a.data] if a else None

    plain = {}
    for obj in objects:
        mesh = obj.data
        if not mesh.uv_layers:
            mesh.uv_layers.new(name="UVMap")
        behind, sheet = attribute(mesh, "behind"), attribute(mesh, "sheet")
        # Which faces hang together, and how much surface each such piece has.
        parent = list(range(len(mesh.vertices)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        for p in mesh.polygons:
            for v in p.vertices[1:]:
                parent[find(v)] = find(p.vertices[0])
        area = {}
        for p in mesh.polygons:
            k = find(p.vertices[0])
            area[k] = area.get(k, 0.0) + p.area
        kinds = []
        for p in mesh.polygons:
            if behind and behind[p.index]:
                kinds.append("behind")
            elif sheet and sheet[p.index]:
                kinds.append("sheet")
            else:
                kinds.append("small" if area[find(p.vertices[0])] < least else "cut")
        plain[obj.name] = kinds
        for p, kind in zip(mesh.polygons, kinds):
            p.hide = kind != "cut"
    unwrap_together([o for o in objects if "cut" in plain[o.name]], margin=0.003)

    for obj in objects:
        mesh, kinds = obj.data, plain[obj.name]
        uv = mesh.uv_layers.active.data
        pu, pv = attribute(mesh, "pu"), attribute(mesh, "pv")
        for p, kind in zip(mesh.polygons, kinds):
            if kind == "sheet":
                for loop in p.loop_indices:
                    v = mesh.loops[loop].vertex_index
                    uv[loop].uv = (pu[v], pv[v])
            p.hide = kind in ("small", "behind")
        obj["own_uv"] = True
    # Everything at one scale, packed together.
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.context.scene.tool_settings.use_uv_select_sync = True
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.average_islands_scale()
    bpy.ops.uv.pack_islands(rotate=True, scale=True, margin_method='FRACTION', margin=0.0025, shape_method='CONCAVE')
    bpy.ops.object.mode_set(mode='OBJECT')
    used = 0.0
    for obj in objects:
        mesh, kinds = obj.data, plain[obj.name]
        uv = mesh.uv_layers.active.data
        for p, kind in zip(mesh.polygons, kinds):
            if kind in ("small", "behind"):
                # A little of the corner's square for each face, flattened from whichever side it faces.
                n = p.normal
                axis = max(range(3), key=lambda k: abs(n[k]))
                x0 = 1 - PLAIN if kind == "behind" else 1 - 2 * PLAIN
                for loop in p.loop_indices:
                    co = mesh.vertices[mesh.loops[loop].vertex_index].co
                    a, b = co[(axis + 1) % 3], co[(axis + 2) % 3]
                    uv[loop].uv = (x0 + PLAIN * (0.5 + 0.18 * max(-1.0, min(1.0, a - 0.6))), 1 - PLAIN * (0.5 + 0.18 * max(-1.0, min(1.0, b - 0.6))))
            else:
                points = []
                for loop in p.loop_indices:
                    uv[loop].uv = (uv[loop].uv[0], uv[loop].uv[1] * (1 - PLAIN))
                    points.append(uv[loop].uv.copy())
                used += abs(sum(a.x * b.y - b.x * a.y for a, b in zip(points, points[1:] + points[:1]))) / 2
            p.hide = False
    print("armor maps: %.0f%% used" % (used * 100))


def bake_armor(layers, zones, name, out_dir, size=2048):
    """
    The armor's normal and shade maps. layers: [(how many are on, [objects])], from the first
    layer up: each is shaded by the soldier and the layers under it, never by those over it.
    """
    import numpy as np
    ensure_world()
    objects = [obj for _, pieces in layers for obj in pieces]
    for obj in objects:
        if obj.data.attributes.get("hem") is None:
            mark_creases(obj)

    def finish(image, small, behind):
        """The plain corner: one flat colour for bolts and the like, one for the backs of plates."""
        size = image.size[0]
        px = np.array(image.pixels[:]).reshape(size, size, 4)
        top, right = int(size * (1 - PLAIN)) + 1, int(size * (1 - PLAIN))
        px[top:, int(size * (1 - 2 * PLAIN)):right, :3] = small
        px[top:, right:, :3] = behind
        image.pixels.foreach_set(px.astype(np.float32).ravel())
        image.update()

    normal = bpy.data.images.new(name + "Normal", size, size, alpha=False)
    normal.colorspace_settings.name = 'Non-Color'
    restore = with_materials(objects, zones, normal, name + "N")
    bake(objects, 'NORMAL', normal, 6)
    restore()
    finish(normal, (0.5, 0.5, 1.0), (0.5, 0.5, 1.0))
    save(normal, os.path.join(out_dir, name + "Normal.jpg"))

    shade = bpy.data.images.new(name + "Shade", size // 2, size // 2, alpha=False)
    was = {obj: obj.hide_render for obj in objects}
    numbers = sorted({number for number, _ in layers})
    for number in numbers:
        for n, pieces in layers:
            for obj in pieces:
                obj.hide_render = n > number
        these = [obj for n, pieces in layers if n == number for obj in pieces]
        restore = with_shade(these, shade, wear=0.2)
        bake(these, 'EMIT', shade, 32, clear=number == numbers[0], margin=1)
        restore()
    for obj, hidden in was.items():
        obj.hide_render = hidden
    finish(shade, (0.85, 0.85, 0.85), (0.4, 0.4, 0.4))
    save(shade, os.path.join(out_dir, name + "Shade.jpg"))
    return os.path.join(out_dir, name + "Normal.jpg"), os.path.join(out_dir, name + "Shade.jpg")


def _blur(a, sigma):
    """A Gaussian blur of a 2D numpy array, sigma in pixels; its edges wrap."""
    import numpy as np
    r = max(1, int(math.ceil(sigma * 3)))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    for axis in (0, 1):
        a = sum(w * np.roll(a, i - r, axis) for i, w in enumerate(k))
    return a


def bake_hair(obj, s, path, size=1024):
    """
    A hairstyle's strand normal map. Every texel's place on the hair and the way the hair is
    combed there (its "flow" attribute) are baked, and random noise is smeared along that way
    through the texture: fine strands, and under them locks, that follow the comb wherever it
    turns.
    """
    import numpy as np
    from face import bake_emission
    width, length = s.strands()

    def attribute(name):
        def build(nt):
            node = nt.nodes.new("ShaderNodeAttribute")
            node.attribute_name = name
            return node.outputs["Vector"]
        return build

    # (Emission cannot be negative.)
    flow = bake_emission(obj, size, attribute("flow"), 1)[..., :3] * 2 - 1
    pos = bake_emission(obj, size, attribute("place"), 1)[..., :3]
    cover = pos[..., 1] > 1.3            # it is all on the head: anything lower is empty texture

    def along(a, axis):
        return (np.roll(a, -1, axis) - np.roll(a, 1, axis)) / 2

    pu, pv = along(pos, 1), along(pos, 0)
    inside = cover & np.roll(cover, 1, 0) & np.roll(cover, -1, 0) & np.roll(cover, 1, 1) & np.roll(cover, -1, 1)
    e, f, g = (pu * pu).sum(-1), (pu * pv).sum(-1), (pv * pv).sum(-1)
    texel = float(np.sqrt(np.median(e[inside])))
    # The comb direction in the texture: the step of one texel that goes that way on the head.
    a, b = (flow * pu).sum(-1), (flow * pv).sum(-1)
    det = np.maximum(e * g - f * f, 1e-20)
    du, dv = (a * g - b * f) / det, (b * e - a * f) / det
    size_of = np.sqrt(du * du + dv * dv)
    combed = inside & (size_of > 1e-9) & ((flow * flow).sum(-1) > 0.25)
    du, dv = (np.where(combed, d / np.maximum(size_of, 1e-9), 0.0).astype(np.float32) for d in (du, dv))

    rng = np.random.default_rng(5)
    rows, cols = np.nonzero(combed)

    def smear(noise, steps):
        total, count = noise[rows, cols].copy(), np.ones(len(rows), np.float32)
        for way in (1.0, -1.0):
            x, y = cols + 0.5, rows + 0.5
            going = np.ones(len(rows), bool)
            for _ in range(steps):
                r, c = y.astype(np.int32) % size, x.astype(np.int32) % size
                going &= combed[r, c]
                x, y = x + way * du[r, c], y + way * dv[r, c]
                r, c = y.astype(np.int32) % size, x.astype(np.int32) % size
                keep = going & combed[r, c]
                total += np.where(keep, noise[r, c], 0)
                count += keep
        out = np.zeros((size, size), np.float32)
        out[rows, cols] = total / np.sqrt(count)
        return out

    def slopes(height, steep):
        """A height's slopes along u and v, scaled so they are typically this steep."""
        ok = combed & np.roll(combed, 1, 0) & np.roll(combed, -1, 0) & np.roll(combed, 1, 1) & np.roll(combed, -1, 1)
        su, sv = np.where(ok, along(height, 1), 0), np.where(ok, along(height, 0), 0)
        typical = math.sqrt(float((su[ok] ** 2 + sv[ok] ** 2).mean()))
        return np.clip(su * steep / typical, -1.4, 1.4), np.clip(sv * steep / typical, -1.4, 1.4)

    strand = max(0.55, width * 0.10 / texel)
    fine = smear(_blur(rng.standard_normal((size, size)).astype(np.float32), strand), int(0.007 * length / texel))
    locks = smear(_blur(rng.standard_normal((size, size)).astype(np.float32), strand * 5), int(0.012 * length / texel))
    (fu, fv), (lu, lv) = slopes(_blur(fine, 0.5), 0.42), slopes(_blur(locks, 1.0), 0.26)
    normal = np.dstack([-(fu + lu), -(fv + lv), np.ones((size, size))])
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    pixels = np.ones((size, size, 4), np.float32)
    pixels[..., :3] = normal * 0.5 + 0.5
    image = bpy.data.images.new(obj.name + "Normal", size, size, alpha=False)
    image.colorspace_settings.name = 'Non-Color'
    image.pixels.foreach_set(pixels.ravel())
    save(image, path)
    return path
