using System.Collections.Generic;
using UnityEngine;

namespace Recoil.Client.Visuals
{
    /// <summary>
    /// Puts together the things that stand about the levels, piece by piece, to fill a box of any
    /// size: crates of separate boards nailed to battens, with steel corners and rope handles;
    /// long chests with hinges and hasps; containers with corrugated walls, corner castings and
    /// doors with their lock rods; steel cabinets; cast barriers.
    ///
    /// What a player walks into and shoots at is the plain box. So everything here stays inside
    /// it, its outermost pieces flush with the box's sides and the rest no more than a few
    /// centimetres behind. The same place always gets the same crate.
    /// </summary>
    static class PropMesh
    {
        // How deep a crate's boards lie behind its battens, and how thick both are.
        const float Batten = 0.024f, Plank = 0.022f;
        // The steel on the outside of a crate: plates, and the heads of what holds them on.
        const float Plate = 0.003f, Head = 0.003f;

        /// <summary>One thing being built: the mesh, the dice for this place, and a frame to build in.</summary>
        sealed class Bench
        {
            public BlockMesh Mesh;
            uint _dice;

            public Bench(BlockMesh mesh, Vector3 place)
            {
                Mesh = mesh;
                unchecked
                {
                    _dice = (uint)(Mathf.RoundToInt(place.x * 10f) * 73856093 ^ Mathf.RoundToInt(place.y * 10f) * 19349663 ^ Mathf.RoundToInt(place.z * 10f) * 83492791) | 1u;
                }
                for (int i = 0; i < 4; i++) Roll();
            }

            /// <summary>0 to 1, the same every time for the same place.</summary>
            public float Roll()
            {
                _dice ^= _dice << 13;
                _dice ^= _dice >> 17;
                _dice ^= _dice << 5;
                return (_dice & 0xffffff) / 16777216f;
            }

            public float Roll(float from, float to) => from + (to - from) * Roll();
            public int Pick(int count) => (int)(Roll() * count) % count;
            public Board Board() => new Board(Pick(Visuals.Board.Strips), Roll(0f, 2f));
        }

        /// <summary>One side of a box: its middle, which way is across, up and out, and half its width and height.</summary>
        struct Side
        {
            public Vector3 Middle, Across, Up, Out;
            public float HalfWide, HalfHigh;

            /// <summary>A point of the side: so far across and up from the middle, so far behind its face.</summary>
            public Vector3 At(float x, float y, float behind) => Middle + Across * x + Up * y - Out * behind;
        }

        public static void Build(BlockMesh mesh, BlockShape shape, Vector3 half, Vector3 place)
        {
            var bench = new Bench(mesh, place);
            // Nothing here can be made that small: a plain block it is.
            float least = Mathf.Min(half.x, Mathf.Min(half.y, half.z));
            if (least < 0.19f || (least < 0.26f && shape != BlockShape.Barrier))
            {
                mesh.Box(half * -1f, half, 0.012f, BlockMesh.Main);
                return;
            }
            switch (shape)
            {
                case BlockShape.Crate: Crate(bench, half * -1f, half, BlockMesh.Main); break;
                case BlockShape.Chests: Chests(bench, half * -1f, half); break;
                case BlockShape.Stack: Stack(bench, half); break;
                case BlockShape.Container: Container(bench, half); break;
                case BlockShape.Cabinet: Cabinets(bench, half); break;
                case BlockShape.Barrier: Barrier(bench, half); break;
            }
        }

        // ------------------------------------------------------------------ pieces

        /// <summary>The four upright sides of a box: +x, -x, +z, -z.</summary>
        static Side[] Sides(Vector3 low, Vector3 high)
        {
            Vector3 m = (low + high) * 0.5f, h = (high - low) * 0.5f;
            return new[]
            {
                new Side { Middle = V(high.x, m.y, m.z), Out = V(1, 0, 0), Across = V(0, 0, 1), Up = V(0, 1, 0), HalfWide = h.z, HalfHigh = h.y },
                new Side { Middle = V(low.x, m.y, m.z), Out = V(-1, 0, 0), Across = V(0, 0, -1), Up = V(0, 1, 0), HalfWide = h.z, HalfHigh = h.y },
                new Side { Middle = V(m.x, m.y, high.z), Out = V(0, 0, 1), Across = V(-1, 0, 0), Up = V(0, 1, 0), HalfWide = h.x, HalfHigh = h.y },
                new Side { Middle = V(m.x, m.y, low.z), Out = V(0, 0, -1), Across = V(1, 0, 0), Up = V(0, 1, 0), HalfWide = h.x, HalfHigh = h.y },
            };
        }

        /// <summary>A board on a side: its middle, how long and wide, how deep its face lies and how thick it is, and how far it is turned (degrees).</summary>
        static void Plank_(Bench b, in Side side, float x, float y, float halfLong, float halfWide, float behind, float thick, float turned, int part, Board board, float cut = 0.0035f)
        {
            float r = turned * Mathf.Deg2Rad, c = Mathf.Cos(r), s = Mathf.Sin(r);
            Vector3 along = side.Across * c + side.Up * s, up = side.Up * c - side.Across * s;
            b.Mesh.Slab(side.At(x, y, behind + thick * 0.5f), along, up, side.Out, V(halfLong, halfWide, thick * 0.5f), cut, part, board);
        }

        /// <summary>A plate on a side: the same, of sheet metal.</summary>
        static void Plate_(Bench b, in Side side, float x, float y, float halfWide, float halfHigh, float behind, float thick, int part = BlockMesh.Metal, float cut = 0.0012f) =>
            b.Mesh.Slab(side.At(x, y, behind + thick * 0.5f), side.Across, side.Up, side.Out, V(halfWide, halfHigh, thick * 0.5f), cut, part, Board.None);

        /// <summary>A bolt's or a nail's head: a low cone with a flat top, or just the disc when it has no height.</summary>
        static void Head_(Bench b, Vector3 at, Vector3 across, Vector3 up, Vector3 outward, float radius, float high, int sides, int part = BlockMesh.Metal)
        {
            BlockMesh mesh = b.Mesh;
            Vector3 top = at + outward * high;
            float inner = high > 0f ? radius * 0.72f : radius;
            int start = mesh.Vertices.Count;
            for (int i = 0; i < sides; i++)
            {
                float a = i * 2f * Mathf.PI / sides;
                Vector3 p = top + (across * Mathf.Cos(a) + up * Mathf.Sin(a)) * inner;
                mesh.Add(p, outward, across, Hand(outward, across, up), mesh.InLevel(p, across, up));
            }
            for (int i = 2; i < sides; i++) mesh.Facing(part, start, start + i - 1, start + i, outward);
            if (high <= 0f) return;
            for (int i = 0; i < sides; i++)
            {
                float a = i * 2f * Mathf.PI / sides, c = (i + 1) * 2f * Mathf.PI / sides;
                Vector3 d0 = across * Mathf.Cos(a) + up * Mathf.Sin(a), d1 = across * Mathf.Cos(c) + up * Mathf.Sin(c);
                Vector3 n = Unit((d0 + d1) * 0.5f + outward * 0.35f), t = Unit(d1 - d0);
                Quad(mesh, part, at + d0 * radius, at + d1 * radius, top + d1 * inner, top + d0 * inner, n, t);
            }
        }

