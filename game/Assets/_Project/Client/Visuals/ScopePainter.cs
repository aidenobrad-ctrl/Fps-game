using UnityEngine;
using Recoil.Client.Settings;

namespace Recoil.Client.Visuals
{
    /// <summary>
    /// Paints a scope's view, square and seen through: the lens (clear in the middle, faintly
    /// tinted, darkening to a black rim and black outside it, with a soft reflection at its
    /// edge) and, separately, the reticle drawn on it, in any of the styles in
    /// <see cref="ScopeReticle"/>, its lines and posts in one colour and what is lit in another.
    /// The reticle is kept apart so it can stay at the screen's centre, where the shots go,
    /// while the lens's dark edge sways. Everything is smoothed at its edges. Pixels are in
    /// Unity's order: row 0 at the bottom. Plain arithmetic, so it can be checked outside Unity.
    /// </summary>
    public static class ScopePainter
    {
        /// <summary>The lens: transparent in the middle, a black rim, black outside the circle.</summary>
        public static Color32[] PaintLens(int size)
        {
            var pixels = new Color32[size * size];
            float half = size * 0.5f;
            var tint = new Color(0.06f, 0.1f, 0.13f);
            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    float dx = x + 0.5f - half, dy = y + 0.5f - half;
                    float r = Mathf.Sqrt(dx * dx + dy * dy) / half;
                    // A faint coating, stronger towards the edge, then the rim's shadow, then the black housing.
                    Color c = new Color(tint.r, tint.g, tint.b, 0.035f + 0.05f * r * r);
                    c = Over(c, Color.black, Edge(0.84f, 0.985f, r) * Edge(0.84f, 0.985f, r));
                    // A soft crescent of reflection near the top left of the rim.
                    float angle = Mathf.Atan2(dy, dx);
                    float toward = Mathf.Clamp01(Mathf.Cos(angle - 2.36f));
                    c = Over(c, Color.white, 0.07f * toward * toward * Band(r, 0.8f, 0.9f, 0.04f));
                    if (r >= 0.995f) c = Color.black;
                    pixels[y * size + x] = c;
                }
            }
            return pixels;
        }

        /// <summary>
        /// The reticle alone, on a transparent square as wide as the lens: <paramref name="ink"/>
        /// for its lines and posts, <paramref name="glow"/> for what is lit. Its centre, where the
        /// lines cross or the chevron's tip is, is the square's centre.
        /// </summary>
        public static Color32[] PaintReticle(int size, ScopeReticle style, Color ink, Color glow)
        {
            var pixels = new Color32[size * size];
            float half = size * 0.5f;
            float s = size / 1024f;
            float thin = Mathf.Max(1.6f, 2.2f * s), post = 10f * s;
            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    float dx = x + 0.5f - half, dy = y + 0.5f - half;
                    // In the lens's radii: 1 is the rim.
                    float u = dx / half, v = dy / half;
                    float r = Mathf.Sqrt(u * u + v * v);
                    if (r > 1f) continue;
                    float lines = 0f, lit = 0f;
                    float ax = Mathf.Abs(dx), ay = Mathf.Abs(dy);
                    switch (style)
                    {
                        case ScopeReticle.Duplex:
                            lines = Mathf.Max(Line(ax, thin), Line(ay, thin));
                            // The posts: thick from the rim in to a third of the way.
                            lines = Mathf.Max(lines, Line(ax, post) * Beyond(Mathf.Abs(v), 0.3f, half));
                            lines = Mathf.Max(lines, Line(ay, post) * Beyond(Mathf.Abs(u), 0.3f, half));
                            lit = Dot(dx, dy, 5f * s);
                            break;

                        case ScopeReticle.MilDot:
                            lines = Mathf.Max(Line(ax, thin), Line(ay, thin));
                            lines = Mathf.Max(lines, Line(ax, post) * Beyond(Mathf.Abs(v), 0.55f, half));
                            lines = Mathf.Max(lines, Line(ay, post) * Beyond(Mathf.Abs(u), 0.55f, half));
                            // A dot every 0.09 of the radius along each line, out to 0.45.
                            for (int k = 1; k <= 5; k++)
                            {
                                float at = 0.09f * k * half;
                                lines = Mathf.Max(lines, Dot(ax - at, dy, 4.2f * s));
                                lines = Mathf.Max(lines, Dot(dx, ay - at, 4.2f * s));
                            }
                            lit = Dot(dx, dy, 3.6f * s);
                            break;

                        case ScopeReticle.FineCross:
                            lines = Mathf.Max(Line(ax, 1.4f * s + 0.4f), Line(ay, 1.4f * s + 0.4f));
                            lit = Dot(dx, dy, 4.2f * s);
                            break;

                        case ScopeReticle.Chevron:
                        {
                            // A level line with a gap round the middle, and a drop line below it with range marks.
                            float gap = 0.07f * half;
                            lines = Line(ay, thin) * Beyond(ax / half, 0.07f, half);
                            lines = Mathf.Max(lines, Line(ax, thin) * (dy < -gap ? 1f : 0f));
                            for (int k = 1; k <= 4; k++)
                            {
                                float at = -(0.06f + 0.08f * k) * half, width = (0.06f - 0.01f * k) * half;
                                lines = Mathf.Max(lines, Line(Mathf.Abs(dy - at), thin) * Line(ax, width));
                            }
                            lines = Mathf.Max(lines, Line(ay, post) * Beyond(Mathf.Abs(u), 0.6f, half));
                            lines = Mathf.Max(lines, Line(ax, post) * (v < -0.6f ? 1f : 0f));
                            // The chevron: two strokes down and out from the tip, which is the aim.
                            float length = 0.055f * half, width2 = 3.2f * s;
                            lit = Mathf.Max(Stroke(dx, dy, -0.6f, -0.8f, length, width2), Stroke(dx, dy, 0.6f, -0.8f, length, width2));
                            break;
                        }

                        default: // Ring
                            lines = Ring(Mathf.Sqrt(dx * dx + dy * dy), 0.16f * half, 1.6f * s + 0.6f);
                            lines = Mathf.Max(lines, Line(ax, thin) * Beyond(Mathf.Abs(v), 0.24f, half));
                            lines = Mathf.Max(lines, Line(ay, thin) * Beyond(Mathf.Abs(u), 0.24f, half));
                            lines = Mathf.Max(lines, Line(ax, post) * Beyond(Mathf.Abs(v), 0.62f, half));
                            lines = Mathf.Max(lines, Line(ay, post) * Beyond(Mathf.Abs(u), 0.62f, half));
                            lit = Dot(dx, dy, 5f * s);
                            break;
                    }
                    // Lines fade out just short of the rim, so none show on the black when the lens sways.
                    lines *= 1f - Edge(0.9f, 0.97f, r);
                    if (lines <= 0f && lit <= 0f) continue;
                    Color c = Over(new Color(ink.r, ink.g, ink.b, 0f), ink, lines);
                    c = Over(c, glow, lit);
                    pixels[y * size + x] = c;
                }
            }
            return pixels;
        }

        /// <summary>
        /// A little range to look at through a scope in a preview: sky, a far wall, the floor,
        /// and a figure standing at the centre.
        /// </summary>
        public static Color32[] PaintPreviewScene(int size)
        {
            var pixels = new Color32[size * size];
            float half = size * 0.5f;
            for (int y = 0; y < size; y++)
            {
                float v = (y + 0.5f) / size;      // 0 at the bottom
                for (int x = 0; x < size; x++)
                {
                    float dx = (x + 0.5f - half) / half;
                    Color c;
                    if (v > 0.58f) c = Color.Lerp(new Color(0.62f, 0.74f, 0.88f), new Color(0.42f, 0.58f, 0.8f), (v - 0.58f) / 0.42f);
                    else if (v > 0.4f) c = new Color(0.56f, 0.57f, 0.6f);
                    else c = Color.Lerp(new Color(0.4f, 0.41f, 0.43f), new Color(0.48f, 0.49f, 0.51f), v / 0.4f);
                    // The figure: legs and body, and a head, standing on the floor at the centre.
                    float bodyHalfWidth = 0.075f;
                    if (Mathf.Abs(dx) < bodyHalfWidth && v > 0.2f && v < 0.5f) c = v > 0.36f ? new Color(0.16f, 0.17f, 0.14f) : new Color(0.3f, 0.34f, 0.2f);
                    float hx = dx / 0.05f, hy = (v - 0.54f) / 0.04f;
                    if (hx * hx + hy * hy < 1f) c = new Color(0.62f, 0.47f, 0.38f);
                    pixels[y * size + x] = c;
                }
            }
            return pixels;
        }

        /// <summary>How much of a pixel at <paramref name="offset"/> from a line's middle a line <paramref name="width"/> wide covers.</summary>
        static float Line(float offset, float width) => Mathf.Clamp01(width * 0.5f + 0.5f - offset);

        /// <summary>1 beyond <paramref name="from"/> along a line (both in the lens's radii), over a pixel's soft start.</summary>
        static float Beyond(float at, float from, float half) => Mathf.Clamp01((at - from) * half + 0.5f);

        static float Dot(float dx, float dy, float radius) => Mathf.Clamp01(radius + 0.5f - Mathf.Sqrt(dx * dx + dy * dy));

        static float Ring(float distance, float radius, float width) => Mathf.Clamp01(width * 0.5f + 0.5f - Mathf.Abs(distance - radius));

        /// <summary>A stroke from the centre along (<paramref name="ux"/>, <paramref name="uy"/>) for <paramref name="length"/>.</summary>
        static float Stroke(float dx, float dy, float ux, float uy, float length, float width)
        {
            float norm = Mathf.Sqrt(ux * ux + uy * uy);
            ux /= norm; uy /= norm;
            float along = dx * ux + dy * uy;
            float across = Mathf.Abs(-dx * uy + dy * ux);
            float inside = Mathf.Clamp01(along + 0.5f) * Mathf.Clamp01(length - along + 0.5f);
            return inside * Line(across, width);
        }

        static float Edge(float from, float to, float x)
        {
            float t = Mathf.Clamp01((x - from) / (to - from));
            return t * t * (3f - 2f * t);
        }

        static float Band(float x, float from, float to, float soft) =>
            Edge(from - soft, from + soft, x) * (1f - Edge(to - soft, to + soft, x));

        /// <summary><paramref name="colour"/> at <paramref name="alpha"/> over <paramref name="under"/>.</summary>
        static Color Over(Color under, Color colour, float alpha)
        {
            alpha = Mathf.Clamp01(alpha);
            float a = alpha + under.a * (1f - alpha);
            if (a <= 0f) return new Color(0f, 0f, 0f, 0f);
            float keep = under.a * (1f - alpha);
            return new Color((colour.r * alpha + under.r * keep) / a, (colour.g * alpha + under.g * keep) / a, (colour.b * alpha + under.b * keep) / a, a);
        }
    }
}
