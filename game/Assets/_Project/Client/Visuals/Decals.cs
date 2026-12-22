using System.Collections.Generic;
using UnityEngine;

namespace Recoil.Client.Visuals
{
    /// <summary>The pictures on the sheet of stencils and signs (art/surfaces/build_decals.py).</summary>
    public enum Stencil : byte
    {
        Ammunition, Studio, Explosives, Recoil,
        ThisWayUp, Fragile, KeepDry, HighVoltage, ContainerData,
        Number1, Number2, ContainerCode, StripesLong, Serial,
    }

    /// <summary>Where each stencil is on its sheet.</summary>
    public static class Marks
    {
        const float Sheet = 2048f;

        // Left, top, width, height, in the picture's own pixels: the same numbers as in build_decals.py.
        static readonly int[,] Places =
        {
            { 0, 0, 896, 448 }, { 896, 0, 896, 448 }, { 0, 448, 896, 448 }, { 896, 448, 896, 448 },
            { 0, 896, 384, 384 }, { 384, 896, 384, 384 }, { 768, 896, 384, 384 }, { 1152, 896, 384, 384 }, { 1536, 896, 384, 384 },
            { 0, 1280, 256, 256 }, { 256, 1280, 256, 256 }, { 512, 1280, 1024, 256 }, { 0, 1536, 2048, 256 }, { 0, 1792, 1024, 256 },
        };

        /// <summary>A stencil laid over a place. A run of stripes that is shorter than the sheet's is cut off, not squeezed.</summary>
        public static DecalFrame Frame(in BlockMark mark)
        {
            int i = (int)mark.Picture;
            float wide = Places[i, 2], high = Places[i, 3];
            if (mark.Picture == Stencil.StripesLong) wide = Mathf.Min(wide, high * mark.Size.x / mark.Size.y);
            return new DecalFrame(mark.Point, mark.Normal, mark.Up, mark.Size * 0.5f, depth: 0.05f)
            {
                UvLow = new Vector2(Places[i, 0] / Sheet, 1f - (Places[i, 1] + high) / Sheet),
                UvHigh = new Vector2((Places[i, 0] + wide) / Sheet, 1f - Places[i, 1] / Sheet),
                Raise = 0.0006f,
            };
        }
    }

    /// <summary>Where a decal goes: a rectangle in space, how far through it reaches, and which part of a picture it shows.</summary>
    public struct DecalFrame
    {
        public Vector3 Point, Normal, Across, Up;
        public Vector2 Half;
        /// <summary>How far in front of and behind the point a surface may lie and still take it.</summary>
        public float Depth;
        /// <summary>How far off the surface it is drawn, so that the two do not fight.</summary>
        public float Raise;
        /// <summary>How squarely a surface must face it: 1 is straight at it, 0 edge on.</summary>
        public float Facing;
        public Vector2 UvLow, UvHigh;

        /// <param name="up">Which way is up in the picture; it need not be square to the normal.</param>
        public DecalFrame(Vector3 point, Vector3 normal, Vector3 up, Vector2 half, float depth)
        {
            Point = point;
            Normal = normal;
            up -= normal * BlockMesh.Dot(up, normal);
            float length = BlockMesh.Dot(up, up);
            if (length < 1e-6f)
            {
                // Up is straight at us: any way round will do.
                up = Mathf.Abs(normal.y) < 0.9f ? new Vector3(0f, 1f, 0f) : new Vector3(0f, 0f, 1f);
                up -= normal * BlockMesh.Dot(up, normal);
                length = BlockMesh.Dot(up, up);
            }
            Up = up * (1f / Mathf.Sqrt(length));
            Across = BlockMesh.Cross(normal, Up);
            Half = half;
            Depth = depth;
            Raise = 0.001f;
            Facing = 0.3f;
            UvLow = new Vector2(0f, 0f);
            UvHigh = new Vector2(1f, 1f);
        }

        /// <summary>Nothing further from the point than this can take it.</summary>
        public float Reach => Mathf.Sqrt(Half.x * Half.x + Half.y * Half.y + Depth * Depth);
    }