        /// <summary>A flat four-sided piece; its texture runs along <paramref name="t"/>.</summary>
        static void Quad(BlockMesh mesh, int part, Vector3 a, Vector3 b, Vector3 c, Vector3 d, Vector3 n, Vector3 t)
        {
            t = Unit(t - n * Dot(t, n));
            Vector3 up = BlockMesh.Cross(n, t);
            int start = mesh.Add(a, n, t, 1f, mesh.InLevel(a, t, up));
            mesh.Add(b, n, t, 1f, mesh.InLevel(b, t, up));
            mesh.Add(c, n, t, 1f, mesh.InLevel(c, t, up));
            mesh.Add(d, n, t, 1f, mesh.InLevel(d, t, up));
            mesh.Facing(part, start, start + 1, start + 2, n);
            mesh.Facing(part, start, start + 2, start + 3, n);
        }

        /// <summary>A round bar through a line of points, open at the ends.</summary>
        static void Bar(Bench b, Vector3[] path, float radius, int sides, int part, Board board)
        {
            BlockMesh mesh = b.Mesh;
            Vector3 first = Unit(path[1] - path[0]);
            Vector3 side = Unit(BlockMesh.Cross(first, Mathf.Abs(first.y) < 0.9f ? V(0, 1, 0) : V(1, 0, 0)));
            int start = mesh.Vertices.Count;
            float along = 0f;
            for (int i = 0; i < path.Length; i++)
            {
                Vector3 to = Unit(path[Mathf.Min(i + 1, path.Length - 1)] - path[Mathf.Max(i - 1, 0)]);
                side = Unit(side - to * Dot(side, to));
                Vector3 other = BlockMesh.Cross(to, side);
                if (i > 0) along += Length(path[i] - path[i - 1]);
                for (int k = 0; k <= sides; k++)
                {
                    float a = k * 2f * Mathf.PI / sides;
                    Vector3 n = side * Mathf.Cos(a) + other * Mathf.Sin(a);
                    Vector2 uv = board.Cut ? board.Face(along, k * 2f / sides - 1f) : new Vector2(along, k * radius * 2f * Mathf.PI / sides);
                    mesh.Add(path[i] + n * radius, n, to, Hand(n, to, BlockMesh.Cross(to, n) * -1f), uv);
                }
            }
            for (int i = 0; i + 1 < path.Length; i++)
            {
                for (int k = 0; k < sides; k++)
                {
                    int p = start + i * (sides + 1) + k, q = p + sides + 1;
                    Vector3 n = mesh.Normals[p] + mesh.Normals[q + 1];
                    mesh.Facing(part, p, q, q + 1, n);
                    mesh.Facing(part, p, q + 1, p + 1, n);
                }
            }
        }

        /// <summary>A sheet pressed into ribs that run up it: flat, in, flat, out, all the way across a side.</summary>
        static void Ribbed(Bench b, in Side side, float left, float right, float bottom, float top, float behind, float deep, float pitch, int part, bool lying = false)
        {
            // Lying down, the ribs run across: the side is read turned a quarter round.
            Vector3 across = lying ? side.Up : side.Across, up = lying ? side.Across : side.Up;
            float from = lying ? bottom : left, to = lying ? top : right, low = lying ? left : bottom, high = lying ? right : top;
            int ribs = Mathf.Max(1, Mathf.RoundToInt((to - from) / pitch));
            float step = (to - from) / ribs;
            var xs = new List<float> { from };
            var zs = new List<float> { 0f };
            for (int i = 0; i < ribs; i++)
            {
                float x = from + i * step;
                xs.Add(x + step * 0.17f); zs.Add(0f);
                xs.Add(x + step * 0.36f); zs.Add(deep);
                xs.Add(x + step * 0.64f); zs.Add(deep);
                xs.Add(x + step * 0.83f); zs.Add(0f);
            }
            xs.Add(to);
            zs.Add(0f);
            Vector3 origin = side.Middle - side.Out * behind;
            for (int i = 0; i + 1 < xs.Count; i++)
            {
                Vector3 p = origin + across * xs[i] - side.Out * zs[i], q = origin + across * xs[i + 1] - side.Out * zs[i + 1];
                Vector3 n = Unit(side.Out * (xs[i + 1] - xs[i]) + across * (zs[i + 1] - zs[i]));
                // The paint runs down the ribs whichever way they lie.
                Quad(b.Mesh, part, p + up * low, q + up * low, q + up * high, p + up * high, n, lying ? up : across);
            }
        }

        static void Paint(Bench b, Stencil picture, Vector3 at, in Side side, float wide, float high, Color ink, float turned = 0f)
        {
            float r = turned * Mathf.Deg2Rad;
            b.Mesh.Marks.Add(new BlockMark
            {
                Picture = picture, Point = at, Normal = side.Out, Up = side.Up * Mathf.Cos(r) - side.Across * Mathf.Sin(r), Size = new Vector2(wide, high), Ink = ink,
            });
        }

        // ------------------------------------------------------------------ crates

        static readonly Color Black = new Color(0.035f, 0.033f, 0.03f, 0.86f), White = new Color(0.78f, 0.76f, 0.7f, 0.88f), Yellow = new Color(0.82f, 0.62f, 0.12f, 0.92f);

