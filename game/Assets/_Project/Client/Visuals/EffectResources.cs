using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;

namespace Recoil.Client.Visuals
{
    /// <summary>
    /// The textures and materials effects are drawn with. The textures are painted in code
    /// the first time they are needed (a soft glow, a spark streak, a puff of smoke, a star,
    /// a ring, a bullet hole, a scorch mark), so the project carries no image files for them.
    /// The materials use the game's own effect shader (Resources/Shaders/RecoilEffect).
    /// </summary>
    public static class EffectResources
    {
        public const string ShaderResource = "Shaders/RecoilEffect";

        /// <summary>
        /// How much brighter than white additive effects are drawn. Particle and line colours
        /// are stored in eight bits, so they cannot go above 1 themselves; the material lifts
        /// them, so fire and sparks catch the bloom.
        /// </summary>
        public const float Glow = 2.5f;
        static readonly int ColorId = Shader.PropertyToID("_Color");
        static readonly int SrcBlendId = Shader.PropertyToID("_SrcBlend");
        static readonly int DstBlendId = Shader.PropertyToID("_DstBlend");
        static readonly int ZTestId = Shader.PropertyToID("_ZTest");

        static Shader _shader;
        static bool _shaderChecked;
        static readonly Dictionary<(Texture2D, bool), Material> Materials = new Dictionary<(Texture2D, bool), Material>();
        static Texture2D _glow, _spark, _smoke, _star, _ring, _hole, _scorch, _guide, _zone, _chip, _drop;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics()
        {
            _shader = null;
            _shaderChecked = false;
            Materials.Clear();
            _glow = _spark = _smoke = _star = _ring = _hole = _scorch = _guide = _zone = _chip = _drop = null;
        }

        public static Texture2D Soft => _glow ? _glow : _glow = Paint("Fx Glow", 64, 64, (u, v) =>
        {
            float r = Radius(u, v);
            float a = Mathf.Clamp01(1f - r);
            return new Color(1f, 1f, 1f, a * a * a);
        });

        /// <summary>
        /// A guide line, for drawing with see-through blending: across it (v) a white core with a
        /// soft, faint dark edge, so it can be made out on a bright wall or the sky as well as on
        /// a dark floor; along it (u), the same all the way, for one steady line.
        /// </summary>
        public static Texture2D Guide => _guide ? _guide : _guide = Paint("Fx Guide", 4, 64, (u, v) =>
        {
            float y = Mathf.Abs(v * 2f - 1f);
            float core = 1f - Edge(0.36f, 0.6f, y);
            float edge = 1f - Edge(0.5f, 1f, y);
            float alpha = core + (1f - core) * 0.3f * edge;
            return new Color(core, core, core, alpha);
        });

        /// <summary>Where something will come to rest, seen from above: a ring, softly edged in black, and nothing in it but a dot.</summary>
        public static Texture2D Zone => _zone ? _zone : _zone = Paint("Fx Zone", 256, 256, (u, v) =>
        {
            float r = Radius(u, v);
            var c = new Color(0f, 0f, 0f, 0.35f * Mathf.Max(Band(r, 0.74f, 0.98f, 0.03f), Band(r, -1f, 0.2f, 0.03f)));
            c = Over(c, Color.white, Band(r, 0.81f, 0.91f, 0.012f));
            c = Over(c, Color.white, Band(r, -1f, 0.13f, 0.012f));
            return c;
        });

        public static Texture2D Spark => _spark ? _spark : _spark = Paint("Fx Spark", 64, 16, (u, v) =>
        {
            float x = Mathf.Abs(u * 2f - 1f), y = Mathf.Abs(v * 2f - 1f);
            float a = Mathf.Clamp01(1f - x * x) * Mathf.Exp(-y * y * 9f);
            return new Color(1f, 1f, 1f, a);
        });

        public static Texture2D Smoke => _smoke ? _smoke : _smoke = Paint("Fx Smoke", 64, 64, (u, v) =>
        {
            float r = Radius(u, v);
            float noise = 0.65f + 0.35f * Mathf.PerlinNoise(u * 5.3f + 11f, v * 5.3f + 7f) + 0.15f * (Mathf.PerlinNoise(u * 13f, v * 13f) - 0.5f);
            float a = Mathf.Clamp01((1f - r) * 1.4f) * noise;
            return new Color(1f, 1f, 1f, Mathf.Clamp01(a * a));
        });

