using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using Recoil.Shared.Combat;
using Recoil.Shared.Cosmetics;
using Recoil.Shared.Loadouts;
using Recoil.Shared.Match;

namespace Recoil.Client.Visuals
{
    /// <summary>
    /// Dresses a character body in a <see cref="CharacterLook"/>. The body is the Blender-made
    /// soldier (<see cref="SoldierView"/>): the uniform in its colour and pattern, the plate
    /// carrier, pads, helmet and pack in the gear colour, the face and neck in the skin tone,
    /// and the chosen headgear and back item from the "Gear" models. Over all that goes the
    /// armor they wear, layer by layer; an armored helmet takes the place of their own headgear.
    /// If the model files are missing, the hitbox shapes themselves are coloured instead.
    ///
    /// Everything added here is for looking at only. It has no colliders, so it can never be
    /// hit or block a shot, and nobody is harder or easier to hit for what they wear. Team
    /// armbands (blue for a teammate, red for anyone else) are on every outfit, so a player
    /// can always be told apart from the other side.
    /// </summary>
    public sealed class CharacterLookView
    {
        public const string GearSet = "Gear";

        readonly SoldierView _soldier;
        readonly Wounds _wounds;
        readonly ShadowCastingMode _shadows;
        readonly List<(MeshRenderer Renderer, HitZone Zone)> _boxes = new List<(MeshRenderer, HitZone)>();
        readonly List<Material> _owned = new List<Material>();
        readonly List<GameObject> _worn = new List<GameObject>();
        Material _uniform, _gear, _plate, _skin, _lips;
        Color _uniformTint = Color.white, _gearBase = Color.white, _skinBase = Color.white;
        CharacterLook _shown;
        static readonly ArmorData NoArmor = new ArmorData();
        ArmorData _armor = NoArmor;

        /// <summary>
        /// How much further back a pack hangs for each number of layers on the chest, in metres:
        /// off the plate on the back, and off the ridge down it.
        /// </summary>
        static readonly float[] PackLift = { 0f, 0f, 0.026f, 0.05f };

        /// <summary>The animated soldier, or null when the model files are missing and the simple shapes are shown.</summary>
        public SoldierView Soldier => _soldier;

        public CharacterLookView(UnityCharacterBody body) : this(body.Root, body, ShadowCastingMode.On) { }

        /// <summary>
        /// A soldier with no hitboxes to stand in for: the player's own body, seen from inside it.
        /// If the model files are missing nothing is shown at all.
        /// </summary>
        /// <param name="shadows">Off for a body that is seen but casts no shadow, ShadowsOnly for one that is only a shadow.</param>
        public CharacterLookView(Transform parent, ShadowCastingMode shadows) : this(parent, null, shadows) { }

        CharacterLookView(Transform parent, UnityCharacterBody body, ShadowCastingMode shadows)
        {
            _shadows = shadows;
            if (SoldierView.Available)
            {
                try
                {
                    _soldier = new SoldierView(parent, castShadows: shadows != ShadowCastingMode.Off);
                    if (shadows != ShadowCastingMode.On) _soldier.SetShadowCasting(shadows);
                }
                catch (System.Exception e)
                {
                    // The model is only a picture: fall back to the simple shapes, and say once why.
                    _soldier = null;
                    ReportOnce("the soldier model could not be built", e);
                }
            }
            if (_soldier == null && body != null)
            {
                foreach (UnityCharacterBody.Part part in body.Parts)
                {
                    GameObject go = part.Transform.gameObject;
                    // (A missing component compares equal to null but is not null to ??, so test it.)
                    MeshFilter filter = go.GetComponent<MeshFilter>();
                    if (filter == null) filter = go.AddComponent<MeshFilter>();
                    filter.sharedMesh = GreyboxKit.PrimitiveMesh(part.Round ? PrimitiveType.Sphere : PrimitiveType.Cube);
                    MeshRenderer renderer = go.GetComponent<MeshRenderer>();
                    if (renderer == null) renderer = go.AddComponent<MeshRenderer>();
                    _boxes.Add((renderer, part.Zone));
                }
            }
            if (_soldier != null && shadows != ShadowCastingMode.ShadowsOnly) _wounds = new Wounds(_soldier);
            Apply(new CharacterLook());
        }