        /// <summary>One crate between two corners.</summary>
        static void Crate(Bench b, Vector3 low, Vector3 high, int wood)
        {
            BlockMesh mesh = b.Mesh;
            Vector3 size = high - low;
            float outer = Plate + Head, inner = outer + Batten;
            float skid = size.y > 0.55f ? Mathf.Clamp(size.y * 0.085f, 0.07f, 0.1f) : 0f;
            float wide = Mathf.Clamp(Mathf.Min(size.x, size.z) * 0.075f, 0.075f, 0.105f);
            float lid = Plank + 0.004f;
            float bottom = low.y + skid, top = high.y - outer;

            // Dark inside, for the gaps between the boards to look into.
            float shell = inner + Plank + 0.012f;
            mesh.Box(V(low.x + shell, bottom + 0.012f, low.z + shell), V(high.x - shell, top - lid - 0.006f, high.z - shell), 0f, BlockMesh.Dark);

            // Skids under it, across the short way, so a fork-lift can get its forks in.
            bool longX = size.x >= size.z;
            if (skid > 0f)
            {
                float run = (longX ? size.x : size.z) * 0.5f, reach = (longX ? size.z : size.x) * 0.5f - outer;
                Vector3 m = (low + high) * 0.5f;
                int count = run > 0.9f ? 3 : 2;
                for (int i = 0; i < count; i++)
                {
                    float at = Mathf.Lerp(-run + 0.09f, run - 0.09f, i / (count - 1f));
                    Vector3 c = longX ? V(m.x + at, low.y + skid * 0.5f, m.z) : V(m.x, low.y + skid * 0.5f, m.z + at);
                    mesh.Slab(c, longX ? V(0, 0, 1) : V(1, 0, 0), V(0, 1, 0), longX ? V(-1, 0, 0) : V(0, 0, 1), V(reach, skid * 0.5f, 0.05f), 0.005f, wood, b.Board());
                }
            }

            // The lid: boards along the long way, lying on the battens' tops.
            {
                float run = (longX ? size.x : size.z) * 0.5f - outer, reach = (longX ? size.z : size.x) - outer * 2f;
                int count = Mathf.Max(2, Mathf.RoundToInt(reach / 0.165f));
                float each = reach / count;
                Vector3 m = (low + high) * 0.5f;
                for (int i = 0; i < count; i++)
                {
                    float at = -reach * 0.5f + each * (i + 0.5f), drop = b.Roll(0f, 0.0018f);
                    Vector3 c = V(m.x, top - drop - Plank * 0.5f, m.z) + (longX ? V(0, 0, at) : V(at, 0, 0));
                    // Long lids are of two lengths, butted over a batten.
                    float cutAt = run > 1.3f ? b.Roll(-0.25f, 0.25f) * run : 2f * run;
                    if (cutAt > run) Lay(c, 0f, run);
                    else
                    {
                        Lay(c, (-run + cutAt) * 0.5f, (cutAt + run) * 0.5f - 0.0015f);
                        Lay(c, (run + cutAt) * 0.5f, (run - cutAt) * 0.5f - 0.0015f);
                    }
                    void Lay(Vector3 centre, float shift, float halfLong) =>
                        mesh.Slab(centre + (longX ? V(shift, 0, 0) : V(0, 0, shift)), longX ? V(1, 0, 0) : V(0, 0, -1), longX ? V(0, 0, -1) : V(-1, 0, 0), V(0, 1, 0),
                            V(halfLong, each * 0.5f - 0.002f, Plank * 0.5f), 0.0035f, wood, b.Board());
                    foreach (float end in new[] { -run + wide * 0.5f, run - wide * 0.5f })
                        foreach (float off in new[] { -0.3f, 0.3f })
                            Head_(b, V(m.x, top - drop + 0.0004f, m.z) + (longX ? V(end, 0, at + off * each) : V(at + off * each, 0, end)), V(1, 0, 0), V(0, 0, 1), V(0, 1, 0), 0.0045f, 0f, 6);
                }
            }

            int braced = b.Pick(3), handles = b.Pick(4);
            Side[] sides = Sides(low, high);
            for (int f = 0; f < 4; f++)
            {
                Side side = sides[f];
                bool lengthwise = f >= 2 == longX;
                // From the skids to under the lid.
                float floor = bottom - (low.y + high.y) * 0.5f, roof = top - lid - (low.y + high.y) * 0.5f;
                float half = side.HalfWide - outer, tall = roof - floor;

                // The boards behind.
                int rows = Mathf.Max(2, Mathf.RoundToInt(tall / 0.155f));
                float each = tall / rows;
                for (int i = 0; i < rows; i++)
                    Plank_(b, side, b.Roll(-0.002f, 0.002f), floor + each * (i + 0.5f), half - inner + outer, each * 0.5f - b.Roll(0.0022f, 0.0045f), inner + b.Roll(0f, 0.003f), Plank,
                        b.Roll(-0.12f, 0.12f), wood, b.Board());

                // Battens: one at each end (on the long sides they cover the ends of the others), and between.
                int bays = Mathf.Max(1, Mathf.RoundToInt(half * 2f / 1.25f));
                float reach = f < 2 ? half - Batten : half;
                for (int i = 0; i <= bays; i++)
                {
                    float x = i == 0 ? -reach + wide * 0.5f : i == bays ? reach - wide * 0.5f : -half + half * 2f * i / bays;
                    Plank_(b, side, x, (floor + roof) * 0.5f, tall * 0.5f, wide * 0.5f, outer, Batten, 90f, wood, b.Board(), 0.005f);
                    for (int k = 0; k < rows; k++)
                        foreach (float off in new[] { -0.22f, 0.22f })
                            Head_(b, side.At(x + wide * off * (k % 2 == 0 ? 1f : -1f), floor + each * (k + 0.5f + off), outer - 0.0004f), side.Across, side.Up, side.Out, 0.0045f, 0f, 6);
                }
                // Rails along the bottom and top, between the uprights, and on some sides a brace corner to corner.
                for (int i = 0; i < bays; i++)
                {
                    float x0 = i == 0 ? -reach + wide : -half + half * 2f * i / bays + wide * 0.5f, x1 = i == bays - 1 ? reach - wide : -half + half * 2f * (i + 1) / bays - wide * 0.5f;
                    float x = (x0 + x1) * 0.5f, span = (x1 - x0) * 0.5f - 0.001f;
                    Plank_(b, side, x, floor + wide * 0.5f, span, wide * 0.5f, outer + 0.001f, Batten - 0.001f, 0f, wood, b.Board(), 0.005f);
                    Plank_(b, side, x, roof - wide * 0.5f, span, wide * 0.5f, outer + 0.001f, Batten - 0.001f, 0f, wood, b.Board(), 0.005f);
                    float w = span * 2f, h = tall - wide * 2f;
                    if (braced == (lengthwise ? 0 : 1) && h > 0.3f && w > h * 0.8f && w < h * 2.6f)
                    {
                        // Its corners just reach the frame.
                        float angle = Mathf.Atan2(h, w), brace = wide * 0.42f;
                        for (int k = 0; k < 6; k++) angle = Mathf.Atan2(h - 2f * brace * Mathf.Cos(angle), w - 2f * brace * Mathf.Sin(angle));
                        float length = (w - 2f * brace * Mathf.Sin(angle)) / Mathf.Cos(angle);
                        Plank_(b, side, x, (floor + roof) * 0.5f, length * 0.5f, brace, outer + 0.003f, Batten - 0.004f, angle * Mathf.Rad2Deg * (i % 2 == 0 ? 1f : -1f), wood, b.Board(), 0.005f);
                    }
                }

                // Steel on the corners, bolted through.
                float plate = Mathf.Min(wide * 1.35f, tall * 0.3f);
                foreach (float sx in new[] { -1f, 1f })
                {
                    foreach (float y in new[] { floor + plate * 0.62f, roof - plate * 0.62f })
                    {
                        Plate_(b, side, sx * (half - plate * 0.5f), y, plate * 0.5f, plate * 0.62f, Head, Plate);
                        foreach (float dy in new[] { -0.32f, 0.32f })
                            Head_(b, side.At(sx * (half - plate * 0.55f), y + dy * plate, Head), side.Across, side.Up, side.Out, 0.0095f, Head, 6);
                    }
                }

                // Rope to lift it by, on the short sides.
                if (!lengthwise && handles > 0 && tall > 0.42f && side.HalfWide > 0.3f)
                {
                    float y = floor + tall * 0.62f, sag = 0.085f, grip = Mathf.Min(0.14f, side.HalfWide * 0.4f);
                    var path = new Vector3[11];
                    for (int i = 0; i < path.Length; i++)
                    {
                        float t = i / 5f - 1f;
                        path[i] = side.At(t * grip, y - sag * (1f - t * t * t * t), outer + 0.012f);
                    }
                    Bar(b, path, 0.0105f, 7, wood, new Board(4, b.Roll(0f, 2f)));
                    foreach (float sx in new[] { -1f, 1f })
                    {
                        Plank_(b, side, sx * grip, y + 0.012f, 0.036f, 0.028f, outer + 0.004f, Batten - 0.004f, 90f, wood, b.Board(), 0.004f);
                        Head_(b, side.At(sx * grip, y + 0.03f, outer + 0.004f), side.Across, side.Up, side.Out, 0.008f, 0.003f, 6);
                    }
                }

                // What is stencilled on it.
                float clear = tall - wide * 2f, bay = half * 2f / bays - wide;
                if (clear < 0.25f || bay < 0.4f) continue;
                Color ink = wood == BlockMesh.Trim ? b.Roll() < 0.6f ? Yellow : White : Black;
                float middle = (floor + roof) * 0.5f, x2 = bays % 2 == 0 ? -half * (bays - 1f) / bays : 0f;
                if (lengthwise)
                {
                    float mark = Mathf.Min(clear * 0.52f, bay * 0.42f);
                    Stencil word = b.Pick(3) switch { 0 => Stencil.Ammunition, 1 => Stencil.Recoil, _ => Stencil.Studio };
                    Paint(b, word, side.At(x2, middle + clear * 0.10f, inner), side, mark * 2f, mark, ink, b.Roll(-2f, 2f));
                    Paint(b, Stencil.Serial, side.At(x2, middle - clear * 0.31f, inner), side, mark * 1.2f, mark * 0.3f, ink, b.Roll(-2f, 2f));
                }
                else
                {
                    float mark = Mathf.Min(clear * 0.36f, 0.24f);
                    if (handles == 0 || tall <= 0.42f) Paint(b, b.Roll() < 0.5f ? Stencil.ThisWayUp : Stencil.Fragile, side.At(x2, middle, inner), side, mark, mark, ink, b.Roll(-3f, 3f));
                    else Paint(b, b.Roll() < 0.5f ? Stencil.KeepDry : Stencil.ThisWayUp, side.At(x2 + bay * 0.28f, middle - clear * 0.18f, inner), side, mark * 0.8f, mark * 0.8f, ink, b.Roll(-3f, 3f));
                }
            }
        }

