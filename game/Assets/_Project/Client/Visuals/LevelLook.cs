using UnityEngine;
using Recoil.Shared.Match;

namespace Recoil.Client.Visuals
{
    /// <summary>What a piece of the level is made of. The names are the textures' names in Resources/Surfaces.</summary>
    public enum Surface : byte
    {
        Asphalt,
        Pavers,
        WornConcrete,
        Concrete,
        Plaster,
        Brick,
        Planks,
        PaintedMetal,
        Corrugated,
        TreadPlate,
    }

    /// <summary>A surface and the colour laid over it: white leaves the photographed colour as it is.</summary>
    public struct SurfacePaint
    {
        public Surface Surface;
        public Color Tint;

        public SurfacePaint(Surface surface, Color tint)
        {
            Surface = surface;
            Tint = tint;
        }
    }

    /// <summary>How one block of the level is drawn: its shape, its surface and its trim's.</summary>
    public struct BlockLook
    {
        public BlockShape Shape;
        public SurfacePaint Main, Trim;

        public BlockLook(BlockShape shape, SurfacePaint main, SurfacePaint trim)
        {
            Shape = shape;
            Main = main;
            Trim = trim;
        }

        public static BlockLook Plain(Surface surface, Color tint) =>
            new BlockLook(BlockShape.Plain, new SurfacePaint(surface, tint), new SurfacePaint(surface, tint));
    }

    /// <summary>
    /// Decides what every block of a map looks like. The maps say only where the blocks are and
    /// whether each is floor, wall, cover or an accent; here a block's size says what it would be
    /// (a crate, a container, a barrier, a raised deck, a step) and the map says what it is built
    /// of. The same block always gets the same look, on every machine.
    /// </summary>
    public static class LevelLook
    {
        struct Theme
        {
            public SurfacePaint Floor, Boundary, Wall, Pillar, Roof, Barrier, Deck, Edge;
            /// <summary>The paint of containers and lockers, dealt out by position.</summary>
            public Color[] Paint;
            public Color Accent;
        }

        static readonly Color White = new Color(1f, 1f, 1f);
        static readonly Color Orange = new Color(1f, 0.6f, 0.2f);
        static readonly Color SafetyYellow = new Color(1f, 0.78f, 0.2f);
        static readonly Color Steel = new Color(0.68f, 0.7f, 0.73f);
        static readonly Color Navy = new Color(0.27f, 0.47f, 0.74f);
        static readonly Color OxideRed = new Color(0.78f, 0.3f, 0.22f);
        static readonly Color SeaGreen = new Color(0.3f, 0.62f, 0.55f);
        static readonly Color Olive = new Color(0.55f, 0.6f, 0.38f);

        static readonly Theme RelayYard = new Theme
        {
            Floor = P(Surface.Asphalt, 0.92f, 0.93f, 0.96f),
            Boundary = P(Surface.Concrete, 1f, 1f, 1f),
            Wall = P(Surface.Concrete, 0.9f, 0.93f, 0.98f),
            Pillar = P(Surface.WornConcrete, 0.94f, 0.95f, 0.98f),
            Roof = P(Surface.Corrugated, 0.6f, 0.63f, 0.67f),
            Barrier = P(Surface.WornConcrete, 1f, 1f, 1f),
            Deck = P(Surface.WornConcrete, 0.92f, 0.92f, 0.95f),
            Edge = new SurfacePaint(Surface.PaintedMetal, SafetyYellow),
            Paint = new[] { Navy, SeaGreen },
            Accent = Orange,
        };

        static readonly Theme Kiln = new Theme
        {
            Floor = P(Surface.Pavers, 1f, 0.96f, 0.92f),
            Boundary = P(Surface.Brick, 0.95f, 0.95f, 0.95f),
            Wall = P(Surface.Brick, 1f, 1f, 1f),
            Pillar = P(Surface.WornConcrete, 0.95f, 0.92f, 0.87f),
            Roof = P(Surface.Corrugated, 0.5f, 0.45f, 0.42f),
            Barrier = P(Surface.Brick, 0.8f, 0.8f, 0.82f),
            Deck = P(Surface.WornConcrete, 1f, 0.96f, 0.9f),
            Edge = new SurfacePaint(Surface.PaintedMetal, Steel),
            Paint = new[] { OxideRed, Olive },
            Accent = OxideRed,
        };

        static readonly Theme Saltworks = new Theme
        {
            Floor = P(Surface.WornConcrete, 1f, 0.99f, 0.96f),
            Boundary = P(Surface.Concrete, 1f, 0.98f, 0.95f),
            Wall = P(Surface.Corrugated, 0.72f, 0.78f, 0.78f),
            Pillar = P(Surface.WornConcrete, 0.9f, 0.9f, 0.88f),
            Roof = P(Surface.Corrugated, 0.5f, 0.55f, 0.57f),
            Barrier = P(Surface.WornConcrete, 0.95f, 0.95f, 0.95f),
            Deck = P(Surface.WornConcrete, 0.88f, 0.9f, 0.92f),
            Edge = new SurfacePaint(Surface.PaintedMetal, SafetyYellow),
            Paint = new[] { SeaGreen, OxideRed, Navy },
            Accent = Orange,
        };

        static readonly Theme Crossroads = new Theme
        {
            Floor = P(Surface.Pavers, 1f, 1f, 1f),
            Boundary = P(Surface.Plaster, 0.9f, 0.82f, 0.68f),
            Wall = P(Surface.Brick, 1f, 0.97f, 0.94f),
            Pillar = P(Surface.Concrete, 1f, 0.97f, 0.92f),
            Roof = P(Surface.Plaster, 0.8f, 0.78f, 0.74f),
            Barrier = P(Surface.Concrete, 1f, 0.98f, 0.94f),
            Deck = P(Surface.Concrete, 0.95f, 0.93f, 0.9f),
            Edge = new SurfacePaint(Surface.PaintedMetal, Steel),
            Paint = new[] { Navy, Olive },
            Accent = SeaGreen,
        };