        /// <summary>Dresses the body, and puts on its armor (none for null). Asking again for what is already shown does nothing.</summary>
        public void Apply(CharacterLook look, ArmorData armor = null)
        {
            look = look ?? new CharacterLook();
            armor = armor ?? NoArmor;
            if (ReferenceEquals(look, _shown) && armor.Same(_armor)) return;
            _shown = look;
            _armor = armor.Clone();

            CosmeticItem uniform = look.Item(CosmeticSlot.SuitColor), gear = look.Item(CosmeticSlot.TrimColor);
            CosmeticItem pattern = look.Item(CosmeticSlot.Pattern), skin = look.Item(CosmeticSlot.Skin);
            _uniformTint = pattern.Pattern == PatternKind.Plain ? uniform.Color : Color.white;
            _gearBase = gear.Color;
            // The soldier's face is painted: its material takes a tint that brings the paint to this tone.
            _skinBase = _soldier != null ? ModelMaterials.SkinTint(skin.Color) : skin.Color;

            // Each view has its own copies, so a hit flash on one player does not light up another.
            Release();
            try
            {
                _uniform = Own(ModelMaterials.Cloth(pattern.Pattern, uniform.Color, Shade(uniform.Color, gear.Color)));
                _gear = Own(ModelMaterials.Cloth(PatternKind.Plain, gear.Color, gear.Color));
                _plate = Keep(ModelMaterials.Lit(ModelMaterials.PlateColor(gear.Color)));
                _skin = Keep(ModelMaterials.Lit(_skinBase));
                if (_soldier != null) ModelMaterials.TextureSkin(_skin);
            }
            catch (System.Exception e)
            {
                // Plain colours rather than nothing.
                ReportOnce("the uniform's materials could not be made", e);
                _uniformTint = uniform.Color;
                _skinBase = skin.Color;
                _uniform = Own(GreyboxMaterials.Flat(uniform.Color));
                _gear = Own(GreyboxMaterials.Flat(gear.Color));
                _plate = Own(GreyboxMaterials.Flat(ModelMaterials.PlateColor(gear.Color)));
                _skin = Own(GreyboxMaterials.Flat(skin.Color));
            }
            _lips = Own(GreyboxMaterials.Flat(Lips(skin.Color)));
            // Cloth is matte, gear a little less so, painted plates catch the light, skin has a soft sheen.
            ModelMaterials.Tune(_uniform, 0f, 0.14f);
            ModelMaterials.Tune(_gear, 0f, 0.24f);
            ModelMaterials.Tune(_plate, 0.25f, 0.44f);
            ModelMaterials.Tune(_skin, 0f, 0.36f);
            ModelMaterials.Tune(_lips, 0f, 0.45f);

            if (_soldier == null)
            {
                foreach ((MeshRenderer renderer, HitZone zone) in _boxes)
                    renderer.sharedMaterial = zone == HitZone.Head ? _skin : zone == HitZone.Limb ? _gear : _uniform;
                return;
            }

            _soldier.SetMaterials(_uniform, _gear, _plate, _skin, _lips);
            _soldier.WearArmor(_armor);
            foreach (GameObject worn in _worn)
            {
                if (worn != null) Object.Destroy(worn);
            }
            _worn.Clear();
            // An armored helmet is worn instead of anything else on the head.
            bool ownHeadgear = _armor.head == 0 || ModelLibrary.Get(SoldierView.ArmorSet, SoldierView.ArmorModel(ArmorArea.Head, 1)) == null;
            if (ownHeadgear)
            {
                var headgear = (HeadgearKind)look.Item(CosmeticSlot.Headgear).Shape;
                string hair = HairShows(headgear) ? HairModel((HairKind)look.Item(CosmeticSlot.Hair).Shape) : null;
                if (hair != null) Wear(hair, "Head", 0f);
                foreach (string model in HeadgearModels(headgear)) Wear(model, "Head", 0f);
            }
            var backItem = (BackKind)look.Item(CosmeticSlot.Back).Shape;
            string back = BackModel(backItem);
            if (back != null) Wear(back, "Torso", backItem == BackKind.Scarf ? 0f : PackLift[_armor.chest]);
            _wounds?.Prepare();
        }

