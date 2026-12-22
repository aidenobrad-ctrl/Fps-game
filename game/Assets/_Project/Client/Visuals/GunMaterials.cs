using System.Collections.Generic;
using UnityEngine;
using Recoil.Shared.Cosmetics;

namespace Recoil.Client.Visuals
{
    /// <summary>
    /// The materials the guns are drawn with. Each gun has pictures of its own, painted from its
    /// real finishes by art/blender/make_guns.py and kept beside its model (Resources/Models/Weapons):
    ///
    ///   [id]Albedo  its colours: blued steel, worn edges, wood, polymer, engraving
    ///   [id]Mask    red how metallic, green the shade in its corners, alpha how smooth
    ///   [id]Normal  its relief: grain, chequering, rounded edges
    ///   [id]Shade   its wear and dirt alone, in grey
    ///
    /// The factory finish is the pictures as they are. A skin covers the main surfaces in its
    /// pattern and the grips and controls in its darker colour, laid over Shade, so the wear and
    /// the engraving still show through; bare steel, brass and glass stay as they are.
    ///
    /// The material assets these start from (Resources/Materials/GunLit, GunSkin and GunPattern)
    /// are what keep their shader variants in a built game. One material is made per gun, zone and
    /// skin, and shared.
    /// </summary>
    public static class GunMaterials
    {
        /// <summary>Where the guns' models and pictures are, under Resources/Models: a set of the <see cref="ModelLibrary"/> each.</summary>
        public const string Folder = "Weapons/";
        /// <summary>How often a skin's pattern repeats, per metre of gun.</summary>
        public const float PatternRepeatsPerMetre = 4f;
        /// <summary>How bright the Shade pictures are where nothing is worn or dirty; a skin's colour is divided by it.</summary>
        const float ShadeGrey = 0.74f;

        sealed class Pictures
        {
            public Texture2D Albedo, Mask, Normal, Shade;
        }

        static readonly Dictionary<string, Pictures> Loaded = new Dictionary<string, Pictures>();
        static readonly Dictionary<string, Material> Made = new Dictionary<string, Material>();
        static Material _lit, _skin, _pattern;
        static bool _basesLooked;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics()
        {
            Loaded.Clear();
            Made.Clear();
            _lit = _skin = _pattern = null;
            _basesLooked = false;
        }

        /// <summary>A sight's dots and reticles, on a gun in its factory finish: tritium green.</summary>
        public static readonly Color SightGlow = new Color(0.55f, 1f, 0.6f);

        /// <summary>
        /// The material for one zone of a gun, in a skin (null or a factory one for the gun's own
        /// finish), or null if the gun has no pictures: the caller then uses plain colours.
        /// </summary>
        /// <param name="patternScale">The mesh's <see cref="ModelMesh.PatternScale"/>, so that a pattern comes out the same size on every gun.</param>
        public static Material For(string gun, ModelZone zone, CosmeticItem skin, float patternScale)
        {
            Pictures pictures = PicturesOf(gun);
            if (pictures == null) return null;
            bool factory = skin == null || skin.Factory;
            switch (zone)
            {
                case ModelZone.Glow: return factory ? GreyboxMaterials.Unlit(SightGlow) : LookMaterials.SkinAccent(skin);
                case ModelZone.Metal: return Factory(gun, pictures);
                default: return factory ? Factory(gun, pictures) : Skinned(gun, pictures, skin, zone == ModelZone.Dark, patternScale);
            }
        }

        /// <summary>Loads a gun's pictures ahead of time, so that drawing it first does not stall a frame.</summary>
        public static void Preload(string gun) => PicturesOf(gun);