        /// <summary>Long chests one on another: painted boards, a lid that hinges at the back and hasps at the front.</summary>
        static void Chests(Bench b, Vector3 low, Vector3 high)
        {
            int count = Mathf.Max(1, Mathf.RoundToInt((high.y - low.y) / 0.55f));
            float each = (high.y - low.y) / count;
            for (int i = 0; i < count; i++)
            {
                bool last = i == count - 1;
                // The ones on top are set down by hand: never quite square on the one below.
                float slip = i == 0 ? 0f : 0.012f;
                Vector3 from = V(low.x + b.Roll(0f, slip), low.y + each * i, low.z + b.Roll(0f, slip)), to = V(high.x - b.Roll(0f, slip), low.y + each * (i + 1), high.z - b.Roll(0f, slip));
                Chest(b, from, to, b.Roll() < 0.75f ? BlockMesh.Trim : BlockMesh.Main, last);
            }
        }

        static void Chest(Bench b, Vector3 low, Vector3 high, int wood, bool open)
        {
            BlockMesh mesh = b.Mesh;
            Vector3 size = high - low, m = (low + high) * 0.5f;
            float outer = 0.011f, foot = 0.028f;
            bool longX = size.x >= size.z;
            float lidHigh = Mathf.Min(0.11f, size.y * 0.24f), bottom = low.y + foot, top = high.y, split = top - lidHigh;
            float shell = outer + Plank * 0.8f;
            mesh.Box(V(low.x + shell, bottom + 0.004f, low.z + shell), V(high.x - shell, top - 0.02f, high.z - shell), 0f, BlockMesh.Dark);

            // Feet: two battens underneath, the outermost thing on it.
            float run = (longX ? size.x : size.z) * 0.5f, reach = (longX ? size.z : size.x) * 0.5f;
            foreach (float s in new[] { -1f, 1f })
            {
                Vector3 c = V(m.x, low.y + foot * 0.5f, m.z) + (longX ? V(s * run * 0.68f, 0, 0) : V(0, 0, s * run * 0.68f));
                mesh.Slab(c, longX ? V(0, 0, 1) : V(1, 0, 0), V(0, 1, 0), longX ? V(-1, 0, 0) : V(0, 0, 1), V(reach, foot * 0.5f, 0.045f), 0.004f, wood, b.Board());
            }

            Side[] sides = Sides(low, high);
            float middle = (low.y + high.y) * 0.5f;
            int front = b.Pick(2);
            for (int f = 0; f < 4; f++)
            {
                Side side = sides[f];
                bool lengthwise = f >= 2 == longX;
                float half = side.HalfWide - outer - (f < 2 ? Plank : 0f);
                // The body's boards, a dark line, and the lid's edge.
                float floor = bottom - middle, line = split - middle;
                int rows = Mathf.Max(1, Mathf.RoundToInt((line - floor) / 0.17f));
                float each = (line - floor) / rows;
                for (int i = 0; i < rows; i++)
                    Plank_(b, side, 0f, floor + each * (i + 0.5f), half, each * 0.5f - 0.0012f, outer + b.Roll(0f, 0.001f), Plank, 0f, wood, b.Board());
                Plank_(b, side, 0f, line + lidHigh * 0.5f + 0.003f, half, lidHigh * 0.5f - 0.003f, outer - 0.003f, Plank, 0f, wood, b.Board());

                // Steel straps round the corners.
                foreach (float sx in new[] { -1f, 1f })
                {
                    float edge = side.HalfWide - outer;
                    foreach (float y in new[] { floor + 0.05f, line - 0.05f })
                    {
                        Plate_(b, side, sx * (edge - 0.045f), y, 0.047f, 0.019f, outer - 0.0022f, 0.0022f);
                        Head_(b, side.At(sx * (edge - 0.07f), y, outer - 0.0022f), side.Across, side.Up, side.Out, 0.0065f, 0.002f, 6);
                        Head_(b, side.At(sx * (edge - 0.022f), y, outer - 0.0022f), side.Across, side.Up, side.Out, 0.0065f, 0.002f, 6);
                    }
                }
                if (lengthwise)
                {
                    int catches = side.HalfWide > 0.8f ? 3 : 2;
                    for (int i = 0; i < catches; i++)
                    {
                        float x = Mathf.Lerp(-side.HalfWide * 0.62f, side.HalfWide * 0.62f, i / (catches - 1f));
                        if (f % 2 == front)
                        {
                            // A hasp: its strap down over the staple, and the pin through it.
                            Plate_(b, side, x, line + 0.032f, 0.024f, 0.026f, outer - 0.0058f, 0.0028f);
                            Plate_(b, side, x, line - 0.022f, 0.017f, 0.044f, outer - 0.0075f, 0.0026f);
                            Plate_(b, side, x, line - 0.036f, 0.027f, 0.030f, outer - 0.0024f, 0.0024f);
                            Bar(b, new[] { side.At(x - 0.013f, line - 0.036f, outer - 0.0055f), side.At(x + 0.013f, line - 0.036f, outer - 0.0055f) }, 0.0042f, 6, BlockMesh.Metal, Board.None);
                        }
                        else
                        {
                            Plate_(b, side, x, line + 0.028f, 0.034f, 0.021f, outer - 0.0052f, 0.0022f);
                            Plate_(b, side, x, line - 0.026f, 0.034f, 0.021f, outer - 0.0022f, 0.0022f);
                            Bar(b, new[] { side.At(x - 0.034f, line, outer - 0.0045f), side.At(x + 0.034f, line, outer - 0.0045f) }, 0.0055f, 7, BlockMesh.Metal, Board.None);
                        }
                    }
                    float clear = line - floor;
                    if (clear > 0.2f)
                    {
                        Color ink = wood == BlockMesh.Trim ? Yellow : Black;
                        float mark = Mathf.Min(clear * 0.55f, 0.24f);
                        Paint(b, b.Roll() < 0.6f ? Stencil.Ammunition : Stencil.Explosives, side.At(-side.HalfWide * 0.28f, floor + clear * 0.46f, outer), side, mark * 2f, mark, ink);
                        Paint(b, Stencil.Serial, side.At(side.HalfWide * 0.42f, floor + clear * 0.46f, outer), side, mark * 1.3f, mark * 0.325f, ink);
                    }
                }
                else
                {
                    // A rope through two cleats.
                    float y = floor + (line - floor) * 0.66f, grip = Mathf.Min(0.12f, side.HalfWide * 0.4f);
                    var path = new Vector3[9];
                    for (int i = 0; i < path.Length; i++)
                    {
                        float t = i / 4f - 1f;
                        path[i] = side.At(t * grip, y - 0.07f * (1f - t * t * t * t), outer - 0.0035f);
                    }
                    Bar(b, path, 0.0072f, 7, BlockMesh.Main, new Board(4, b.Roll(0f, 2f)));
                    foreach (float sx in new[] { -1f, 1f }) Plate_(b, side, sx * grip, y + 0.008f, 0.02f, 0.026f, 0f, outer, wood, 0.003f);
                }
            }

            // The lid's own boards.
            float lidRun = run - outer + 0.003f, lidReach = (reach - outer + 0.003f) * 2f;
            int boards = Mathf.Max(2, Mathf.RoundToInt(lidReach / 0.17f));
            float broad = lidReach / boards;
            for (int i = 0; i < boards; i++)
            {
                float at = -lidReach * 0.5f + broad * (i + 0.5f);
                mesh.Slab(V(m.x, top - Plank * 0.5f, m.z) + (longX ? V(0, 0, at) : V(at, 0, 0)), longX ? V(1, 0, 0) : V(0, 0, -1), longX ? V(0, 0, -1) : V(-1, 0, 0), V(0, 1, 0),
                    V(lidRun, broad * 0.5f - 0.0012f, Plank * 0.5f), 0.003f, wood, b.Board());
            }
        }

