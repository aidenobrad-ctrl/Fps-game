using UnityEngine;
using UnityEngine.Rendering;
using Recoil.Client.Visuals;
using Recoil.Shared.Loadouts;
using Recoil.Shared.Simulation;
using Recoil.Shared.Weapons;

namespace Recoil.Client.Player
{
    /// <summary>
    /// Where a grenade will go, drawn while it is in hand. It shows from the moment the throw
    /// button is pressed: through a tap's wind-up, and for as long as the button is held, while
    /// the throw waits to be let go (see <see cref="UtilityBelt"/>).
    ///
    /// The line comes out of the grenade in your hand (<see cref="HeldThrowable"/>) and eases
    /// into the true path over its first few metres; with no hand to show, it starts low and
    /// to the right, where the hand would be. It is a bright line edged in black, so it reads on a pale wall or the sky as well
    /// as on a dark floor. It is as thick on screen near as far, and brighter pulses run along
    /// it towards where it lands. There the blast is marked on the surface it lands on: its
    /// area lightly filled, its edge a bold rim, its centre a dot. Whatever of it is behind a
    /// wall shows faintly through, so a throw over cover can still be aimed. It is dimmer
    /// through a tap's wind-up and full strength once held and aimed.
    ///
    /// The path is worked out with the same steps as the grenade itself
    /// (<see cref="ProjectileSystem.Predict"/>), from the eye along the view tilted up by the
    /// item's toss, as the throw is made: bounces off walls and floors, rolling to rest, and
    /// the fuse. People are not in its way, though they may be in the grenade's.
    /// </summary>
    [DefaultExecutionOrder(60)]
    public sealed class ThrowArc : MonoBehaviour
    {
        /// <summary>The line starts this far from the eye, so it is never drawn in the player's face...</summary>
        const float SkipNear = 0.7f;
        /// <summary>...and fades in over this much more.</summary>
        const float FadeIn = 1.2f;
        /// <summary>From the grenade in hand: the true path from about as far out as the hand, and a quick fade, so the line comes out of the grenade.</summary>
        const float SkipNearHand = 0.35f, FadeInHand = 0.12f;
        const float Spacing = 0.2f;
        /// <summary>
        /// The line starts from the throwing hand (with no hand shown, this far right of and below
        /// the eye) and eases into the true path over at least the first few metres, or over most
        /// of a long throw, so it rounds over the top rather than bending sharply. Seen from the
        /// eye a throw straight ahead is end on, one stroke up the screen; from the hand it sweeps
        /// up and out where it can be seen. It always ends exactly where the throw does.
        /// </summary>
        const float HandRight = 0.2f, HandDown = 0.2f, HandEase = 4f, HandEaseShare = 0.6f;
        /// <summary>How thick the line is for each metre away: about nine pixels at 1080p, whatever the distance.</summary>
        const float WidthPerMetre = 0.013f;
        const float MinWidth = 0.0045f, MaxWidth = 0.4f;
        const int WidthKeys = 8;
        /// <summary>One pulse along the line every this many metres, running at this many metres a second.</summary>
        const float PulseLength = 0.9f, PulseSpeed = 3.5f;
        /// <summary>How strongly what is behind a wall shows through.</summary>
        const float ThroughWalls = 0.35f;
        /// <summary>Through a tap's wind-up the guide is this strong; held and aimed, full.</summary>
        const float WindingUp = 0.65f;

        static readonly Color LineColour = new Color(1f, 0.95f, 0.7f);
        static readonly Color BlastColour = new Color(1f, 0.42f, 0.2f);

        LocalPlayerController _player;
        HeldThrowable _held;
        LineRenderer _line, _lineHidden;
        MeshRenderer _zone, _zoneHidden;
        Material _lineMaterial, _lineHiddenMaterial, _zoneMaterial, _zoneHiddenMaterial;
        Mesh _quad;
        readonly Vector3[] _path = new Vector3[480];
        readonly Vector3[] _drawn = new Vector3[256];
        readonly AnimationCurve _width = Evenly(WidthKeys, MinWidth);
        readonly Gradient _fade = new Gradient();
        readonly GradientColorKey[] _fadeColours = { new GradientColorKey(LineColour, 0f), new GradientColorKey(LineColour, 1f) };
        readonly GradientAlphaKey[] _fadeAlphas = new GradientAlphaKey[3];
        float _pulse;
        float _shownStrength = -1f;

        /// <summary>A curve of <paramref name="keys"/> keys evenly along it, all at <paramref name="value"/>: each key keeps its time, only its value moves.</summary>
        static AnimationCurve Evenly(int keys, float value)
        {
            var frames = new Keyframe[keys];
            for (int k = 0; k < keys; k++) frames[k] = new Keyframe(k / (float)(keys - 1), value);
            return new AnimationCurve(frames);
        }