    /// <summary>The triangles of one or more decals.</summary>
    public sealed class DecalShape
    {
        /// <summary>Which triangle of the surface a vertex was cut from, and its place in it: how much of each corner it is.</summary>
        public struct Origin
        {
            public int A, B, C;
            public float ShareB, ShareC;
        }

        public readonly List<Vector3> Vertices = new List<Vector3>(), Normals = new List<Vector3>();
        public readonly List<Vector4> Tangents = new List<Vector4>();
        public readonly List<Vector2> Uvs = new List<Vector2>();
        public readonly List<Origin> Origins = new List<Origin>();
        public readonly List<int> Triangles = new List<int>();

        public void Clear()
        {
            Vertices.Clear();
            Normals.Clear();
            Tangents.Clear();
            Uvs.Clear();
            Origins.Clear();
            Triangles.Clear();
        }
    }

    /// <summary>
    /// Lays pictures over surfaces by cutting out the piece of the surface that is under them, so a
    /// bullet hole follows the ribs of a container and a wound the folds of a sleeve. Plain sums on
    /// plain lists: it runs outside Unity as well.
    /// </summary>
    public static class DecalCutter
    {
        struct Corner
        {
            public float X, Y, Z;       // across, up and out of the decal
            public float ShareB, ShareC;
        }

        // Where each corner of the surface went, so that the triangles round it share it.
        static readonly Dictionary<int, int> Whole = new Dictionary<int, int>();
        static readonly int[] Placed = new int[12];
        static readonly List<Corner> Cutting = new List<Corner>(12), Kept = new List<Corner>(12);

