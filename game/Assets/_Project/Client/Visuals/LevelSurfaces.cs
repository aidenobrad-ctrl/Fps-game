using System.Collections.Generic;
using UnityEngine;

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
        static readonly Dictionary<(BlockShape, Vector3, Vector3), Mesh> Meshes = new Dictionary<(BlockShape, Vector3, Vector3), Mesh>();

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics()
        {
            Materials.Clear();
            Meshes.Clear();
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
                default: return 2f;
            }
        }

        public static string ColorResource(Surface surface) => "Surfaces/" + surface + "Color";
        public static string NormalResource(Surface surface) => "Surfaces/" + surface + "Normal";
        public static string MaskResource(Surface surface) => "Surfaces/" + surface + "Mask";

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

            Mesh mesh = MeshOf(look.Shape, size, center);
            go.AddComponent<MeshFilter>().sharedMesh = mesh;
            go.AddComponent<MeshRenderer>().sharedMaterials = mesh.subMeshCount > 1
                ? new[] { Get(look.Main), Get(look.Trim) }
                : new[] { Get(look.Main) };
            if (solid) go.AddComponent<BoxCollider>().size = size;
            return go;
        }

        /// <summary>The mesh of a block. Kept, because the same maps come round again and again.</summary>
        static Mesh MeshOf(BlockShape shape, Vector3 size, Vector3 center)
        {
            var key = (shape, size, center);
            if (Meshes.TryGetValue(key, out Mesh cached) && cached != null) return cached;

            BlockMesh built = BlockMesh.Build(shape, size, center);
            var mesh = new Mesh { name = shape + " " + size };
            mesh.SetVertices(built.Vertices);
            mesh.SetNormals(built.Normals);
            mesh.SetTangents(built.Tangents);
            mesh.SetUVs(0, built.Uvs);
            bool trimmed = built.Triangles[BlockMesh.Trim].Count > 0;
            mesh.subMeshCount = trimmed ? 2 : 1;
            mesh.SetTriangles(built.Triangles[BlockMesh.Main], 0);
            if (trimmed) mesh.SetTriangles(built.Triangles[BlockMesh.Trim], 1);
            mesh.RecalculateBounds();

            Meshes[key] = mesh;
            return mesh;
        }
    }
}