        /// <param name="held">The grenade in the player's hand, for the line to start at; may be null.</param>
        public static ThrowArc Attach(LocalPlayerController player, HeldThrowable held)
        {
            if (player == null) return null;
            var arc = player.gameObject.AddComponent<ThrowArc>();
            arc._player = player;
            arc._held = held;
            return arc;
        }

        void Awake()
        {
            _lineMaterial = EffectResources.GuideMaterial(EffectResources.Guide, behindWalls: false);
            _lineHiddenMaterial = EffectResources.GuideMaterial(EffectResources.Guide, behindWalls: true);
            _zoneMaterial = EffectResources.GuideMaterial(EffectResources.Zone, behindWalls: false);
            _zoneHiddenMaterial = EffectResources.GuideMaterial(EffectResources.Zone, behindWalls: true);
            _line = Line("Throw Arc", _lineMaterial);
            _lineHidden = Line("Throw Arc (behind walls)", _lineHiddenMaterial);
            _quad = Quad();
            _zone = Zone("Throw Landing", _zoneMaterial);
            _zoneHidden = Zone("Throw Landing (behind walls)", _zoneHiddenMaterial);
        }

        static LineRenderer Line(string name, Material material)
        {
            // In the world, not under the player: it is laid out in world space each frame.
            var line = new GameObject(name).AddComponent<LineRenderer>();
            line.useWorldSpace = true;
            line.alignment = LineAlignment.View;
            // Stretched once along it; the material's tiling repeats the pulses by length.
            line.textureMode = LineTextureMode.Stretch;
            line.sharedMaterial = material;
            line.shadowCastingMode = ShadowCastingMode.Off;
            line.receiveShadows = false;
            line.numCapVertices = 4;
            line.numCornerVertices = 2;
            line.positionCount = 0;
            line.enabled = false;
            return line;
        }

        MeshRenderer Zone(string name, Material material)
        {
            var go = new GameObject(name);
            go.AddComponent<MeshFilter>().sharedMesh = _quad;
            var renderer = go.AddComponent<MeshRenderer>();
            renderer.sharedMaterial = material;
            renderer.shadowCastingMode = ShadowCastingMode.Off;
            renderer.receiveShadows = false;
            renderer.enabled = false;
            return renderer;
        }

        /// <summary>A flat square from -1 to 1 across x and z, facing up.</summary>
        static Mesh Quad()
        {
            var mesh = new Mesh { name = "Throw Landing" };
            mesh.vertices = new[] { new Vector3(-1f, 0f, -1f), new Vector3(-1f, 0f, 1f), new Vector3(1f, 0f, 1f), new Vector3(1f, 0f, -1f) };
            mesh.uv = new[] { new Vector2(0f, 0f), new Vector2(0f, 1f), new Vector2(1f, 1f), new Vector2(1f, 0f) };
            mesh.normals = new[] { Vector3.up, Vector3.up, Vector3.up, Vector3.up };
            mesh.triangles = new[] { 0, 1, 2, 0, 2, 3 };
            mesh.RecalculateBounds();
            return mesh;
        }

        void LateUpdate()
        {
            UtilityBelt belt = _player != null && _player.Simulation != null ? _player.Utilities : null;
            int slot = belt != null ? belt.ThrowingSlot : -1;
            UtilityDefinition item = slot >= 0 ? belt.GetItem(slot) : null;
            if (item == null || item.projectile == null || !_player.Alive || !_player.isActiveAndEnabled)
            {
                Show(false);
                return;
            }

            // From the eye, along the view tipped up by the item's toss: as the throw is made.
            Vector3 eye = _player.ViewFeet + Vector3.up * _player.ViewEyeHeight;
            Vector3 direction = AimMath.Direction(_player.ViewYaw, _player.ViewPitch - item.tossPitch);
            int count = ProjectileSystem.Predict(eye, direction, item.projectile, _path, out Vector3 end, out Vector3 normal);
            bool inHand = _held != null && _held.Showing;
            int drawn = ThrowArcPath.Even(_path, count, end, eye, inHand ? SkipNearHand : SkipNear, Spacing, _drawn, out float length);
            if (drawn < 2)
            {
                Show(false);
                return;
            }
            // Out of the grenade in the hand, or from where the hand would be.
            Vector3 hand;
            if (inHand)
            {
                hand = _held.LineStart - _drawn[0];
            }
            else
            {
                Vector3 forward = AimMath.Direction(_player.ViewYaw, _player.ViewPitch);
                Vector3 right = Vector3.Cross(Vector3.up, forward).normalized;
                hand = right * HandRight - Vector3.Cross(forward, right) * HandDown;
            }
            ThrowArcPath.Ease(_drawn, drawn, length, hand, Mathf.Max(HandEase, length * HandEaseShare));

            float strength = belt.IsAiming ? 1f : WindingUp;
            LayOutLine(eye, drawn, length, strength, inHand ? FadeInHand : FadeIn);
            LayOutZone(item.projectile, end, normal, strength);
            Show(true);
        }