        /// <summary>Crates and chests of different sizes, stacked to fill the block and strapped down by their own weight.</summary>
        static void Stack(Bench b, Vector3 half)
        {
            // Two layers, the lower one of the bigger crates; each layer split its own way, so the joints do not line up.
            float height = half.y * 2f;
            int layers = Mathf.Max(1, Mathf.RoundToInt(height / 1.0f));
            float y = -half.y;
            for (int layer = 0; layer < layers; layer++)
            {
                float tall = layer == layers - 1 ? half.y - y : height / layers * (layer == 0 ? 1.08f : 1f);
                float at = b.Roll(-0.18f, 0.18f) * half.x;
                Row(V(-half.x, y, -half.z), V(at, y + tall, half.z));
                Row(V(at, y, -half.z), V(half.x, y + tall, half.z));
                y += tall;
            }

            void Row(Vector3 low, Vector3 high)
            {
                float across = b.Roll(-0.12f, 0.12f) * (high.z - low.z) + (low.z + high.z) * 0.5f;
                if (b.Roll() < 0.25f)
                {
                    One(low, high);
                    return;
                }
                One(low, V(high.x, high.y, across));
                One(V(low.x, low.y, across), high);
            }

            void One(Vector3 low, Vector3 high)
            {
                // A finger's breadth between neighbours; flush with the block on the outside.
                float gap = b.Roll(0.008f, 0.018f);
                if (low.x > -half.x + 0.01f) low.x += gap;
                if (high.x < half.x - 0.01f) high.x -= gap;
                if (low.z > -half.z + 0.01f) low.z += gap;
                if (high.z < half.z - 0.01f) high.z -= gap;
                if (b.Roll() < 0.34f && high.y - low.y > 0.8f) Chests(b, low, high);
                else Crate(b, low, high, b.Roll() < 0.24f ? BlockMesh.Trim : BlockMesh.Main);
            }
        }

        // ------------------------------------------------------------------ steel

