using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace Recoil.Client.Visuals
{
    /// <summary>What a bullet does to a surface: how the hole looks and what flies out of it.</summary>
    public enum HoleKind : byte
    {
        /// <summary>Concrete and paving: a crater of pale, broken stone.</summary>
        Stone,
        /// <summary>The same in asphalt, darker.</summary>
        Asphalt,
        /// <summary>...and in plaster, whiter.</summary>
        Plaster,
        Brick,
        /// <summary>A round hole with its lip bent in and the paint cracked off round it.</summary>
        Metal,
        /// <summary>A hole with the fibres torn along the grain.</summary>
        Wood,
        /// <summary>Not a hole: blood, on whatever stood behind someone.</summary>
        Blood,
    }

    /// <summary>
    /// The marks a fight leaves on the level: bullet holes, each kind of surface breaking in its own
    /// way, and blood. A mark is cut out of the very surface it is on (<see cref="DecalCutter"/>), so
    /// it bends round a container's ribs and stops at a board's edge, and it is lit and shaded like
    /// the rest of the level, with real depth to look into. They stay until there are so many that
    /// the oldest have to go. Without their pictures nothing is drawn here, and the caller is told.
    /// </summary>
    public sealed class SurfaceDecals
    {
        const int Kinds = 7;
        /// <summary>How many marks of each kind there can be at once.</summary>
        const int Most = 90;

        sealed class Sheet
        {
            public Mesh Mesh;
            public readonly List<DecalShape> Marks = new List<DecalShape>();
            public int Next;
            public bool Changed;
        }

        static readonly List<Vector3> Vertices = new List<Vector3>(), Normals = new List<Vector3>();
        static readonly List<Vector4> Tangents = new List<Vector4>();
        static readonly List<Vector2> Uvs = new List<Vector2>();
        static readonly List<int> Triangles = new List<int>();

        readonly Sheet[] _sheets = new Sheet[Kinds];
        readonly DecalShape _cut = new DecalShape();

        /// <summary>The pictures and the material are there.</summary>
        public bool Available { get; }

        public SurfaceDecals(Transform parent)
        {
            var asset = Resources.Load<Material>("Materials/HoleLit");
            if (asset == null || asset.shader == null || !asset.shader.isSupported || asset.GetTexture("_BaseMap") == null) return;
            for (int i = 0; i < Kinds; i++)
            {
                var go = new GameObject((HoleKind)i + " Marks");
                go.transform.SetParent(parent, false);
                var mesh = new Mesh { name = go.name };
                mesh.MarkDynamic();
                go.AddComponent<MeshFilter>().sharedMesh = mesh;
                var renderer = go.AddComponent<MeshRenderer>();
                renderer.sharedMaterial = new Material(asset) { name = go.name };
                renderer.sharedMaterial.SetColor("_BaseColor", Tint((HoleKind)i));
                // Blood lies on a surface; it has no depth.
                if ((HoleKind)i == HoleKind.Blood) renderer.sharedMaterial.SetFloat("_Parallax", 0f);
                renderer.shadowCastingMode = ShadowCastingMode.Off;
                _sheets[i] = new Sheet { Mesh = mesh };
            }
            Available = true;
        }

        static Color Tint(HoleKind kind)
        {
            switch (kind)
            {
                case HoleKind.Asphalt: return new Color(0.5f, 0.5f, 0.52f);
                case HoleKind.Stone: return new Color(0.93f, 0.93f, 0.93f);
                default: return Color.white;
            }
        }

        /// <summary>What a surface breaks like.</summary>
        public static HoleKind KindOf(Surface surface)
        {
            switch (surface)
            {
                case Surface.Asphalt: return HoleKind.Asphalt;
                case Surface.Plaster: return HoleKind.Plaster;
                case Surface.Brick: return HoleKind.Brick;
                case Surface.Planks:
                case Surface.Crate:
                case Surface.CrateOlive: return HoleKind.Wood;
                case Surface.Pavers:
                case Surface.WornConcrete:
                case Surface.Concrete: return HoleKind.Stone;
                default: return HoleKind.Metal;
            }
        }

        /// <summary>
        /// Leaves a mark on what was struck. <paramref name="size"/> is 1 for a rifle's bullet.
        /// Returns false if there was nothing to leave it on, or no pictures to do it with.
        /// </summary>
        public bool Place(in LevelSurfaces.Struck struck, HoleKind kind, float size)
        {
            if (!Available || struck.Block == null || (struck.Gap && kind != HoleKind.Blood)) return false;

            // Which picture: the sheet has four across and four down (see art/surfaces/build_decals.py).
            int row = kind == HoleKind.Metal ? 1 : kind == HoleKind.Wood ? 2 : kind == HoleKind.Brick || kind == HoleKind.Blood ? 3 : 0;
            int column = row < 3 ? Random.Range(0, 4) : Random.Range(0, 2) + (kind == HoleKind.Blood ? 2 : 0);
            float wide = (kind == HoleKind.Metal || kind == HoleKind.Wood ? 0.205f : kind == HoleKind.Blood ? 1f : 0.26f) * size;

            Vector3 up;
            if (kind == HoleKind.Wood) up = Vector3.Cross(struck.Grain, struck.Normal) * (Random.value < 0.5f ? 1f : -1f);
            else if (kind == HoleKind.Blood && Mathf.Abs(struck.Block.TransformDirection(struck.Normal).y) < 0.7f) up = struck.Block.InverseTransformDirection(Vector3.up);
            else up = Quaternion.AngleAxis(Random.Range(0f, 360f), struck.Normal) * (Mathf.Abs(struck.Normal.y) < 0.9f ? Vector3.up : Vector3.forward);

            var frame = new DecalFrame(struck.Point, struck.Normal, up, new Vector2(wide, wide) * 0.5f, kind == HoleKind.Blood ? 0.16f : 0.022f * Mathf.Max(1f, size))
            {
                UvLow = new Vector2(column * 0.25f, 0.75f - row * 0.25f),
                UvHigh = new Vector2(column * 0.25f + 0.25f, 1f - row * 0.25f),
                // Newer marks lie over older ones.
                Raise = 0.0010f + Random.value * 0.0006f,
                Facing = kind == HoleKind.Blood ? 0.12f : 0.45f,
            };
            _cut.Clear();
            struck.Shape.Cut(frame, _cut);
            if (_cut.Triangles.Count == 0) return false;

            Sheet sheet = _sheets[(int)kind];
            DecalShape mark;
            if (sheet.Marks.Count < Most)
            {
                mark = new DecalShape();
                sheet.Marks.Add(mark);
            }
            else
            {
                mark = sheet.Marks[sheet.Next];
                sheet.Next = (sheet.Next + 1) % Most;
                mark.Clear();
            }
            Matrix4x4 place = struck.Block.localToWorldMatrix;
            for (int i = 0; i < _cut.Vertices.Count; i++)
            {
                mark.Vertices.Add(place.MultiplyPoint3x4(_cut.Vertices[i]));
                mark.Normals.Add(place.MultiplyVector(_cut.Normals[i]));
                Vector4 t = _cut.Tangents[i];
                Vector3 along = place.MultiplyVector(new Vector3(t.x, t.y, t.z));
                mark.Tangents.Add(new Vector4(along.x, along.y, along.z, t.w));
                mark.Uvs.Add(_cut.Uvs[i]);
            }
            mark.Triangles.AddRange(_cut.Triangles);
            sheet.Changed = true;
            return true;
        }

        /// <summary>Puts this frame's new marks in the meshes that are drawn, once however many there were.</summary>
        public void Update()
        {
            if (!Available) return;
            foreach (Sheet sheet in _sheets)
            {
                if (!sheet.Changed) continue;
                sheet.Changed = false;
                Vertices.Clear();
                Normals.Clear();
                Tangents.Clear();
                Uvs.Clear();
                Triangles.Clear();
                foreach (DecalShape mark in sheet.Marks)
                {
                    int from = Vertices.Count;
                    Vertices.AddRange(mark.Vertices);
                    Normals.AddRange(mark.Normals);
                    Tangents.AddRange(mark.Tangents);
                    Uvs.AddRange(mark.Uvs);
                    foreach (int i in mark.Triangles) Triangles.Add(from + i);
                }
                sheet.Mesh.Clear();
                sheet.Mesh.indexFormat = Vertices.Count > 65000 ? IndexFormat.UInt32 : IndexFormat.UInt16;
                sheet.Mesh.SetVertices(Vertices);
                sheet.Mesh.SetNormals(Normals);
                sheet.Mesh.SetTangents(Tangents);
                sheet.Mesh.SetUVs(0, Uvs);
                sheet.Mesh.SetTriangles(Triangles, 0);
                sheet.Mesh.RecalculateBounds();
            }
        }

        /// <summary>A clean level.</summary>
        public void Clear()
        {
            if (!Available) return;
            foreach (Sheet sheet in _sheets)
            {
                sheet.Marks.Clear();
                sheet.Next = 0;
                sheet.Changed = false;
                sheet.Mesh.Clear();
            }
        }
    }
}
