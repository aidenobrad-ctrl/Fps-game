using System.Collections.Generic;
using UnityEngine;

namespace Recoil.Client.Visuals
{
    /// <summary>How a block of the level is put together. The collision is a plain box whichever it is.</summary>
    public enum BlockShape : byte
    {
        /// <summary>One solid piece with softly broken edges.</summary>
        Plain,
        /// <summary>A shipping crate: boards nailed to battens, on skids, with steel corners.</summary>
        Crate,
        /// <summary>Two long chests, one on the other, with hinges and hasps.</summary>
        Chests,
        /// <summary>A stack of crates and chests of different sizes, filling the block.</summary>
        Stack,
        /// <summary>A shipping container: corrugated walls, corner castings and a pair of doors.</summary>
        Container,
        /// <summary>A steel cabinet with doors, louvres and a plinth; a tall one is two, one on the other.</summary>
        Cabinet,
        /// <summary>A cast concrete barrier with lifting eyes, and slots under it for a fork-lift.</summary>
        Barrier,
        /// <summary>A raised floor with a metal edge round the top.</summary>
        Deck,
        /// <summary>A wall or building of panels between pillars, with a base and a coping.</summary>
        Panelled,
    }

    /// <summary>Something painted on a block: which picture, where, which way is up, and how big.</summary>
    public struct BlockMark
    {
        public Stencil Picture;
        public Vector3 Point, Normal, Up;
        public Vector2 Size;
        public Color Ink;
    }

    /// <summary>
    /// A board of the crates' sheet (art/surfaces/build_props.py): ten strips two metres long, each
    /// a board 0.18 m wide that runs on without a seam, over a row of eight sawn ends.
    /// </summary>
    public readonly struct Board
    {
        public const int Strips = 10, Ends = 8;
        const float Sheet = 2f, StripHigh = 184f / 2048f * Sheet, EndsFrom = 1848f / 2048f * Sheet, Bleed = 3f / 2048f * Sheet;

        public readonly bool Cut;
        readonly int _strip;
        readonly float _along;

        public static Board None => default;

        /// <param name="along">How far along the strip it is cut from, in metres.</param>
        public Board(int strip, float along)
        {
            Cut = true;
            _strip = strip % Strips;
            _along = along;
        }

        // (The sheet's rows are counted from the top, texture coordinates from the bottom.)
        internal Vector2 Face(float x, float y) =>
            new Vector2(x + _along, Sheet - (_strip + 0.5f) * StripHigh + Mathf.Clamp(y, -1f, 1f) * (StripHigh * 0.5f - Bleed));

        internal Vector2 Edge(float x, float z) =>
            new Vector2(x + _along + 0.37f, Sheet - (_strip + 0.5f) * StripHigh + Mathf.Clamp(z, -0.06f, 0.06f));

        internal Vector2 End(float z, float y) =>
            new Vector2((_strip % Ends + 0.5f) * Sheet / Ends + Mathf.Clamp(z, -0.115f, 0.115f), Sheet - (EndsFrom + Sheet) * 0.5f + Mathf.Clamp(y, -0.092f, 0.092f));
    }

    /// <summary>
    /// Works out the geometry of one block of the level: plain lists, so it can be checked
    /// outside Unity. A block has up to four parts, drawn with a material each: the main surface,
    /// the trim (a second wood, a container's posts, a deck's edge), its metalwork, and the dark
    /// inside that shows through the gaps. Crates, containers and the like are put together piece
    /// by piece in <see cref="PropMesh"/>.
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
        public const int Main = 0, Trim = 1, Metal = 2, Dark = 3, Parts = 4;