        static void Container(Bench b, Vector3 half)
        {
            BlockMesh mesh = b.Mesh;
            Vector3 low = half * -1f, high = half;
            float least = Mathf.Min(half.x, Mathf.Min(half.y, half.z)) * 2f;
            if (least < 1.2f)
            {
                // Too thin to be one: a wall or a roof made of the same sheets.
                Sheeted(b, half, Mathf.Clamp(least * 0.18f, 0.05f, 0.12f));
                return;
            }
            float post = Mathf.Clamp(least * 0.062f, 0.10f, 0.17f), rail = post * 0.92f, cast = post * 1.12f, proud = 0.006f;
            const float deep = 0.036f;
            bool longX = half.x >= half.z;
            int doors = b.Pick(2);

            // A dark core, a hand's breadth behind the walls; the roof, pressed in shallow ribs a boot does not notice.
            mesh.Box(V(low.x + 0.12f, low.y + 0.05f, low.z + 0.12f), V(high.x - 0.12f, high.y - 0.05f, high.z - 0.12f), 0f, BlockMesh.Dark);
            var roof = new Side { Middle = V(0, high.y, 0), Out = V(0, 1, 0), Across = longX ? V(1, 0, 0) : V(0, 0, 1), Up = longX ? V(0, 0, -1) : V(1, 0, 0), HalfWide = longX ? half.x : half.z, HalfHigh = longX ? half.z : half.x };
            Ribbed(b, roof, -roof.HalfWide + rail, roof.HalfWide - rail, -roof.HalfHigh + rail, roof.HalfHigh - rail, proud, 0.014f, 0.31f, BlockMesh.Main);

            // Posts, rails, and a casting at each of the eight corners.
            for (int sx = -1; sx <= 1; sx += 2)
            {
                for (int sz = -1; sz <= 1; sz += 2)
                {
                    float x0 = sx * (half.x - proud), z0 = sz * (half.z - proud);
                    Between(V(x0, low.y + cast, z0), V(x0 - sx * post, high.y - cast, z0 - sz * post), 0.012f, BlockMesh.Trim);
                    for (int sy = -1; sy <= 1; sy += 2)
                    {
                        Vector3 corner = V(sx * half.x, sy * half.y, sz * half.z);
                        Between(corner, corner - V(sx * cast, sy * cast, sz * cast), 0.014f, BlockMesh.Metal);
                    }
                }
                for (int sy = -1; sy <= 1; sy += 2)
                {
                    float y0 = sy * (half.y - (sy > 0 ? proud * 0.5f : 0.012f));
                    float highRail = sy > 0 ? rail * 0.75f : rail * 1.15f;
                    Between(V(sx * (half.x - proud), y0, low.z + cast), V(sx * (half.x - proud - rail), y0 - sy * highRail, high.z - cast), 0.008f, BlockMesh.Trim);
                    Between(V(low.x + cast, y0, sx * (half.z - proud)), V(high.x - cast, y0 - sy * highRail, sx * (half.z - proud - rail)), 0.008f, BlockMesh.Trim);
                }
            }

            Side[] sides = Sides(low, high);
            for (int f = 0; f < 4; f++)
            {
                Side side = sides[f];
                bool lengthwise = f >= 2 == longX;
                float left = -side.HalfWide + post + proud, right = side.HalfWide - post - proud, floor = -side.HalfHigh + rail * 1.15f + 0.012f, top = side.HalfHigh - rail * 0.75f - proud * 0.5f;
                // The holes in the castings, that the locks go into.
                foreach (float sx in new[] { -1f, 1f })
                    foreach (float sy in new[] { -1f, 1f })
                        Slot(b, side, sx * (side.HalfWide - cast * 0.52f), sy * (side.HalfHigh - cast * 0.5f), cast * 0.19f, cast * 0.29f, -0.0006f);

                if (!lengthwise && f % 2 == doors)
                {
                    Doors(b, side, left, right, floor, top, proud);
                    continue;
                }
                Ribbed(b, side, left, right, floor, top, proud + 0.012f, deep, 0.275f, BlockMesh.Main);
                if (!lengthwise)
                {
                    Paint(b, Stencil.ContainerCode, side.At(0f, top - 0.32f, 0.018f), side, 1.3f, 0.325f, White);
                    continue;
                }
                // Pockets for a fork-lift, cut through the bottom rail.
                if (side.HalfWide > 1.6f)
                {
                    foreach (float sx in new[] { -1f, 1f })
                    {
                        Plate_(b, side, sx * 0.62f, -side.HalfHigh + rail * 0.62f + 0.006f, 0.19f, rail * 0.44f, 0.0035f, 0.0025f, BlockMesh.Trim);
                        Plate_(b, side, sx * 0.62f, -side.HalfHigh + rail * 0.62f + 0.006f, 0.165f, rail * 0.32f, 0.0025f, 0.001f, BlockMesh.Dark, 0f);
                    }
                }
                float letters = Mathf.Min(0.42f, side.HalfHigh * 0.3f);
                Paint(b, b.Roll() < 0.5f ? Stencil.Studio : Stencil.Recoil, side.At(-side.HalfWide * 0.12f, side.HalfHigh * 0.12f, 0.018f), side, letters * 5f, letters * 2.5f, White);
                Paint(b, Stencil.ContainerCode, side.At(side.HalfWide - 0.95f, top - 0.24f, 0.018f), side, 1.1f, 0.275f, White);
            }

            void Between(Vector3 p, Vector3 q, float cut, int part) =>
                mesh.Box(V(Mathf.Min(p.x, q.x), Mathf.Min(p.y, q.y), Mathf.Min(p.z, q.z)), V(Mathf.Max(p.x, q.x), Mathf.Max(p.y, q.y), Mathf.Max(p.z, q.z)), cut, part);
        }

        /// <summary>A long hole with round ends, drawn as the dark inside it.</summary>
        static void Slot(Bench b, in Side side, float x, float y, float halfWide, float halfHigh, float behind)
        {
            BlockMesh mesh = b.Mesh;
            int start = mesh.Vertices.Count;
            const int around = 14;
            float r = Mathf.Min(halfWide, halfHigh);
            // (Never outside the box: a hair behind its face, and drawn over the casting by being cut into it.)
            Vector3 centre = side.At(x, y, Mathf.Max(behind, 0f));
            for (int i = 0; i < around; i++)
            {
                float a = (i + 0.5f) * 2f * Mathf.PI / around, c = Mathf.Cos(a), s = Mathf.Sin(a);
                Vector3 p = centre + side.Across * (c * r + (c < 0f ? -1f : 1f) * (halfWide - r)) + side.Up * (s * r + (s < 0f ? -1f : 1f) * (halfHigh - r));
                mesh.Add(p, side.Out, side.Across, Hand(side.Out, side.Across, side.Up), mesh.InLevel(p, side.Across, side.Up));
            }
            for (int i = 2; i < around; i++) mesh.Facing(BlockMesh.Dark, start, start + i - 1, start + i, side.Out);
        }

        /// <summary>A container's doors: two leaves with a rubber seal round each, hinges, and four rods that lock top and bottom.</summary>
        static void Doors(Bench b, in Side side, float left, float right, float floor, float top, float proud)
        {
            float face = 0.052f, gap = 0.012f;
            Plate_(b, side, (left + right) * 0.5f, (floor + top) * 0.5f, (right - left) * 0.5f, (top - floor) * 0.5f, face + 0.024f, 0.004f, BlockMesh.Dark, 0f);
            for (int leaf = -1; leaf <= 1; leaf += 2)
            {
                float x0 = leaf < 0 ? left + gap : gap * 0.5f + (left + right) * 0.5f, x1 = leaf < 0 ? (left + right) * 0.5f - gap * 0.5f : right - gap;
                float x = (x0 + x1) * 0.5f, w = (x1 - x0) * 0.5f, y = (floor + top) * 0.5f, h = (top - floor) * 0.5f - gap;
                // The leaf's frame, and the panel pressed in ribs that lie across it.
                float frame = 0.055f;
                foreach (float s in new[] { -1f, 1f })
                {
                    Plate_(b, side, x + s * (w - frame * 0.5f), y, frame * 0.5f, h, face, 0.02f, BlockMesh.Trim, 0.004f);
                    Plate_(b, side, x, y + s * (h - frame * 0.5f), w - frame, frame * 0.5f, face, 0.02f, BlockMesh.Trim, 0.004f);
                }
                Ribbed(b, side, x0 + frame, x1 - frame, y - h + frame, y + h - frame, face + 0.002f, 0.016f, 0.42f, BlockMesh.Main, lying: true);

                // Hinges down the outside edge.
                int hinges = h > 0.9f ? 4 : 3;
                for (int i = 0; i < hinges; i++)
                {
                    float at = Mathf.Lerp(y - h * 0.82f, y + h * 0.82f, i / (hinges - 1f)), edge = leaf < 0 ? x0 : x1;
                    Plate_(b, side, edge - leaf * 0.052f, at, 0.055f, 0.032f, face - 0.008f, 0.008f);
                    Bar(b, new[] { side.At(edge + leaf * 0.006f, at - 0.045f, face - 0.014f), side.At(edge + leaf * 0.006f, at + 0.045f, face - 0.014f) }, 0.013f, 8, BlockMesh.Metal, Board.None);
                }

                // The rods: guides that hold them, a cam at each end in its keeper, and a handle folded flat.
                foreach (float share in new[] { 0.30f, 0.74f })
                {
                    float rod = leaf < 0 ? x1 - (x1 - x0) * share : x0 + (x1 - x0) * share;
                    float stand = 0.026f;
                    Bar(b, new[] { side.At(rod, floor + 0.004f, stand), side.At(rod, top - 0.004f, stand) }, 0.0165f, 10, BlockMesh.Metal, Board.None);
                    foreach (float at in new[] { -0.78f, -0.30f, 0.30f, 0.78f })
                    {
                        Plate_(b, side, rod, y + h * at, 0.036f, 0.021f, 0.008f, face - 0.008f, BlockMesh.Metal, 0.003f);
                    }
                    foreach (float end in new[] { -1f, 1f })
                        Plate_(b, side, rod, y + end * (h - 0.012f), 0.045f, 0.026f, proud, face - proud, BlockMesh.Metal, 0.004f);
                    float handle = floor + (top - floor) * 0.40f, reach = leaf * (share < 0.5f ? 1f : -1f) * 0.30f * Mathf.Min(1f, w / 0.55f);
                    Bar(b, new[] { side.At(rod, handle, 0.016f), side.At(rod + reach * 0.18f, handle, 0.012f), side.At(rod + reach, handle - 0.012f, 0.012f) }, 0.0085f, 7, BlockMesh.Metal, Board.None);
                    Plate_(b, side, rod + reach * 0.86f, handle - 0.012f, 0.022f, 0.032f, 0.006f, face - 0.006f, BlockMesh.Metal, 0.003f);
                }
            }
            float middle = (left + right) * 0.5f, quarter = (right - left) * 0.25f;
            Paint(b, Stencil.ContainerCode, side.At(middle + quarter, top - (top - floor) * 0.13f, face), side, Mathf.Min(0.85f, quarter * 1.5f), Mathf.Min(0.85f, quarter * 1.5f) * 0.25f, White);
            Paint(b, Stencil.ContainerData, side.At(middle + quarter, top - (top - floor) * 0.32f, face), side, Mathf.Min(0.5f, quarter), Mathf.Min(0.5f, quarter), White);
        }

