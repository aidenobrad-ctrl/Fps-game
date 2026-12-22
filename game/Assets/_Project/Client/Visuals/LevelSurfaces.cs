using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace Recoil.Client.Visuals
{
    /// <summary>
    /// The materials and meshes the levels are drawn with: photographed surfaces (colour, normal
    /// map, and a mask of metalness, occlusion and smoothness) from Resources/Surfaces, tiled at
    /// their real size. art/surfaces/build_surfaces.py makes the textures. If they are missing the
    /// level is still drawn, in the plain prototype material.
    /// </summary>
    public static class LevelSurfaces
    {
        const string MaterialResource = "Materials/SurfaceLit";
        const string UrpLit = "Universal Render Pipeline/Lit";

        static readonly Dictionary<(Surface, Color32), Material> Materials = new Dictionary<(Surface, Color32), Material>();
        static readonly Dictionary<(BlockShape, Vector3, Vector3), Built> Meshes = new Dictionary<(BlockShape, Vector3, Vector3), Built>();
        static readonly Dictionary<Color32, Material> Inks = new Dictionary<Color32, Material>();
        static readonly List<DrawnBlock> Drawn = new List<DrawnBlock>();

        /// <summary>A block's shape, and the meshes made of it: itself, and what is painted on it, one part for each ink.</summary>
        sealed class Built
        {
            public BlockMesh Shape;
            public Mesh Mesh, Marks;
            /// <summary>Which part of the shape (<see cref="BlockMesh.Main"/> and so on) each submesh is.</summary>
            public int[] Parts;
            public Color[] Inks;
        }

        /// <summary>A block standing in the level now, for finding what a bullet struck.</summary>
        struct DrawnBlock
        {
            public Transform Transform;
            public BlockMesh Shape;
            public Vector3 Half;
            public BlockLook Look;
        }

        /// <summary>What was struck: the block, where in its own frame, and what that spot is made of.</summary>
        public struct Struck
        {
            public Transform Block;
            public BlockMesh Shape;
            public Surface Surface;
            /// <summary>In the block's own frame. <see cref="Grain"/> is the way the wood, or the picture on it, runs there.</summary>
            public Vector3 Point, Normal, Grain;
            /// <summary>It went between two boards, or into a slot: there is nothing there to leave a hole in.</summary>
            public bool Gap;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics()
        {
            Materials.Clear();
            Meshes.Clear();
            Inks.Clear();
            Drawn.Clear();
        }

        /// <summary>How many metres of the real surface one repeat of its texture shows.</summary>
        public static float SizeInMetres(Surface surface)
        {
            switch (surface)
            {
                case Surface.Asphalt: return 4f;
                case Surface.Pavers: return 3f;
                case Surface.WornConcrete: return 3f;
                case Surface.Concrete: return 2.5f;
                case Surface.Brick: return 3f;
                case Surface.PaintedMetal: return 2.5f;
                case Surface.TreadPlate: return 0.5f;
                default: return surface >= Surface.SteelNavy ? 2.6f : 2f;
            }
        }

        public static string ColorResource(Surface surface) => "Surfaces/" + surface + "Color";
        public static string NormalResource(Surface surface) => "Surfaces/" + Relief(surface) + "Normal";
        public static string MaskResource(Surface surface) => "Surfaces/" + Relief(surface) + "Mask";

        /// <summary>Whose normal map and mask a surface has: every paint of steel has steel's, and painted crates have the crates'.</summary>
        static string Relief(Surface surface) => surface >= Surface.SteelNavy ? "Steel" : surface == Surface.CrateOlive ? "Crate" : surface.ToString();

        /// <summary>The material for a surface in a colour. Shared: one for each pair.</summary>
        public static Material Get(SurfacePaint paint)
        {
            var key = (paint.Surface, (Color32)paint.Tint);
            if (Materials.TryGetValue(key, out Material cached) && cached != null) return cached;

            // The material asset is what keeps this combination of the shader in a built game.
            var asset = Resources.Load<Material>(MaterialResource);
            var color = Resources.Load<Texture2D>(ColorResource(paint.Surface));
            Material material;
            if (asset == null || color == null || asset.shader == null || asset.shader.name != UrpLit || !asset.shader.isSupported)
            {
                material = GreyboxMaterials.Grid(paint.Tint);
            }
            else
            {
                material = new Material(asset) { name = paint.Surface + " #" + ColorUtility.ToHtmlStringRGB(paint.Tint) };
                float repeats = 1f / SizeInMetres(paint.Surface);
                material.SetTexture("_BaseMap", color);
                material.SetTextureScale("_BaseMap", new Vector2(repeats, repeats));
                material.SetColor("_BaseColor", paint.Tint);
                material.SetTexture("_BumpMap", Resources.Load<Texture2D>(NormalResource(paint.Surface)));
                var mask = Resources.Load<Texture2D>(MaskResource(paint.Surface));
                material.SetTexture("_MetallicGlossMap", mask);
                material.SetTexture("_OcclusionMap", mask);
            }
            Materials[key] = material;
            return material;
        }

        /// <summary>
        /// A block of the level. Its collision, when it has one of its own, is a plain box of the
        /// size given, whatever shape is drawn.
        /// </summary>
        /// <param name="solid">False for a block that is only drawn, where the collision is built elsewhere.</param>
        public static GameObject Block(Transform parent, string name, Vector3 center, Vector3 size, BlockLook look, bool solid = true)
        {
            var go = new GameObject(name) { layer = Shared.Simulation.GameLayers.Default };
            go.transform.SetParent(parent, false);
            go.transform.localPosition = center;

            Built built = Build(look.Shape, size, center);
            go.AddComponent<MeshFilter>().sharedMesh = built.Mesh;
            var materials = new Material[built.Parts.Length];
            for (int i = 0; i < materials.Length; i++) materials[i] = Get(PaintOf(look, built.Parts[i]));
            go.AddComponent<MeshRenderer>().sharedMaterials = materials;
            if (built.Marks != null) Mark(go.transform, built);
            if (solid) go.AddComponent<BoxCollider>().size = size;

            Drawn.RemoveAll(b => b.Transform == null);
            Drawn.Add(new DrawnBlock { Transform = go.transform, Shape = built.Shape, Half = size * 0.5f, Look = look });
            return go;
        }

        static SurfacePaint PaintOf(in BlockLook look, int part)
        {
            switch (part)
            {
                case BlockMesh.Main: return look.Main;
                case BlockMesh.Trim: return look.Trim;
                case BlockMesh.Metal: return LevelLook.Hardware;
                default: return LevelLook.Shadow;
            }
        }

        /// <summary>The stencils and signs, as a second thing drawn just off the first. Without their picture there are none.</summary>
        static void Mark(Transform block, Built built)
        {
            var materials = new Material[built.Inks.Length];
            for (int i = 0; i < materials.Length; i++)
            {
                materials[i] = Ink(built.Inks[i]);
                if (materials[i] == null) return;
            }
            var go = new GameObject("Marks") { layer = block.gameObject.layer };
            go.transform.SetParent(block, false);
            go.AddComponent<MeshFilter>().sharedMesh = built.Marks;
            var renderer = go.AddComponent<MeshRenderer>();
            renderer.sharedMaterials = materials;
            renderer.shadowCastingMode = ShadowCastingMode.Off;
        }

        static Material Ink(Color ink)
        {
            Color32 key = ink;
            if (Inks.TryGetValue(key, out Material cached) && cached != null) return cached;
            var asset = Resources.Load<Material>("Materials/MarkLit");
            if (asset == null || asset.shader == null || asset.shader.name != UrpLit || !asset.shader.isSupported) return null;
            var material = new Material(asset) { name = "Ink #" + ColorUtility.ToHtmlStringRGBA(ink) };
            material.SetColor("_BaseColor", ink);
            Inks[key] = material;
            return material;
        }

        /// <summary>
        /// What is drawn where a bullet struck the level. The bullet met the block's plain box; this
        /// follows it on to the board, the rib or the bolt that is really there, up to a few
        /// centimetres behind.
        /// </summary>
        public static bool Strike(Vector3 point, Vector3 normal, out Struck struck)
        {
            struck = default;
            const float slack = 0.03f, before = 0.05f, behind = 0.12f;
            foreach (DrawnBlock block in Drawn)
            {
                if (block.Transform == null || !block.Transform.gameObject.activeInHierarchy) continue;
                Vector3 at = block.Transform.InverseTransformPoint(point);
                if (Mathf.Abs(at.x) > block.Half.x + slack || Mathf.Abs(at.y) > block.Half.y + slack || Mathf.Abs(at.z) > block.Half.z + slack) continue;
                Vector3 outward = block.Transform.InverseTransformDirection(normal).normalized;
                if (!block.Shape.Meets(at + outward * before, -outward, before + behind, out float far, out Vector3 facing, out Vector3 grain, out int part)) continue;
                struck = new Struck
                {
                    Block = block.Transform, Shape = block.Shape, Surface = PaintOf(block.Look, part).Surface,
                    Point = at + outward * (before - far), Normal = facing, Grain = grain, Gap = part == BlockMesh.Dark,
                };
                return true;
            }
            return false;
        }

        /// <summary>The first block along a line, as it is drawn.</summary>
        public static bool Trace(Vector3 from, Vector3 along, float reach, out Struck struck)
        {
            struck = default;
            bool any = false;
            foreach (DrawnBlock block in Drawn)
            {
                if (block.Transform == null || !block.Transform.gameObject.activeInHierarchy) continue;
                Vector3 at = block.Transform.InverseTransformPoint(from), way = block.Transform.InverseTransformDirection(along);
                if (!Crosses(at, way, reach, block.Half)) continue;
                if (!block.Shape.Meets(at, way, reach, out float far, out Vector3 facing, out Vector3 grain, out int part)) continue;
                reach = far;
                any = true;
                struck = new Struck { Block = block.Transform, Shape = block.Shape, Surface = PaintOf(block.Look, part).Surface, Point = at + way * far, Normal = facing, Grain = grain, Gap = part == BlockMesh.Dark };
            }
            return any;
        }

        /// <summary>Whether a line meets a box centred on zero.</summary>
        static bool Crosses(Vector3 from, Vector3 along, float reach, Vector3 half)
        {
            float enter = 0f, leave = reach;
            for (int axis = 0; axis < 3; axis++)
            {
                float o = from[axis], d = along[axis], h = half[axis];
                if (Mathf.Abs(d) < 1e-7f)
                {
                    if (Mathf.Abs(o) > h) return false;
                    continue;
                }
                float a = (-h - o) / d, b = (h - o) / d;
                enter = Mathf.Max(enter, Mathf.Min(a, b));
                leave = Mathf.Min(leave, Mathf.Max(a, b));
                if (enter > leave) return false;
            }
            return true;
        }

        /// <summary>The meshes of a block. Kept, because the same maps come round again and again.</summary>
        static Built Build(BlockShape shape, Vector3 size, Vector3 center)
        {
            var key = (shape, size, center);
            if (Meshes.TryGetValue(key, out Built cached) && cached.Mesh != null) return cached;

            BlockMesh block = BlockMesh.Build(shape, size, center);
            var parts = new List<int>();
            for (int part = 0; part < BlockMesh.Parts; part++)
            {
                if (block.Triangles[part].Count > 0) parts.Add(part);
            }
            var mesh = new Mesh { name = shape + " " + size };
            if (block.Vertices.Count > 65000) mesh.indexFormat = IndexFormat.UInt32;
            mesh.SetVertices(block.Vertices);
            mesh.SetNormals(block.Normals);
            mesh.SetTangents(block.Tangents);
            mesh.SetUVs(0, block.Uvs);
            mesh.subMeshCount = parts.Count;
            for (int i = 0; i < parts.Count; i++) mesh.SetTriangles(block.Triangles[parts[i]], i);
            mesh.RecalculateBounds();

            var built = new Built { Shape = block, Mesh = mesh, Parts = parts.ToArray() };
            if (block.Marks.Count > 0) PaintMarks(built);
            Meshes[key] = built;
            return built;
        }

        static void PaintMarks(Built built)
        {
            var shape = new DecalShape();
            var inks = new List<Color>();
            var lists = new List<List<int>>();
            foreach (BlockMark mark in built.Shape.Marks)
            {
                int from = shape.Triangles.Count;
                built.Shape.Cut(Marks.Frame(mark), shape);
                if (shape.Triangles.Count == from) continue;
                int ink = inks.IndexOf(mark.Ink);
                if (ink < 0)
                {
                    ink = inks.Count;
                    inks.Add(mark.Ink);
                    lists.Add(new List<int>());
                }
                lists[ink].AddRange(shape.Triangles.GetRange(from, shape.Triangles.Count - from));
            }
            if (inks.Count == 0) return;
            var mesh = new Mesh { name = built.Mesh.name + " Marks" };
            if (shape.Vertices.Count > 65000) mesh.indexFormat = IndexFormat.UInt32;
            mesh.SetVertices(shape.Vertices);
            mesh.SetNormals(shape.Normals);
            mesh.SetTangents(shape.Tangents);
            mesh.SetUVs(0, shape.Uvs);
            mesh.subMeshCount = inks.Count;
            for (int i = 0; i < inks.Count; i++) mesh.SetTriangles(lists[i], i);
            mesh.RecalculateBounds();
            built.Marks = mesh;
            built.Inks = inks.ToArray();
        }
    }
}