        public readonly List<Vector3> Vertices = new List<Vector3>();
        public readonly List<Vector3> Normals = new List<Vector3>();
        public readonly List<Vector4> Tangents = new List<Vector4>();
        public readonly List<Vector2> Uvs = new List<Vector2>();
        /// <summary>Corner indices of the triangles of each part.</summary>
        public readonly List<int>[] Triangles = { new List<int>(), new List<int>(), new List<int>(), new List<int>() };
        /// <summary>What is painted on it: stencils and stripes, laid over it as decals.</summary>
        public readonly List<BlockMark> Marks = new List<BlockMark>();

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
                case BlockShape.Chests:
                case BlockShape.Stack:
                case BlockShape.Container:
                case BlockShape.Cabinet:
                case BlockShape.Barrier:
                    PropMesh.Build(mesh, shape, half, center);
                    break;
                case BlockShape.Deck:
                    mesh.Deck(half);
                    break;
                case BlockShape.Panelled:
                    mesh.Framed(half, beam: Mathf.Clamp(size.y * 0.075f, 0.14f, 0.34f), inset: 0.03f, bay: 4f);
                    break;
                default:
                    mesh.Box(half * -1f, half, Mathf.Min(0.018f, least * 0.08f), Main);
                    break;
            }
            return mesh;
        }

        /// <summary>Panels set back between beams that run along every edge, with posts between on long sides.</summary>
        void Framed(Vector3 half, float beam, float inset, float bay)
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
                    Span(V(sx * x, -y, sz * z), V(sx * (x - b), y, sz * (z - b)), cut);
                }
                for (int sy = -1; sy <= 1; sy += 2)
                {
                    // Rails between them, along each side.
                    Span(V(sx * x, sy * y, -z + b), V(sx * (x - b), sy * (y - b), z - b), cut);
                    Span(V(-x + b, sy * y, sx * z), V(x - b, sy * (y - b), sx * (z - b)), cut);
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
                        if (alongX) Span(V(at - h, -y + b, side * face), V(at + h, y - b, side * back), cut * 0.5f);
                        else Span(V(side * face, -y + b, at - h), V(side * back, y - b, at + h), cut * 0.5f);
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
                Span(V(s * x, top, -z), V(s * (x - edge), top - edge, z), 0.006f);
                Span(V(-x + edge, top, s * z), V(x - edge, top - edge, s * (z - edge)), 0.006f);
            }
        }

        /// <summary>A beam of the trim between two opposite corners, in any order.</summary>
        void Span(Vector3 a, Vector3 b, float cut)
        {
            Vector3 low = V(Mathf.Min(a.x, b.x), Mathf.Min(a.y, b.y), Mathf.Min(a.z, b.z));
            Vector3 high = V(Mathf.Max(a.x, b.x), Mathf.Max(a.y, b.y), Mathf.Max(a.z, b.z));
            Box(low, high, cut, Trim);
        }

        /// <summary>
        /// A box between two corners. <paramref name="cut"/> takes its edges off at a slant, shaded
        /// smoothly from side to side; zero leaves them sharp.
        /// </summary>
        internal void Box(Vector3 low, Vector3 high, float cut, int part) =>
            Slab((low + high) * 0.5f, V(1, 0, 0), V(0, 1, 0), V(0, 0, 1), (high - low) * 0.5f, cut, part, Board.None);

        // The slab being made: where its middle is, which way it lies, and how it is covered.
        Vector3 _middle, _x, _y, _z, _half;
        Board _board;

        /// <summary>A box lying any way: its middle, its own three directions (square to each other), and half its size along each.</summary>
        /// <param name="board">The board of the crates' sheet it is cut from, running along x; or none, to be covered like the level round it.</param>
        internal void Slab(Vector3 middle, Vector3 x, Vector3 y, Vector3 z, Vector3 half, float cut, int part, Board board)
        {
            _middle = middle;
            _x = x;
            _y = y;
            _z = z;
            _half = half;
            _board = board;
            cut = Mathf.Min(cut, Mathf.Min(half.x, Mathf.Min(half.y, half.z)) * 0.45f);

            for (int f = 0; f < 6; f++)
            {
                Vector3 centre = Out[f] * Reach(Out[f], half);
                Vector3 r = Right[f] * (Reach(Right[f], half) - cut), u = Up[f] * (Reach(Up[f], half) - cut);
                int start = Vertices.Count;
                Corner(centre - r - u, Out[f], f);
                Corner(centre - r + u, Out[f], f);
                Corner(centre + r + u, Out[f], f);
                Corner(centre + r - u, Out[f], f);
                Facing(part, start, start + 1, start + 2, Turned(Out[f]));
                Facing(part, start, start + 2, start + 3, Turned(Out[f]));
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
                    Vector3 onA = Out[a] * Reach(Out[a], half) + Out[b] * (Reach(Out[b], half) - cut);
                    Vector3 onB = Out[b] * Reach(Out[b], half) + Out[a] * (Reach(Out[a], half) - cut);
                    int start = Vertices.Count;
                    Corner(onA - end, Out[a], a);
                    Corner(onA + end, Out[a], a);
                    Corner(onB + end, Out[b], a);
                    Corner(onB - end, Out[b], a);
                    Vector3 outward = Turned(Out[a] + Out[b]);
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
                        int yf = sy > 0 ? 0 : 1, zf = sz > 0 ? 2 : 3, xf = sx > 0 ? 4 : 5;
                        int start = Vertices.Count;
                        Corner(V(sx * (half.x - cut), sy * half.y, sz * (half.z - cut)), Out[yf], yf);
                        Corner(V(sx * (half.x - cut), sy * (half.y - cut), sz * half.z), Out[zf], yf);
                        Corner(V(sx * half.x, sy * (half.y - cut), sz * (half.z - cut)), Out[xf], yf);
                        Facing(part, start, start + 1, start + 2, Turned(V(sx, sy, sz)));
                    }
                }
            }
        }

        Vector3 Turned(Vector3 v) => _x * v.x + _y * v.y + _z * v.z;

        /// <summary>One corner of a triangle of the slab: its texture coordinates are read off side <paramref name="f"/>'s plane.</summary>
        void Corner(Vector3 at, Vector3 normal, int f)
        {
            Vector3 across = Right[f], up = Up[f];
            Vector3 point = _middle + Turned(at);
            Vector2 uv;
            if (_board.Cut)
            {
                // A board's grain runs along x on its four long sides; its ends are sawn across.
                across = f < 4 ? V(1, 0, 0) : V(0, 0, 1);
                up = f < 2 ? V(0, 0, 1) : V(0, 1, 0);
                uv = f < 2 ? _board.Edge(at.x, at.z) : f < 4 ? _board.Face(at.x, at.y / _half.y) : _board.End(at.z, at.y);
            }
            else
            {
                Vector3 inLevel = point + _origin;
                uv = new Vector2(Dot(inLevel, Turned(across)), Dot(inLevel, Turned(up)));
            }

            // The direction the texture runs in, kept square to the normal. Along the slanted
            // edges the normal can lie in it; there the side's own outward direction stands in.
            Vector3 tangent = across - normal * Dot(across, normal);
            if (Dot(tangent, tangent) < 0.01f) tangent = Out[f] * -Dot(across, normal);
            float hand = Dot(Cross(normal, tangent), up);
            if (Mathf.Abs(hand) < 0.01f) hand = Dot(Cross(Out[f], across), up);
            // (Turned the other way about, a slab is its own mirror image.)
            if (Dot(Cross(_x, _y), _z) < 0f) hand = -hand;
            Add(point, Turned(normal), Turned(tangent), hand, uv);
        }

        /// <summary>One vertex, with all it needs. <paramref name="hand"/> says which side of the normal and tangent the texture's up is on.</summary>
        internal int Add(Vector3 point, Vector3 normal, Vector3 tangent, float hand, Vector2 uv)
        {
            Vertices.Add(point);
            Normals.Add(normal);
            Uvs.Add(uv);
            Tangents.Add(new Vector4(tangent.x, tangent.y, tangent.z, hand < 0f ? -1f : 1f));
            return Vertices.Count - 1;
        }

        /// <summary>Texture coordinates for a point of a flat side: metres of the level, along two directions.</summary>
        internal Vector2 InLevel(Vector3 point, Vector3 across, Vector3 up) => new Vector2(Dot(point + _origin, across), Dot(point + _origin, up));

        /// <summary>Adds a triangle, wound so that it is seen from outside.</summary>
        internal void Facing(int part, int a, int b, int c, Vector3 outward)
        {
            Vector3 normal = Cross(Vertices[b] - Vertices[a], Vertices[c] - Vertices[a]);
            List<int> triangles = Triangles[part];
            triangles.Add(a);
            triangles.Add(Dot(normal, outward) >= 0f ? b : c);
            triangles.Add(Dot(normal, outward) >= 0f ? c : b);
        }

        /// <summary>
        /// Where a straight line first meets the block as it is drawn, which is up to a few
        /// centimetres inside the box it collides as: how far along, which way the surface faces
        /// there, which way its texture (a board's grain) runs, and which part it is. The line is in the block's own frame, centred on zero.
        /// </summary>
        public bool Meets(Vector3 from, Vector3 along, float reach, out float distance, out Vector3 normal, out Vector3 grain, out int part)
        {
            distance = reach;
            normal = V(0, 1, 0);
            grain = V(1, 0, 0);
            part = -1;
            Vector3 to = from + along * reach;
            foreach (Piece piece in Pieces)
            {
                if (!piece.Touches(from, to)) continue;
                List<int> triangles = Triangles[piece.Part];
                for (int i = piece.From; i < piece.To; i += 3)
                {
                    Vector3 a = Vertices[triangles[i]], ab = Vertices[triangles[i + 1]] - a, ac = Vertices[triangles[i + 2]] - a;
                    Vector3 face = Cross(ab, ac);
                    float into = Dot(face, along);
                    if (into >= -1e-12f) continue;                       // from behind, or along it
                    Vector3 off = from - a;
                    float t = -Dot(face, off) / into;
                    if (t < 0f || t >= distance) continue;
                    Vector3 q = Cross(along, off);
                    float u = -Dot(ac, q) / into, v = Dot(ab, q) / into;
                    if (u < 0f || v < 0f || u + v > 1f) continue;
                    distance = t;
                    normal = face * (1f / Mathf.Sqrt(Dot(face, face)));
                    Vector4 runs = Tangents[triangles[i]];
                    grain = V(runs.x, runs.y, runs.z);
                    part = piece.Part;
                }
            }
            return part >= 0;
        }

        /// <summary>A run of a part's triangles that lie near each other, and the box round them, so that a look at one place need not go through them all.</summary>
        internal struct Piece
        {
            public int Part, From, To;
            public Vector3 Low, High;

            /// <summary>Whether the box between two points meets this one.</summary>
            public bool Touches(Vector3 a, Vector3 b) =>
                Mathf.Min(a.x, b.x) <= High.x && Mathf.Max(a.x, b.x) >= Low.x && Mathf.Min(a.y, b.y) <= High.y && Mathf.Max(a.y, b.y) >= Low.y
                && Mathf.Min(a.z, b.z) <= High.z && Mathf.Max(a.z, b.z) >= Low.z;
        }

        List<Piece> _pieces;

        /// <summary>The block in pieces of a few dozen triangles; they were made side by side, so each is small.</summary>
        internal List<Piece> Pieces
        {
            get
            {
                if (_pieces != null) return _pieces;
                const int run = 44 * 3;
                _pieces = new List<Piece>();
                for (int part = 0; part < Parts; part++)
                {
                    List<int> triangles = Triangles[part];
                    for (int from = 0; from < triangles.Count; from += run)
                    {
                        var piece = new Piece { Part = part, From = from, To = Mathf.Min(from + run, triangles.Count), Low = Vertices[triangles[from]], High = Vertices[triangles[from]] };
                        for (int i = from; i < piece.To; i++)
                        {
                            Vector3 v = Vertices[triangles[i]];
                            piece.Low = V(Mathf.Min(piece.Low.x, v.x), Mathf.Min(piece.Low.y, v.y), Mathf.Min(piece.Low.z, v.z));
                            piece.High = V(Mathf.Max(piece.High.x, v.x), Mathf.Max(piece.High.y, v.y), Mathf.Max(piece.High.z, v.z));
                        }
                        _pieces.Add(piece);
                    }
                }
                return _pieces;
            }
        }

        /// <summary>
        /// The parts of the block that lie under a decal, cut to its edges. What is dark inside is left out.
        /// </summary>
        public void Cut(in DecalFrame frame, DecalShape into)
        {
            float reach = frame.Reach;
            Vector3 span = V(reach, reach, reach);
            foreach (Piece piece in Pieces)
            {
                if (piece.Part != Dark && piece.Touches(frame.Point - span, frame.Point + span))
                    DecalCutter.Cut(Vertices, Normals, Triangles[piece.Part], piece.From, piece.To, frame, into);
            }
        }

        static Vector3 V(float x, float y, float z) => new Vector3(x, y, z);
        internal static float Dot(Vector3 a, Vector3 b) => a.x * b.x + a.y * b.y + a.z * b.z;
        static float Reach(Vector3 axis, Vector3 half) => Mathf.Abs(axis.x) * half.x + Mathf.Abs(axis.y) * half.y + Mathf.Abs(axis.z) * half.z;
        static Vector3 Absolute(Vector3 v) => V(Mathf.Abs(v.x), Mathf.Abs(v.y), Mathf.Abs(v.z));
        internal static Vector3 Cross(Vector3 a, Vector3 b) => V(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x);
    }
}