        static Pictures PicturesOf(string gun)
        {
            if (Loaded.TryGetValue(gun, out Pictures known)) return known;
            string path = "Models/" + Folder + gun;
            var pictures = new Pictures
            {
                Albedo = Resources.Load<Texture2D>(path + "Albedo"),
                Mask = Resources.Load<Texture2D>(path + "Mask"),
                Shade = Resources.Load<Texture2D>(path + "Shade"),
            };
            LoadBases();
            if (pictures.Albedo == null || pictures.Mask == null || pictures.Shade == null || _lit == null) pictures = null;
            else pictures.Normal = ModelMaterials.NormalMap(path + "Normal");
            Loaded[gun] = pictures;
            return pictures;
        }

        static Material Factory(string gun, Pictures pictures)
        {
            if (Made.TryGetValue(gun, out Material cached) && cached != null) return cached;
            var material = new Material(_lit) { name = "Gun " + gun };
            GreyboxMaterials.SetColor(material, Color.white);
            material.SetTexture("_BaseMap", pictures.Albedo);
            material.SetTexture("_MetallicGlossMap", pictures.Mask);
            material.SetTexture("_OcclusionMap", pictures.Mask);
            material.SetFloat("_Smoothness", 1f);
            Relief(material, pictures);
            Made[gun] = material;
            return material;
        }

        static Material Skinned(string gun, Pictures pictures, CosmeticItem skin, bool dark, float patternScale)
        {
            bool plain = dark || skin.Pattern == PatternKind.Plain || _pattern == null || patternScale <= 0f;
            float repeats = PatternRepeatsPerMetre * patternScale;
            string key = gun + (dark ? ":dark:" : ":body:") + (int)skin.Pattern + ":" + ColorUtility.ToHtmlStringRGB(skin.Color) + ":" +
                         ColorUtility.ToHtmlStringRGB(skin.Second) + ":" + Mathf.RoundToInt(skin.Shine * 20f) + (plain ? "" : ":" + Mathf.RoundToInt(repeats * 100f));
            if (Made.TryGetValue(key, out Material cached) && cached != null) return cached;

            var material = new Material(plain ? _skin : _pattern) { name = "Gun " + key };
            float shine = dark ? skin.Shine * 0.6f : skin.Shine;
            Color paint = !plain ? Color.white : dark ? Color.Lerp(skin.Color, Color.black, 0.45f) : skin.Color;
            GreyboxMaterials.SetColor(material, Brighter(paint));
            material.SetTexture("_BaseMap", pictures.Shade);
            material.SetTexture("_OcclusionMap", pictures.Mask);
            material.SetFloat("_Metallic", shine * 0.85f);
            material.SetFloat("_Smoothness", Mathf.Lerp(0.3f, 0.9f, shine));
            if (!plain)
            {
                material.SetTexture("_DetailAlbedoMap", LookMaterials.DetailTexture(skin.Pattern, skin.Color, skin.Second));
                material.SetTextureScale("_DetailAlbedoMap", new Vector2(repeats, repeats));
                material.SetFloat("_DetailAlbedoMapScale", 1f);
            }
            Relief(material, pictures);
            Made[key] = material;
            return material;
        }

        /// <summary>A colour brighter by as much as the Shade picture darkens it, so a clean surface comes out as the colour itself.</summary>
        static Color Brighter(Color colour)
        {
            Color linear = colour.linear * (1f / ShadeGrey);
            linear.a = 1f;
            return linear.gamma;
        }

        static void Relief(Material material, Pictures pictures)
        {
            material.SetTexture("_BumpMap", pictures.Normal);
            if (pictures.Normal == null) material.DisableKeyword("_NORMALMAP");
        }

        static void LoadBases()
        {
            if (_basesLooked) return;
            _basesLooked = true;
            // (These are URP's lit shader; on the Built-in pipeline the guns keep to plain colours.)
            if (UnityEngine.Rendering.GraphicsSettings.currentRenderPipeline == null) return;
            _lit = ModelMaterials.Usable(Resources.Load<Material>("Materials/GunLit"));
            _skin = ModelMaterials.Usable(Resources.Load<Material>("Materials/GunSkin"));
            _pattern = ModelMaterials.Usable(Resources.Load<Material>("Materials/GunPattern"));
            if (_skin == null) _lit = null;
        }
    }
}
