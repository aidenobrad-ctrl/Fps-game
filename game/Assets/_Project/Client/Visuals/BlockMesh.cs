using System.Collections.Generic;
using UnityEngine;

namespace Recoil.Client.Visuals
{
    /// <summary>How a block of the level is put together. The collision is a plain box whichever it is.</summary>
    public enum BlockShape : byte
    {
        /// <summary>One solid piece with softly broken edges.</summary>
        Plain,
        /// <summary>Boards inside a timber frame.</summary>
        Crate,
        /// <summary>Panels between corner posts and rails, like a shipping container.</summary>
        Container,
        /// <summary>A raised floor with a metal edge round the top.</summary>
        Deck,
        /// <summary>A wall or building of panels between pillars, with a base and a coping.</summary>
        Panelled,
    }

    /// <summary>
    /// Works out the geometry of one block of the level: plain lists, so it can be checked
    /// outside Unity. A block has up to two parts, drawn with a material each: the main surface
    /// and the trim (a crate's frame, a container's posts, a deck's edge).
    ///
    /// Nothing ever reaches outside the box that shots and players collide with; where there is a
    /// frame, the frame is flush with that box and the panels sit a little behind it. Edges are
    /// cut back by a centimetre or two and shaded as if rounded, so they catch the light.
    ///
    /// Texture coordinates are metres in the level itself, not on the block, so a surface runs on
    /// unbroken from one block to the next.
    /// </summary>
    public sealed class BlockMesh
    {
        public const int Main = 0, Trim = 1;

        public readonly List<Vector3> Vertices = new List<Vector3>();
        public readonly List<Vector3> Normals = new List<Vector3>();
        public readonly List<Vector4> Tangents = new List<Vector4>();
        public readonly List<Vector2> Uvs = new List<Vector2>();
        /// <summary>Corner indices of the triangles of each part.</summary>
        public readonly List<int>[] Triangles = { new List<int>(), new List<int>() };

        readonly Vector3 _origin;

        // The six sides: outward, then what reads as right and as up when looking at that side.
        static readonly Vector3[] Out = { V(0, 1, 0), V(0, -1, 0), V(0, 0, 1), V(0, 0, -1), V(1, 0, 0), V(-1, 0, 0) };
        static readonly Vector3[] Right = { V(1, 0, 0), V(1, 0, 0), V(-1, 0, 0), V(1, 0, 0), V(0, 0, 1), V(0, 0, -1) };
        static readonly Vector3[] Up = { V(0, 0, 1), V(0, 0, -1), V(0, 1, 0), V(0, 1, 0), V(0, 1, 0), V(0, 1, 0) };

        /// <param name="center">Where the block stands in the level. The mesh itself is centred on zero.</param>
        BlockMesh(Vector3 center) => _origin = center;

        public static BlockMesh Build(BlockShape shape, Vector3 size, Vector3 center)
        {
            var mesh = new BlockMesh(center);
            Vector3 half = size * 0.5f;
            float least = Mathf.Min(size.x, Mathf.Min(size.y, size.z));
            switch (shape)
            {
                case BlockShape.Crate:
                    mesh.Framed(half, beam: Mathf.Clamp(least * 0.09f, 0.07f, 0.11f), inset: 0.022f, bay: 1.3f, grain: true);
                    break;
                case BlockShape.Container:
                    mesh.Framed(half, beam: Mathf.Clamp(least * 0.06f, 0.08f, 0.16f), inset: 0.035f, bay: 0f, grain: false);
                    break;
                case BlockShape.Deck:
                    mesh.Deck(half);
                    break;
                case BlockShape.Panelled:
                    mesh.Framed(half, beam: Mathf.Clamp(size.y * 0.075f, 0.14f, 0.34f), inset: 0.03f, bay: 4f, grain: false);
                    break;
                default:
                    mesh.Box(half * -1f, half, Mathf.Min(0.018f, least * 0.08f), Main);
                    break;
            }
            return mesh;
        }