        /// <summary>The models that make up a piece of headgear (the hairstyle is worn as well where <see cref="HairShows"/> says).</summary>
        public static string[] HeadgearModels(HeadgearKind kind)
        {
            switch (kind)
            {
                case HeadgearKind.Cap: return new[] { "Cap" };
                case HeadgearKind.Helmet: return new[] { "Helmet" };
                case HeadgearKind.Beanie: return new[] { "Beanie" };
                case HeadgearKind.Headset: return new[] { "Headset" };
                case HeadgearKind.Boonie: return new[] { "Boonie" };
                case HeadgearKind.HelmetHeadset: return new[] { "Helmet", "HelmetHeadset" };
                case HeadgearKind.Bandana: return new[] { "Bandana" };
                default: return new string[0];
            }
        }

        /// <summary>Whether the hairstyle shows under this headgear: with nothing on, a headset or a bandana.</summary>
        public static bool HairShows(HeadgearKind kind) =>
            kind == HeadgearKind.None || kind == HeadgearKind.Headset || kind == HeadgearKind.Bandana;

        /// <summary>The model for a hairstyle, or null for none (shaved: the scalp's own stubble).</summary>
        public static string HairModel(HairKind kind)
        {
            switch (kind)
            {
                case HairKind.Buzz: return "HairBuzz";
                case HairKind.Shaved: return null;
                case HairKind.SidePart: return "HairSidePart";
                case HairKind.SlickBack: return "HairSlickBack";
                case HairKind.Mohawk: return "HairMohawk";
                case HairKind.Curly: return "HairCurly";
                case HairKind.Bun: return "HairBun";
                default: return "HairCrew";
            }
        }

        /// <summary>The model for a back item, or null for nothing.</summary>
        public static string BackModel(BackKind kind)
        {
            switch (kind)
            {
                case BackKind.AssaultPack: return "AssaultPack";
                case BackKind.HydrationPack: return "HydrationPack";
                case BackKind.RadioPack: return "RadioPack";
                case BackKind.Rucksack: return "Rucksack";
                case BackKind.BedrollPack: return "BedrollPack";
                case BackKind.Scarf: return "Scarf";
                default: return null;
            }
        }

        /// <param name="lift">How far back from its place to hang it, in metres.</param>
        void Wear(string name, string bone, float lift)
        {
            try
            {
                WearModel(name, bone, lift);
            }
            catch (System.Exception e)
            {
                ReportOnce("'" + name + "' could not be put on", e);
            }
        }

        static readonly HashSet<string> Reported = new HashSet<string>();

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() => Reported.Clear();

        /// <summary>Logs a failure to dress a soldier the first time it happens, with its cause; never again after that.</summary>
        static void ReportOnce(string what, System.Exception e)
        {
            if (!Reported.Add(what)) return;
            Debug.LogError("Recoil: " + what + "; the game carries on without it. The cause follows.");
            Debug.LogException(e);
        }

