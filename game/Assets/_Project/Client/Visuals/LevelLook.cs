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
        /// <summary>The boards of the crates (art/surfaces/build_props.py), bare and under worn army paint.</summary>
        Crate,
        CrateOlive,
        /// <summary>Scratched, rusting steel, one for each paint: the paint is in the picture, so the rust stays the colour of rust.</summary>
        SteelNavy,
        SteelGreen,
        SteelRed,
        SteelOlive,
        SteelOrange,
        SteelYellow,
        SteelGrey,
        SteelBlack,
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
            /// <summary>The paint of the containers, dealt out by position.</summary>
            public Surface[] Paint;
            /// <summary>The paint of the things that are meant to stand out: cabinets, bollards.</summary>
            public Surface Accent;
        }

        static readonly Color White = new Color(1f, 1f, 1f);
        /// <summary>The bolts, straps and hinges on everything, and the dark inside that shows through a gap.</summary>
        public static readonly SurfacePaint Hardware = new SurfacePaint(Surface.SteelGrey, new Color(0.62f, 0.62f, 0.63f)), Shadow = P(Surface.WornConcrete, 0.1f, 0.095f, 0.09f);

        static readonly Theme RelayYard = new Theme
        {
            Floor = P(Surface.Asphalt, 0.92f, 0.93f, 0.96f),
            Boundary = P(Surface.Concrete, 1f, 1f, 1f),
            Wall = P(Surface.Concrete, 0.9f, 0.93f, 0.98f),
            Pillar = P(Surface.WornConcrete, 0.94f, 0.95f, 0.98f),
            Roof = P(Surface.Corrugated, 0.6f, 0.63f, 0.67f),
            Barrier = P(Surface.WornConcrete, 1f, 1f, 1f),
            Deck = P(Surface.WornConcrete, 0.92f, 0.92f, 0.95f),
            Edge = new SurfacePaint(Surface.SteelYellow, White),
            Paint = new[] { Surface.SteelNavy, Surface.SteelGreen },
            Accent = Surface.SteelOrange,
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
            Edge = new SurfacePaint(Surface.SteelGrey, White),
            Paint = new[] { Surface.SteelRed, Surface.SteelOlive },
            Accent = Surface.SteelRed,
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
            Edge = new SurfacePaint(Surface.SteelYellow, White),
            Paint = new[] { Surface.SteelGreen, Surface.SteelRed, Surface.SteelNavy },
            Accent = Surface.SteelOrange,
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
            Edge = new SurfacePaint(Surface.SteelGrey, White),
            Paint = new[] { Surface.SteelNavy, Surface.SteelOlive },
            Accent = Surface.SteelGreen,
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
            Edge = new SurfacePaint(Surface.SteelGrey, White),
            Paint = new[] { Surface.SteelNavy, Surface.SteelRed },
            Accent = Surface.SteelOrange,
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
                    if (tall >= 0.9f && narrow >= 1.1f) return Crate(box.Size, box.Center);
                    if (theme.Barrier.Surface == Surface.Brick || wide < 1.5f || narrow > 1.2f) return Plain(theme.Barrier);
                    return new BlockLook(BlockShape.Barrier, theme.Barrier, theme.Barrier);

                default:
                    if (narrow >= 2f && tall >= 2.5f) return Container(theme.Accent);
                    return tall >= 1f && narrow >= 0.8f ? Cabinet(theme.Accent) : Plain(new SurfacePaint(theme.Accent, White));
            }
        }

        /// <summary>
        /// Wooden crates to fill a space: a big one gets a stack of them, a long low one sometimes a
        /// pair of chests. Neighbours differ in how sun-bleached they are, and one in four is painted.
        /// </summary>
        public static BlockLook Crate(Vector3 size, Vector3 center)
        {
            int mix = Mix(center);
            float light = 0.88f + 0.06f * (mix % 5);
            var bare = new SurfacePaint(Surface.Crate, new Color(light, light * 0.985f, light * 0.96f));
            var painted = new SurfacePaint(Surface.CrateOlive, new Color(light, light, light));
            float narrow = Mathf.Min(size.x, size.z), wide = Mathf.Max(size.x, size.z);
            bool other = mix / 5 % 4 == 0;
            BlockShape shape = narrow >= 2.4f || wide >= 2.6f || size.y >= 1.8f ? BlockShape.Stack
                : narrow <= 1.4f && wide >= narrow * 1.4f && mix / 20 % 2 == 0 ? BlockShape.Chests : BlockShape.Crate;
            return other ? new BlockLook(shape, painted, bare) : new BlockLook(shape, bare, painted);
        }

        /// <summary>A shipping container in one paint, its posts and rails a shade darker.</summary>
        public static BlockLook Container(Surface paint) =>
            new BlockLook(BlockShape.Container, new SurfacePaint(paint, White), new SurfacePaint(paint, new Color(0.74f, 0.74f, 0.75f)));

        /// <summary>A painted steel cabinet, with a dark cap.</summary>
        public static BlockLook Cabinet(Surface paint) =>
            new BlockLook(BlockShape.Cabinet, new SurfacePaint(paint, White), new SurfacePaint(Surface.SteelBlack, White));

        static BlockLook Plain(SurfacePaint paint) => new BlockLook(BlockShape.Plain, paint, paint);

        static SurfacePaint P(Surface surface, float r, float g, float b) => new SurfacePaint(surface, new Color(r, g, b));

        static T Pick<T>(T[] from, Vector3 center) => from[Mix(center) % from.Length];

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