        /// <summary>Panels set back between beams that run along every edge, with posts between on long sides.</summary>
        void Framed(Vector3 half, float beam, float inset, float bay, bool grain)
        {
            Vector3 inner = V(half.x - inset, half.y - inset, half.z - inset);
            Box(inner * -1f, inner, 0f, Main);

            float cut = Mathf.Min(0.01f, beam * 0.12f);
            float x = half.x, y = half.y, z = half.z, b = beam;
            for (int sx = -1; sx <= 1; sx += 2)
            {
                for (int sz = -1; sz <= 1; sz += 2)
                {
                    // Posts at the corners, the full height.
                    Span(V(sx * x, -y, sz * z), V(sx * (x - b), y, sz * (z - b)), cut, upright: grain);
                }
                for (int sy = -1; sy <= 1; sy += 2)
                {
                    // Rails between them, along each side.
                    Span(V(sx * x, sy * y, -z + b), V(sx * (x - b), sy * (y - b), z - b), cut, upright: false);
                    Span(V(-x + b, sy * y, sx * z), V(x - b, sy * (y - b), sx * (z - b)), cut, upright: false);
                }
            }
            if (bay <= 0f) return;
            Posts(alongX: true);
            Posts(alongX: false);

            void Posts(bool alongX)
            {
                float length = (alongX ? x : z) * 2f;
                int gaps = Mathf.RoundToInt(length / bay);
                for (int i = 1; i < gaps; i++)
                {
                    float at = -length * 0.5f + length * i / gaps, h = b * 0.5f;
                    for (int side = -1; side <= 1; side += 2)
                    {
                        // Slightly shallower than the rails, so the two never fight over the same surface.
                        float face = (alongX ? z : x) - 0.004f, back = face - inset;
                        if (alongX) Span(V(at - h, -y + b, side * face), V(at + h, y - b, side * back), cut * 0.5f, upright: grain);
                        else Span(V(side * face, -y + b, at - h), V(side * back, y - b, at + h), cut * 0.5f, upright: grain);
                    }
                }
            }
        }

        /// <summary>A block with a metal angle round its top edge.</summary>
        void Deck(Vector3 half)
        {
            const float edge = 0.07f, inset = 0.008f;
            Box(V(-half.x + inset, -half.y, -half.z + inset), V(half.x - inset, half.y - inset, half.z - inset), 0f, Main);
            float top = half.y, x = half.x, z = half.z;
            for (int s = -1; s <= 1; s += 2)
            {
                Span(V(s * x, top, -z), V(s * (x - edge), top - edge, z), 0.006f, upright: false);
                Span(V(-x + edge, top, s * z), V(x - edge, top - edge, s * (z - edge)), 0.006f, upright: false);
            }
        }

        /// <summary>A beam of the trim between two opposite corners, in any order.</summary>
        void Span(Vector3 a, Vector3 b, float cut, bool upright)
        {
            Vector3 low = V(Mathf.Min(a.x, b.x), Mathf.Min(a.y, b.y), Mathf.Min(a.z, b.z));
            Vector3 high = V(Mathf.Max(a.x, b.x), Mathf.Max(a.y, b.y), Mathf.Max(a.z, b.z));
            Box(low, high, cut, Trim, upright);
        }