        static readonly Theme Lattice = new Theme
        {
            Floor = P(Surface.Asphalt, 0.86f, 0.87f, 0.9f),
            Boundary = P(Surface.Concrete, 0.95f, 0.96f, 1f),
            Wall = P(Surface.Plaster, 0.86f, 0.87f, 0.88f),
            Pillar = P(Surface.Concrete, 0.95f, 0.96f, 0.98f),
            Roof = P(Surface.Concrete, 0.85f, 0.86f, 0.9f),
            Barrier = P(Surface.WornConcrete, 1f, 1f, 1f),
            Deck = P(Surface.Pavers, 1f, 1f, 1f),
            Edge = new SurfacePaint(Surface.PaintedMetal, Steel),
            Paint = new[] { Navy, OxideRed },
            Accent = Orange,
        };

        // Whole buildings, so that one street can be told from the next.
        static readonly Color[] Houses =
        {
            new Color(0.88f, 0.86f, 0.82f), new Color(0.8f, 0.62f, 0.42f), new Color(0.6f, 0.68f, 0.74f), new Color(0.74f, 0.5f, 0.42f),
        };

        /// <summary>The look of one block of a map.</summary>
        public static BlockLook For(string arenaId, ArenaBox box)
        {
            Theme theme = ThemeOf(arenaId);
            float narrow = Mathf.Min(box.Size.x, box.Size.z), wide = Mathf.Max(box.Size.x, box.Size.z), tall = box.Size.y;
            switch (box.Paint)
            {
                case ArenaPaint.Floor:
                    return wide > 20f ? Plain(theme.Floor) : Plain(theme.Deck);

                case ArenaPaint.Wall:
                    if (tall < 0.5f) return Plain(theme.Roof);
                    if (wide > 20f) return new BlockLook(BlockShape.Panelled, theme.Boundary, theme.Pillar);
                    if (narrow > 3f)
                        return new BlockLook(BlockShape.Panelled, new SurfacePaint(Surface.Plaster, Pick(Houses, box.Center)), theme.Pillar);
                    return narrow >= 0.9f ? new BlockLook(BlockShape.Panelled, theme.Wall, theme.Pillar) : Plain(theme.Wall);

                case ArenaPaint.Cover:
                    if (tall <= 1.3f && narrow >= 4f) return new BlockLook(BlockShape.Deck, theme.Deck, theme.Edge);
                    if (tall >= 2.2f && narrow >= 2f) return Container(Pick(theme.Paint, box.Center));
                    if (tall >= 0.9f && narrow >= 1.1f) return Crate(box.Center);
                    return Plain(theme.Barrier);

                default:
                    if (narrow >= 2f && tall >= 2.5f) return Container(theme.Accent);
                    return narrow >= 1f ? Locker(theme.Accent) : Plain(new SurfacePaint(Surface.PaintedMetal, theme.Accent));
            }
        }

        /// <summary>A wooden crate. Neighbours differ a little in how sun-bleached they are.</summary>
        public static BlockLook Crate(Vector3 center)
        {
            float light = 0.86f + 0.07f * (Mix(center) % 5);
            var boards = new Color(light, light * 0.97f, light * 0.92f);
            var frame = new Color(light * 0.78f, light * 0.74f, light * 0.68f);
            return new BlockLook(BlockShape.Crate, new SurfacePaint(Surface.Planks, boards), new SurfacePaint(Surface.Planks, frame));
        }

        /// <summary>A shipping container in one paint, its posts and rails a shade darker.</summary>
        public static BlockLook Container(Color paint) =>
            new BlockLook(BlockShape.Container, new SurfacePaint(Surface.Corrugated, paint), new SurfacePaint(Surface.PaintedMetal, Darker(paint)));

        /// <summary>A painted steel cabinet.</summary>
        public static BlockLook Locker(Color paint) =>
            new BlockLook(BlockShape.Container, new SurfacePaint(Surface.PaintedMetal, paint), new SurfacePaint(Surface.PaintedMetal, Darker(paint)));

        static Color Darker(Color c) => new Color(c.r * 0.7f, c.g * 0.7f, c.b * 0.7f);

        static BlockLook Plain(SurfacePaint paint) => new BlockLook(BlockShape.Plain, paint, paint);

        static SurfacePaint P(Surface surface, float r, float g, float b) => new SurfacePaint(surface, new Color(r, g, b));

        static Color Pick(Color[] from, Vector3 center) => from.Length == 0 ? White : from[Mix(center) % from.Length];

        /// <summary>A steady number from a place, to a tenth of a metre, that looks random from block to block.</summary>
        static int Mix(Vector3 p)
        {
            unchecked
            {
                int h = Mathf.RoundToInt(p.x * 10f) * 73856093 ^ Mathf.RoundToInt(p.y * 10f) * 19349663 ^ Mathf.RoundToInt(p.z * 10f) * 83492791;
                h ^= h >> 13;
                h *= 1274126177;
                return (h ^ (h >> 16)) & 0x7fffffff;
            }
        }

        static Theme ThemeOf(string arenaId)
        {
            switch (arenaId)
            {
                case ArenaLayout.KilnId: return Kiln;
                case ArenaLayout.SaltworksId: return Saltworks;
                case ArenaLayout.CrossroadsId: return Crossroads;
                case ArenaLayout.LatticeId: return Lattice;
                default: return RelayYard;
            }
        }
    }
}