        /// <summary>A thin wall or roof of ribbed sheet in an angle-iron frame.</summary>
        static void Sheeted(Bench b, Vector3 half, float beam)
        {
            BlockMesh mesh = b.Mesh;
            float x = half.x, y = half.y, z = half.z;
            const float back = 0.012f;
            for (int s = -1; s <= 1; s += 2)
            {
                for (int t = -1; t <= 1; t += 2)
                {
                    Edge(V(s * x, -y, t * z), V(s * (x - beam), y, t * (z - beam)));
                    Edge(V(s * x, t * y, -z + beam), V(s * (x - beam), t * (y - beam), z - beam));
                    Edge(V(-x + beam, t * y, s * z), V(x - beam, t * (y - beam), s * (z - beam)));
                }
            }
            foreach (Side side in Sides(half * -1f, half)) Skin(side);
            Skin(new Side { Middle = V(0, y, 0), Out = V(0, 1, 0), Across = V(1, 0, 0), Up = V(0, 0, 1), HalfWide = x, HalfHigh = z });
            Skin(new Side { Middle = V(0, -y, 0), Out = V(0, -1, 0), Across = V(1, 0, 0), Up = V(0, 0, 1), HalfWide = x, HalfHigh = z });

            void Skin(in Side side)
            {
                float w = side.HalfWide - beam, h = side.HalfHigh - beam;
                if (w < 0.05f || h < 0.05f) return;
                Ribbed(b, side, -w, w, -h, h, back, 0.02f, 0.24f, BlockMesh.Main);
            }

            void Edge(Vector3 p, Vector3 q) =>
                mesh.Box(V(Mathf.Min(p.x, q.x), Mathf.Min(p.y, q.y), Mathf.Min(p.z, q.z)), V(Mathf.Max(p.x, q.x), Mathf.Max(p.y, q.y), Mathf.Max(p.z, q.z)), 0.006f, BlockMesh.Trim);
        }

        static void Cabinets(Bench b, Vector3 half)
        {
            int count = Mathf.Max(1, Mathf.RoundToInt(half.y * 2f / 2.1f));
            float each = half.y * 2f / count;
            for (int i = 0; i < count; i++) Cabinet(b, V(-half.x, -half.y + each * i, -half.z), V(half.x, -half.y + each * (i + 1), half.z), i == 0);
        }

        static void Cabinet(Bench b, Vector3 low, Vector3 high, bool standing)
        {
            BlockMesh mesh = b.Mesh;
            float middle = (low.y + high.y) * 0.5f;
            float plinth = standing ? 0.09f : 0.035f, cap = 0.055f, body = 0.034f;
            // The plinth and the cap stick out; the body is set in between them.
            mesh.Box(V(low.x + 0.012f, low.y, low.z + 0.012f), V(high.x - 0.012f, low.y + plinth, high.z - 0.012f), 0.004f, BlockMesh.Metal);
            mesh.Box(V(low.x, high.y - cap, low.z), V(high.x, high.y, high.z), 0.009f, BlockMesh.Trim);
            mesh.Box(V(low.x + body, low.y + plinth, low.z + body), V(high.x - body, high.y - cap, high.z - body), 0.012f, BlockMesh.Main);

            Side[] sides = Sides(low, high);
            int front = b.Pick(2) * 2;
            for (int f = 0; f < 4; f++)
            {
                Side side = sides[f];
                float floor = low.y + plinth - middle + 0.03f, top = high.y - cap - middle - 0.03f, w = side.HalfWide - body - 0.03f;
                if (w < 0.15f || top - floor < 0.3f) continue;
                if (f / 2 * 2 == front)
                {
                    // Two doors, or one on a narrow side.
                    int leaves = w > 0.42f ? 2 : 1;
                    float wide = w / leaves;
                    Plate_(b, side, 0f, (floor + top) * 0.5f, w + 0.006f, (top - floor) * 0.5f + 0.006f, body - 0.001f, 0.001f, BlockMesh.Dark, 0f);
                    for (int i = 0; i < leaves; i++)
                    {
                        float x = leaves == 1 ? 0f : (i == 0 ? -wide : wide), swing = leaves == 1 || i == 1 ? 1f : -1f;
                        Plate_(b, side, x, (floor + top) * 0.5f, wide - 0.004f, (top - floor) * 0.5f, 0.018f, body - 0.018f, BlockMesh.Main, 0.005f);
                        // A pressed panel in the lower half, louvres in the upper.
                        float half2 = (top - floor) * 0.5f;
                        Louvres(b, side, x, top - half2 * 0.42f, wide * 0.62f, half2 * 0.26f, 0.018f);
                        Plate_(b, side, x, floor + half2 * 0.56f, wide * 0.72f, half2 * 0.40f, 0.0135f, 0.0045f, BlockMesh.Main, 0.0045f);
                        foreach (float at in new[] { 0.16f, 0.5f, 0.84f })
                            Bar(b, new[] { side.At(x + swing * (wide - 0.006f), Mathf.Lerp(floor, top, at) - 0.05f, 0.017f), side.At(x + swing * (wide - 0.006f), Mathf.Lerp(floor, top, at) + 0.05f, 0.017f) }, 0.0085f, 8, BlockMesh.Metal, Board.None);
                        if (swing > 0f)
                        {
                            // The handle, on its plate, by the edge that opens.
                            float hx = x - swing * (wide - 0.055f), hy = floor + (top - floor) * 0.52f;
                            Plate_(b, side, hx, hy, 0.021f, 0.075f, 0.014f, 0.005f);
                            Bar(b, new[] { side.At(hx, hy - 0.045f, 0.0125f), side.At(hx, hy - 0.03f, 0.0065f), side.At(hx, hy + 0.035f, 0.0065f), side.At(hx, hy + 0.05f, 0.0125f) }, 0.0062f, 7, BlockMesh.Metal, Board.None);
                        }
                    }
                    float sign = Mathf.Min(0.2f, wide * 0.5f);
                    Paint(b, Stencil.HighVoltage, side.At(leaves == 1 ? 0f : -wide, floor + (top - floor) * 0.60f, 0.018f), side, sign, sign, new Color(1f, 1f, 1f, 1f));
                }
                else
                {
                    // Sides: a bolted cover plate with louvres low down.
                    Plate_(b, side, 0f, (floor + top) * 0.5f, w * 0.88f, (top - floor) * 0.46f, 0.0275f, 0.0065f, BlockMesh.Main, 0.004f);
                    Louvres(b, side, 0f, floor + (top - floor) * 0.27f, w * 0.6f, (top - floor) * 0.13f, 0.0275f);
                    foreach (float sx in new[] { -1f, 1f })
                        foreach (float at in new[] { 0.09f, 0.36f, 0.64f, 0.91f })
                            Head_(b, side.At(sx * w * 0.82f, Mathf.Lerp(floor, top, at), 0.0275f), side.Across, side.Up, side.Out, 0.009f, 0.005f, 6);
                    Paint(b, b.Roll() < 0.5f ? Stencil.Number1 : Stencil.Number2, side.At(0f, floor + (top - floor) * 0.72f, 0.0275f), side, w * 0.8f, w * 0.8f, White);
                }
            }
        }