        public static Texture2D Star => _star ? _star : _star = Paint("Fx Star", 64, 64, (u, v) =>
        {
            float x = Mathf.Abs(u * 2f - 1f), y = Mathf.Abs(v * 2f - 1f);
            float r = Mathf.Sqrt(x * x + y * y);
            float core = Mathf.Clamp01(1f - r * 1.8f);
            float rays = Mathf.Exp(-x * 14f) * (1f - y) + Mathf.Exp(-y * 14f) * (1f - x);
            float a = Mathf.Clamp01(core * core * 1.5f + rays * 0.9f) * Mathf.Clamp01(1f - r);
            return new Color(1f, 1f, 1f, a);
        });

        public static Texture2D Ring => _ring ? _ring : _ring = Paint("Fx Ring", 128, 128, (u, v) =>
        {
            float r = Radius(u, v);
            float a = Mathf.Exp(-Mathf.Pow((r - 0.85f) * 9f, 2f));
            return new Color(1f, 1f, 1f, a);
        });

        public static Texture2D Hole => _hole ? _hole : _hole = Paint("Fx Hole", 64, 64, (u, v) =>
        {
            float r = Radius(u, v);
            float rough = 0.12f * (Mathf.PerlinNoise(u * 9f + 3f, v * 9f + 5f) - 0.5f);
            float hole = r < 0.22f + rough ? 1f : 0f;
            float rim = Mathf.Clamp01(1f - (r - 0.22f) / 0.55f) * 0.6f;
            float a = Mathf.Max(hole, rim * rim);
            float shade = hole > 0f ? 0.04f : 0.18f;
            return new Color(shade, shade, shade * 1.05f, a);
        });

        /// <summary>A bit knocked off something: a small solid shape with uneven, straight sides.</summary>
        public static Texture2D Chip => _chip ? _chip : _chip = Paint("Fx Chip", 32, 32, (u, v) =>
        {
            float x = u * 2f - 1f, y = v * 2f - 1f;
            // Inside five uneven sides.
            float inside = 1f;
            for (int i = 0; i < 5; i++)
            {
                float angle = i * 1.2566f + 0.35f * Mathf.Sin(i * 2.7f), reach = 0.52f + 0.24f * Mathf.Sin(i * 4.1f + 1f);
                inside = Mathf.Min(inside, reach - (x * Mathf.Cos(angle) + y * Mathf.Sin(angle)));
            }
            float shade = 0.72f + 0.28f * Mathf.Clamp01(0.5f + 0.5f * (y - x));
            return new Color(shade, shade, shade, Mathf.Clamp01(inside * 14f));
        });

        /// <summary>A drop of something wet: solid nearly to its edge.</summary>
        public static Texture2D Drop => _drop ? _drop : _drop = Paint("Fx Drop", 32, 32, (u, v) =>
            new Color(1f, 1f, 1f, Mathf.Clamp01((1f - Radius(u, v)) * 3.5f)));

        /// <summary>Soot: black in the middle, and thrown out in streaks of every length.</summary>
        public static Texture2D Scorch => _scorch ? _scorch : _scorch = Paint("Fx Scorch", 256, 256, (u, v) =>
        {
            float x = u * 2f - 1f, y = v * 2f - 1f, r = Mathf.Sqrt(x * x + y * y);
            // Read round a circle, so that the streaks meet up where they started.
            float cx = r > 1e-4f ? x / r : 1f, cy = r > 1e-4f ? y / r : 0f;
            float streak = Mathf.PerlinNoise(cx * 7f + 20f, cy * 7f + 20f) * 0.6f + Mathf.PerlinNoise(cx * 17f + 40f, cy * 17f + 40f) * 0.4f;
            float blotch = Mathf.PerlinNoise(u * 9f + 1f, v * 9f + 2f) - 0.5f, grain = Mathf.PerlinNoise(u * 46f + 5f, v * 46f + 9f) - 0.5f;
            float reach = 0.34f + 0.72f * streak;
            float a = Mathf.Clamp01(1f - r / reach + 0.3f * blotch);
            a = a * a * (3f - 2f * a) * (0.86f + 0.5f * grain) * (1f - Edge(0.85f, 1f, r));
            return new Color(0.035f, 0.032f, 0.03f, Mathf.Clamp01(a * 0.88f));
        });

        /// <summary>A shared material that adds light: fire, sparks, flashes, tracers.</summary>
        public static Material Additive(Texture2D texture) => Get(texture, additive: true);

        /// <summary>A shared material that is see-through: smoke, decals.</summary>
        public static Material Alpha(Texture2D texture) => Get(texture, additive: false);