        /// <summary>Cuts the triangles from <paramref name="from"/> up to <paramref name="to"/> (places in the list) to the decal, and adds what is left.</summary>
        public static void Cut(IReadOnlyList<Vector3> vertices, IReadOnlyList<Vector3> normals, IReadOnlyList<int> triangles, int from, int to, in DecalFrame f, DecalShape into)
        {
            Whole.Clear();
            Vector3 normal = f.Normal, across = f.Across, up = f.Up;
            Vector2 half = f.Half, low = f.UvLow, high = f.UvHigh;
            float raise = f.Raise;
            float reach = f.Reach, atX = BlockMesh.Dot(f.Point, f.Across), atY = BlockMesh.Dot(f.Point, f.Up), atZ = BlockMesh.Dot(f.Point, f.Normal);
            for (int i = from; i < to; i += 3)
            {
                int ia = triangles[i], ib = triangles[i + 1], ic = triangles[i + 2];
                Vector3 a = vertices[ia], b = vertices[ib], c = vertices[ic];
                // Most are nowhere near.
                if (Mathf.Min(a.x, Mathf.Min(b.x, c.x)) > f.Point.x + reach || Mathf.Max(a.x, Mathf.Max(b.x, c.x)) < f.Point.x - reach) continue;
                if (Mathf.Min(a.y, Mathf.Min(b.y, c.y)) > f.Point.y + reach || Mathf.Max(a.y, Mathf.Max(b.y, c.y)) < f.Point.y - reach) continue;
                if (Mathf.Min(a.z, Mathf.Min(b.z, c.z)) > f.Point.z + reach || Mathf.Max(a.z, Mathf.Max(b.z, c.z)) < f.Point.z - reach) continue;
                Vector3 face = BlockMesh.Cross(b - a, c - a);
                float size = BlockMesh.Dot(face, face), facing = BlockMesh.Dot(face, f.Normal);
                if (size < 1e-18f || facing <= 0f || facing * facing < f.Facing * f.Facing * size) continue;

                Cutting.Clear();
                Cutting.Add(new Corner { X = BlockMesh.Dot(a, f.Across) - atX, Y = BlockMesh.Dot(a, f.Up) - atY, Z = BlockMesh.Dot(a, f.Normal) - atZ });
                Cutting.Add(new Corner { X = BlockMesh.Dot(b, f.Across) - atX, Y = BlockMesh.Dot(b, f.Up) - atY, Z = BlockMesh.Dot(b, f.Normal) - atZ, ShareB = 1f });
                Cutting.Add(new Corner { X = BlockMesh.Dot(c, f.Across) - atX, Y = BlockMesh.Dot(c, f.Up) - atY, Z = BlockMesh.Dot(c, f.Normal) - atZ, ShareC = 1f });
                for (int side = 0; side < 6 && Cutting.Count > 2; side++) Trim(side, f);
                if (Cutting.Count < 3) continue;

                for (int k = 0; k < Cutting.Count; k++)
                {
                    Corner corner = Cutting[k];
                    int whole = corner.ShareB == 0f && corner.ShareC == 0f ? ia : corner.ShareB == 1f ? ib : corner.ShareC == 1f ? ic : -1;
                    if (whole >= 0 && Whole.TryGetValue(whole, out Placed[k])) continue;
                    Placed[k] = into.Vertices.Count;
                    if (whole >= 0) Whole[whole] = Placed[k];
                    Place(corner, ia, ib, ic);
                }
                for (int k = 2; k < Cutting.Count; k++)
                {
                    into.Triangles.Add(Placed[0]);
                    into.Triangles.Add(Placed[k - 1]);
                    into.Triangles.Add(Placed[k]);
                }
            }

            void Place(in Corner k, int ia, int ib, int ic)
            {
                float shareA = 1f - k.ShareB - k.ShareC;
                Vector3 n = normals[ia] * shareA + normals[ib] * k.ShareB + normals[ic] * k.ShareC;
                float length = Mathf.Sqrt(BlockMesh.Dot(n, n));
                n = length > 1e-6f ? n * (1f / length) : normal;
                Vector3 t = across - n * BlockMesh.Dot(across, n);
                length = Mathf.Sqrt(BlockMesh.Dot(t, t));
                t = length > 1e-4f ? t * (1f / length) : up;
                into.Vertices.Add(vertices[ia] * shareA + vertices[ib] * k.ShareB + vertices[ic] * k.ShareC + n * raise);
                into.Normals.Add(n);
                into.Tangents.Add(new Vector4(t.x, t.y, t.z, BlockMesh.Dot(BlockMesh.Cross(n, t), up) < 0f ? -1f : 1f));
                float u = k.X / half.x * 0.5f + 0.5f, v = k.Y / half.y * 0.5f + 0.5f;
                into.Uvs.Add(new Vector2(low.x + (high.x - low.x) * u, low.y + (high.y - low.y) * v));
                into.Origins.Add(new DecalShape.Origin { A = ia, B = ib, C = ic, ShareB = k.ShareB, ShareC = k.ShareC });
            }
        }

        /// <summary>How far inside one of the decal's six sides a corner is.</summary>
        static float Inside(int side, in Corner c, in DecalFrame f)
        {
            switch (side)
            {
                case 0: return f.Half.x - c.X;
                case 1: return f.Half.x + c.X;
                case 2: return f.Half.y - c.Y;
                case 3: return f.Half.y + c.Y;
                case 4: return f.Depth - c.Z;
                default: return f.Depth + c.Z;
            }
        }

        static void Trim(int side, in DecalFrame f)
        {
            Kept.Clear();
            Corner last = Cutting[Cutting.Count - 1];
            float was = Inside(side, last, f);
            for (int i = 0; i < Cutting.Count; i++)
            {
                Corner next = Cutting[i];
                float now = Inside(side, next, f);
                if (was >= 0f != now >= 0f)
                {
                    float t = was / (was - now);
                    Kept.Add(new Corner
                    {
                        X = last.X + (next.X - last.X) * t, Y = last.Y + (next.Y - last.Y) * t, Z = last.Z + (next.Z - last.Z) * t,
                        ShareB = last.ShareB + (next.ShareB - last.ShareB) * t, ShareC = last.ShareC + (next.ShareC - last.ShareC) * t,
                    });
                }
                if (now >= 0f) Kept.Add(next);
                last = next;
                was = now;
            }
            Cutting.Clear();
            Cutting.AddRange(Kept);
        }
    }
}