        /// <summary>A row of slits pressed out of a sheet, each under its own little hood.</summary>
        static void Louvres(Bench b, in Side side, float x, float y, float halfWide, float halfHigh, float behind)
        {
            int count = Mathf.Max(3, Mathf.RoundToInt(halfHigh * 2f / 0.042f));
            float each = halfHigh * 2f / count, hood = Mathf.Min(0.011f, behind - 0.002f);
            for (int i = 0; i < count; i++)
            {
                float at = y - halfHigh + each * (i + 0.5f);
                Vector3 top0 = side.At(x - halfWide, at + each * 0.32f, behind), top1 = side.At(x + halfWide, at + each * 0.32f, behind);
                Vector3 lip0 = side.At(x - halfWide, at - each * 0.18f, behind - hood), lip1 = side.At(x + halfWide, at - each * 0.18f, behind - hood);
                Vector3 in0 = side.At(x - halfWide, at - each * 0.30f, behind - 0.0004f), in1 = side.At(x + halfWide, at - each * 0.30f, behind - 0.0004f);
                Quad(b.Mesh, BlockMesh.Main, top0, top1, lip1, lip0, Unit(side.Out * each * 0.5f + side.Up * hood), side.Across);
                Quad(b.Mesh, BlockMesh.Dark, lip0, lip1, in1, in0, Unit(side.Out * each * 0.12f - side.Up * hood), side.Across);
                // The hood's two cheeks.
                foreach (float s in new[] { -1f, 1f })
                {
                    Vector3 p = s < 0f ? top0 : top1, q = s < 0f ? lip0 : lip1, r = s < 0f ? in0 : in1, n = side.Across * s;
                    int start = b.Mesh.Add(p, n, side.Up, 1f, b.Mesh.InLevel(p, side.Up, side.Out));
                    b.Mesh.Add(q, n, side.Up, 1f, b.Mesh.InLevel(q, side.Up, side.Out));
                    b.Mesh.Add(r, n, side.Up, 1f, b.Mesh.InLevel(r, side.Up, side.Out));
                    b.Mesh.Facing(BlockMesh.Main, start, start + 1, start + 2, n);
                }
            }
        }

        // ------------------------------------------------------------------ concrete

        static void Barrier(Bench b, Vector3 half)
        {
            BlockMesh mesh = b.Mesh;
            bool longX = half.x >= half.z;
            float run = longX ? half.x : half.z, thick = longX ? half.z : half.x, tall = half.y * 2f;
            float cut = Mathf.Min(0.03f, thick * 0.12f), slot = Mathf.Min(0.11f, tall * 0.12f), slotWide = 0.17f, slotAt = Mathf.Min(0.62f, run * 0.42f);

            // One casting: the wall, on three feet with the fork-lift's slots between them.
            Part(-run, run, -half.y + slot, half.y, cut);
            Part(-run, -slotAt - slotWide, -half.y, -half.y + slot + cut * 1.2f, cut * 0.5f);
            Part(-slotAt + slotWide, slotAt - slotWide, -half.y, -half.y + slot + cut * 1.2f, cut * 0.5f);
            Part(slotAt + slotWide, run, -half.y, -half.y + slot + cut * 1.2f, cut * 0.5f);

            // Lifting eyes: a loop of bar in a pocket on top.
            foreach (float s in new[] { -1f, 1f })
            {
                float at = s * run * 0.58f;
                Vector3 c = longX ? V(at, half.y, 0) : V(0, half.y, at), along = longX ? V(1, 0, 0) : V(0, 0, 1);
                var up = new Side { Middle = V(0, half.y, 0), Out = V(0, 1, 0), Across = along, Up = longX ? V(0, 0, 1) : V(1, 0, 0) };
                Slot(b, up, at, 0f, 0.085f, Mathf.Min(0.045f, thick * 0.3f), 0f);
                Bar(b, new[] { c - along * 0.055f - V(0, 0.03f, 0), c - along * 0.045f - V(0, 0.0095f, 0), c - V(0, 0.0075f, 0), c + along * 0.045f - V(0, 0.0095f, 0), c + along * 0.055f - V(0, 0.03f, 0) }, 0.0072f, 7, BlockMesh.Metal, Board.None);
            }

            // Stripes on the ends of its long sides.
            Side[] sides = Sides(half * -1f, half);
            for (int f = 0; f < 4; f++)
            {
                Side side = sides[f];
                if (f >= 2 != longX) continue;
                float high = tall - slot - cut * 2f;
                if (high < 0.25f) continue;
                float band = Mathf.Min(high * 0.34f, 0.3f);
                Paint(b, Stencil.StripesLong, side.At(0f, half.y - cut - band * 0.5f - 0.02f, 0f), side, Mathf.Min(side.HalfWide * 2f - cut * 2f, band * 8f), band, new Color(1f, 1f, 1f, 0.95f));
            }

            void Part(float from, float to, float bottom, float top, float edge) =>
                mesh.Box(longX ? V(from, bottom, -thick) : V(-thick, bottom, from), longX ? V(to, top, thick) : V(thick, top, to), edge, BlockMesh.Main);
        }

        // ------------------------------------------------------------------ sums

        static float Hand(Vector3 normal, Vector3 tangent, Vector3 up) => Dot(BlockMesh.Cross(normal, tangent), up) < 0f ? -1f : 1f;
        static Vector3 V(float x, float y, float z) => new Vector3(x, y, z);
        static float Dot(Vector3 a, Vector3 b) => BlockMesh.Dot(a, b);
        static float Length(Vector3 v) => Mathf.Sqrt(Dot(v, v));
        static Vector3 Unit(Vector3 v) => v * (1f / Mathf.Max(1e-9f, Length(v)));
    }
}