        void WearModel(string name, string bone, float lift)
        {
            ModelMesh model = ModelLibrary.Get(GearSet, name);
            if (model == null) return;
            var go = new GameObject(name);
            go.transform.SetParent(_soldier.Bone(bone), false);
            go.transform.localPosition = model.Pivot - _soldier.Pivot(bone) + Vector3.back * lift;
            MeshRenderer renderer = ModelLibrary.Attach(go, model, _soldier.ZoneMaterial, castShadows: _shadows != ShadowCastingMode.Off);
            if (_shadows == ShadowCastingMode.ShadowsOnly) renderer.shadowCastingMode = ShadowCastingMode.ShadowsOnly;
            // A hairstyle's strands, and any other maps the model was baked with.
            ModelMaterials.ApplyMaps(renderer, name, model.TexelScale);
            _worn.Add(go);
            _soldier.Hung(go, model, bone, model.Pivot + Vector3.back * lift);
        }

        /// <summary>Team armbands: blue for a teammate, red for an opponent, or plain (the preview, or nobody to tell apart).</summary>
        public void SetSide(bool show, bool friendly)
        {
            if (_soldier == null) return;
            _soldier.SetTeam(show ? GreyboxMaterials.Unlit(friendly ? new Color(0.25f, 0.6f, 1f) : new Color(1f, 0.25f, 0.2f)) : null);
        }

        /// <summary>0 for normal colours, 1 for white: the flash when a shot lands.</summary>
        public void Flash(float amount)
        {
            // A patterned uniform is tinted white already; brightening it means lifting the pattern towards white.
            GreyboxMaterials.SetColor(_uniform, Color.Lerp(_uniformTint, Color.white * 2f, amount));
            GreyboxMaterials.SetColor(_gear, Color.Lerp(_gearBase, Color.white, amount));
            GreyboxMaterials.SetColor(_plate, Color.Lerp(ModelMaterials.PlateColor(_gearBase), Color.white, amount));
            // The painted face is a mid grey, so its flash goes past white to show as bright.
            GreyboxMaterials.SetColor(_skin, Color.Lerp(_skinBase, _soldier != null ? Color.white * 1.6f : Color.white, amount));
        }

        /// <summary>Poses the soldier for how its player is moving. Nothing to do for the simple shapes.</summary>
        public void Animate(in SoldierMotion motion, float dt)
        {
            _soldier?.Animate(motion, dt);
            _wounds?.Tick(dt);
        }

        /// <summary>
        /// They were shot, here, by something going this way: it shows from now on (see
        /// <see cref="Wounds"/>). Nothing happens with blood turned off, or for the simple shapes.
        /// </summary>
        public void Wound(Vector3 point, Vector3 along, float size = 1f, bool armored = false, bool through = false)
        {
            if (_wounds == null || !Settings.GameSettings.Blood) return;
            try
            {
                _wounds.Add(point, along, size, armored, through);
            }
            catch (System.Exception e)
            {
                ReportOnce("a wound could not be shown", e);
            }
        }

        /// <summary>A new life: no wounds.</summary>
        public void Heal() => _wounds?.Clear();

        /// <summary>Kept for callers that pose the body and then ask the look to catch up; the soldier's gear moves with its bones.</summary>
        public void Follow() { }

        public void Destroy()
        {
            _wounds?.Clear();
            Release();
            _soldier?.Destroy();
        }

        // ------------------------------------------------------------------ helpers

        /// <summary>The pattern's second colour: a shade of the uniform, leaning a little towards the gear.</summary>
        static Color Shade(Color uniform, Color gear)
        {
            Color.RGBToHSV(uniform, out float h, out float s, out float v);
            Color darker = Color.HSVToRGB(h, s, v > 0.5f ? v - 0.28f : v + 0.18f);
            return Color.Lerp(darker, gear, 0.25f);
        }

        /// <summary>Lips: the skin a shade darker and redder.</summary>
        static Color Lips(Color skin) => new Color(skin.r * 0.86f, skin.g * 0.68f, skin.b * 0.66f);

        Material Own(Material shared) => Keep(new Material(shared));

        /// <summary>A material made for this view alone, destroyed with it.</summary>
        Material Keep(Material material)
        {
            _owned.Add(material);
            return material;
        }

        void Release()
        {
            foreach (Material material in _owned)
            {
                if (material != null) Object.Destroy(material);
            }
            _owned.Clear();
        }
    }
}