        void LayOutLine(Vector3 eye, int drawn, float length, float strength, float fadeIn)
        {
            _line.positionCount = drawn;
            _line.SetPositions(_drawn);
            _lineHidden.positionCount = drawn;
            _lineHidden.SetPositions(_drawn);

            // As thick on screen near as far: the width at a few points along it, from how far each is.
            for (int k = 0; k < WidthKeys; k++)
            {
                float along = k / (float)(WidthKeys - 1);
                Vector3 point = _drawn[Mathf.RoundToInt(along * (drawn - 1))];
                float width = Mathf.Clamp(Vector3.Distance(eye, point) * WidthPerMetre, MinWidth, MaxWidth);
                _width.MoveKey(k, new Keyframe(along, width));
            }
            _line.widthCurve = _width;
            _lineHidden.widthCurve = _width;

            // Fading in from just in front of the player, then full strength to where it ends.
            float faded = Mathf.Clamp(fadeIn / length, 0.01f, 0.5f);
            _fadeAlphas[0] = new GradientAlphaKey(0f, 0f);
            _fadeAlphas[1] = new GradientAlphaKey(1f, faded);
            _fadeAlphas[2] = new GradientAlphaKey(1f, 1f);
            _fade.SetKeys(_fadeColours, _fadeAlphas);
            _line.colorGradient = _fade;
            _lineHidden.colorGradient = _fade;

            // The pulses: one every PulseLength metres, running towards the end.
            _pulse = Mathf.Repeat(_pulse - Time.deltaTime * PulseSpeed / PulseLength, 1f);
            var tiling = new Vector2(length / PulseLength, 1f);
            var offset = new Vector2(_pulse, 0f);
            _lineMaterial.mainTextureScale = tiling;
            _lineMaterial.mainTextureOffset = offset;
            _lineHiddenMaterial.mainTextureScale = tiling;
            _lineHiddenMaterial.mainTextureOffset = offset;

            if (strength != _shownStrength)
            {
                _shownStrength = strength;
                EffectResources.Tint(_lineMaterial, new Color(1f, 1f, 1f, strength));
                EffectResources.Tint(_lineHiddenMaterial, new Color(1f, 1f, 1f, strength * ThroughWalls));
                EffectResources.Tint(_zoneMaterial, new Color(BlastColour.r, BlastColour.g, BlastColour.b, strength));
                EffectResources.Tint(_zoneHiddenMaterial, new Color(BlastColour.r, BlastColour.g, BlastColour.b, strength * ThroughWalls));
            }
        }

        /// <summary>The blast marked where it ends, lying on what it lands on (a floor, or a wall for something that sticks).</summary>
        void LayOutZone(WeaponStats stats, Vector3 end, Vector3 normal, float strength)
        {
            float radius = stats.explosionRadius > 0f ? stats.explosionRadius : 0.5f;
            Vector3 up = normal.sqrMagnitude > 0.01f ? normal.normalized : Vector3.up;
            Quaternion lying = Quaternion.FromToRotation(Vector3.up, up);
            // Just off the surface, so it is not lost in it.
            Vector3 centre = end + up * 0.04f;
            var size = new Vector3(radius, 1f, radius);
            _zone.transform.SetPositionAndRotation(centre, lying);
            _zone.transform.localScale = size;
            _zoneHidden.transform.SetPositionAndRotation(centre, lying);
            _zoneHidden.transform.localScale = size;
        }

        void Show(bool show)
        {
            if (_line != null && _line.enabled != show) _line.enabled = show;
            if (_lineHidden != null && _lineHidden.enabled != show) _lineHidden.enabled = show;
            if (_zone != null && _zone.enabled != show) _zone.enabled = show;
            if (_zoneHidden != null && _zoneHidden.enabled != show) _zoneHidden.enabled = show;
        }

        void OnDisable() => Show(false);

        void OnDestroy()
        {
            if (_line != null) Destroy(_line.gameObject);
            if (_lineHidden != null) Destroy(_lineHidden.gameObject);
            if (_zone != null) Destroy(_zone.gameObject);
            if (_zoneHidden != null) Destroy(_zoneHidden.gameObject);
            Destroy(_lineMaterial);
            Destroy(_lineHiddenMaterial);
            Destroy(_zoneMaterial);
            Destroy(_zoneHiddenMaterial);
            Destroy(_quad);
        }
    }
}