        /// <summary>
        /// A box between two corners. <paramref name="cut"/> takes its edges off at a slant, shaded
        /// smoothly from side to side; zero leaves them sharp. <paramref name="turned"/> turns the
        /// surface a quarter turn on the four sides, for upright boards.
        /// </summary>
        void Box(Vector3 low, Vector3 high, float cut, int part, bool turned = false)
        {
            Vector3 middle = (low + high) * 0.5f, half = (high - low) * 0.5f;
            cut = Mathf.Min(cut, Mathf.Min(half.x, Mathf.Min(half.y, half.z)) * 0.45f);

            for (int f = 0; f < 6; f++)
            {
                Vector3 centre = Out[f] * Reach(Out[f], half);
                Vector3 r = Right[f] * (Reach(Right[f], half) - cut), u = Up[f] * (Reach(Up[f], half) - cut);
                int start = Vertices.Count;
                Corner(middle + centre - r - u, Out[f], f, turned);
                Corner(middle + centre - r + u, Out[f], f, turned);
                Corner(middle + centre + r + u, Out[f], f, turned);
                Corner(middle + centre + r - u, Out[f], f, turned);
                List<int> triangles = Triangles[part];
                triangles.Add(start); triangles.Add(start + 1); triangles.Add(start + 2);
                triangles.Add(start); triangles.Add(start + 2); triangles.Add(start + 3);
            }
            if (cut <= 0f) return;

            // The slanted strips along the twelve edges: each pair of sides that meet.
            for (int a = 0; a < 6; a++)
            {
                for (int b = a + 1; b < 6; b++)
                {
                    if (Dot(Out[a], Out[b]) != 0f) continue;
                    Vector3 along = Absolute(Cross(Out[a], Out[b]));
                    Vector3 end = along * (Reach(along, half) - cut);
                    Vector3 onA = middle + Out[a] * Reach(Out[a], half) + Out[b] * (Reach(Out[b], half) - cut);
                    Vector3 onB = middle + Out[b] * Reach(Out[b], half) + Out[a] * (Reach(Out[a], half) - cut);
                    int start = Vertices.Count;
                    Corner(onA - end, Out[a], a, turned);
                    Corner(onA + end, Out[a], a, turned);
                    Corner(onB + end, Out[b], a, turned);
                    Corner(onB - end, Out[b], a, turned);
                    Vector3 outward = Out[a] + Out[b];
                    Facing(part, start, start + 1, start + 2, outward);
                    Facing(part, start, start + 2, start + 3, outward);
                }
            }

            // The small triangles at the eight corners.
            for (int sx = -1; sx <= 1; sx += 2)
            {
                for (int sy = -1; sy <= 1; sy += 2)
                {
                    for (int sz = -1; sz <= 1; sz += 2)
                    {
                        int y = sy > 0 ? 0 : 1, zf = sz > 0 ? 2 : 3, x = sx > 0 ? 4 : 5;
                        int start = Vertices.Count;
                        Corner(middle + V(sx * (half.x - cut), sy * half.y, sz * (half.z - cut)), Out[y], y, turned);
                        Corner(middle + V(sx * (half.x - cut), sy * (half.y - cut), sz * half.z), Out[zf], y, turned);
                        Corner(middle + V(sx * half.x, sy * (half.y - cut), sz * (half.z - cut)), Out[x], y, turned);
                        Facing(part, start, start + 1, start + 2, V(sx, sy, sz));
                    }
                }
            }
        }

        /// <summary>One corner of a triangle: its texture coordinates are read off side <paramref name="f"/>'s plane.</summary>
        void Corner(Vector3 point, Vector3 normal, int f, bool turned)
        {
            Vector3 across = Right[f], up = Up[f];
            if (turned && f > 1)
            {
                across = Up[f];
                up = Right[f] * -1f;
            }
            Vector3 inLevel = point + _origin;
            Vertices.Add(point);
            Normals.Add(normal);
            Uvs.Add(new Vector2(Dot(inLevel, across), Dot(inLevel, up)));

            // The direction the texture runs in, kept square to the normal. Along the slanted
            // edges the normal can lie in it; there the side's own outward direction stands in.
            Vector3 tangent = across - normal * Dot(across, normal);
            if (Dot(tangent, tangent) < 0.01f) tangent = Out[f] * -Dot(across, normal);
            float hand = Dot(Cross(normal, tangent), up);
            if (Mathf.Abs(hand) < 0.01f) hand = Dot(Cross(Out[f], across), up);
            Tangents.Add(new Vector4(tangent.x, tangent.y, tangent.z, hand < 0f ? -1f : 1f));
        }

        /// <summary>Adds a triangle, wound so that it is seen from outside.</summary>
        void Facing(int part, int a, int b, int c, Vector3 outward)
        {
            Vector3 normal = Cross(Vertices[b] - Vertices[a], Vertices[c] - Vertices[a]);
            List<int> triangles = Triangles[part];
            triangles.Add(a);
            triangles.Add(Dot(normal, outward) >= 0f ? b : c);
            triangles.Add(Dot(normal, outward) >= 0f ? c : b);
        }

        static Vector3 V(float x, float y, float z) => new Vector3(x, y, z);
        static float Dot(Vector3 a, Vector3 b) => a.x * b.x + a.y * b.y + a.z * b.z;
        static float Reach(Vector3 axis, Vector3 half) => Mathf.Abs(axis.x) * half.x + Mathf.Abs(axis.y) * half.y + Mathf.Abs(axis.z) * half.z;
        static Vector3 Absolute(Vector3 v) => V(Mathf.Abs(v.x), Mathf.Abs(v.y), Mathf.Abs(v.z));
        static Vector3 Cross(Vector3 a, Vector3 b) => V(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x);
    }
}