        /// <summary>
        /// A new see-through material for a guide (the throw arc), the caller's own to tint,
        /// slide the texture of, and destroy. <paramref name="behindWalls"/> draws it only where
        /// something is in front of it, for a faint copy that shows through walls.
        /// </summary>
        public static Material GuideMaterial(Texture2D texture, bool behindWalls)
        {
            var material = new Material(Get(texture, additive: false)) { name = "Guide " + texture.name + (behindWalls ? " (behind walls)" : "") };
            if (material.HasProperty(ZTestId))
                material.SetFloat(ZTestId, (float)(behindWalls ? CompareFunction.Greater : CompareFunction.LessEqual));
            // After the other effects, so smoke and sparks do not cover it.
            material.renderQueue = (int)RenderQueue.Transparent + (behindWalls ? 20 : 30);
            return material;
        }

        /// <summary>Sets a material's tint, whichever shader it ended up with.</summary>
        public static void Tint(Material material, Color color)
        {
            if (material.HasProperty(ColorId)) material.SetColor(ColorId, color);
            GreyboxMaterials.SetColor(material, color);
        }

        public static int ColorProperty => ColorId;

        static Material Get(Texture2D texture, bool additive)
        {
            var key = (texture, additive);
            if (Materials.TryGetValue(key, out Material cached) && cached != null) return cached;

            Shader shader = EffectShader();
            Material material;
            if (shader != null)
            {
                material = new Material(shader) { name = "Fx " + texture.name + (additive ? " (add)" : " (alpha)") };
                material.mainTexture = texture;
                material.SetFloat(SrcBlendId, (float)BlendMode.SrcAlpha);
                material.SetFloat(DstBlendId, (float)(additive ? BlendMode.One : BlendMode.OneMinusSrcAlpha));
                material.renderQueue = (int)RenderQueue.Transparent + (additive ? 10 : 0);
                if (additive) material.SetColor(ColorId, new Color(Glow, Glow, Glow, 1f));
            }
            else
            {
                // No effect shader: plain unlit colour rather than nothing, or pink.
                material = new Material(GreyboxMaterials.Unlit(Color.white));
            }
            Materials[key] = material;
            return material;
        }

        static Shader EffectShader()
        {
            if (_shaderChecked) return _shader;
            _shaderChecked = true;
            Shader shader = Resources.Load<Shader>(ShaderResource);
            if (shader == null) shader = Shader.Find("Recoil/Effect");
            if (shader != null && !shader.isSupported) shader = null;
            if (shader == null) Debug.LogWarning("Recoil: the effects shader (" + ShaderResource + ") is missing or unsupported; effects will be drawn plainly.");
            _shader = shader;
            return shader;
        }

        static float Radius(float u, float v)
        {
            float x = u * 2f - 1f, y = v * 2f - 1f;
            return Mathf.Sqrt(x * x + y * y);
        }

        /// <summary>0 below <paramref name="from"/>, 1 above <paramref name="to"/>, and a smooth S between.</summary>
        static float Edge(float from, float to, float x)
        {
            float t = Mathf.Clamp01((x - from) / (to - from));
            return t * t * (3f - 2f * t);
        }

        /// <summary>1 between two values of <paramref name="x"/>, 0 outside, over a soft edge either side.</summary>
        static float Band(float x, float from, float to, float soft) =>
            Edge(from - soft, from + soft, x) * (1f - Edge(to - soft, to + soft, x));

        /// <summary>Paints <paramref name="colour"/> at <paramref name="alpha"/> over <paramref name="under"/>.</summary>
        static Color Over(Color under, Color colour, float alpha)
        {
            float a = alpha + under.a * (1f - alpha);
            if (a <= 0f) return new Color(0f, 0f, 0f, 0f);
            Color mixed = (colour * alpha + under * under.a * (1f - alpha)) / a;
            mixed.a = a;
            return mixed;
        }

        static Texture2D Paint(string name, int width, int height, System.Func<float, float, Color> pixel)
        {
            var pixels = new Color32[width * height];
            for (int y = 0; y < height; y++)
            {
                for (int x = 0; x < width; x++)
                    pixels[y * width + x] = pixel((x + 0.5f) / width, (y + 0.5f) / height);
            }
            var texture = new Texture2D(width, height, TextureFormat.RGBA32, true)
            {
                name = name,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Bilinear,
            };
            texture.SetPixels32(pixels);
            texture.Apply(true, true);
            return texture;
        }
    }
}
