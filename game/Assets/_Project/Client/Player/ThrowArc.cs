using UnityEngine;
using UnityEngine.Rendering;
using Recoil.Client.Visuals;
using Recoil.Shared.Loadouts;
using Recoil.Shared.Simulation;
using Recoil.Shared.Weapons;

namespace Recoil.Client.Player
{
    /// <summary>
    /// Where a grenade will go, drawn while it is in hand: a glowing arc in the item's colour from
    /// just in front of the eye to where it ends, and a ring there the size of its blast. It
    /// shows from the moment the throw button is pressed: through a tap's wind-up, and for as
    /// long as the button is held, while the throw waits to be let go (see <see cref="UtilityBelt"/>).
    ///
    /// The arc is worked out with the same steps as the grenade itself
    /// (<see cref="ProjectileSystem.Predict"/>), from the eye along the view tilted up by the
    /// item's toss, as the throw is made: bounces off walls and floors, rolling to rest, and
    /// the fuse. People are not in its way, though they may be in the grenade's.
    /// </summary>
    [DefaultExecutionOrder(60)]
    public sealed class ThrowArc : MonoBehaviour
    {
        /// <summary>The arc starts this far along its path, so it is never drawn in the player's face.</summary>
        const float SkipNear = 0.7f;
        const int RingSegments = 48;

        LocalPlayerController _player;
        LineRenderer _arc, _ring;
        readonly Vector3[] _path = new Vector3[480];
        readonly Vector3[] _drawn = new Vector3[480];
        readonly Vector3[] _circle = new Vector3[RingSegments];
        // Made again only when the colour or the brightness changes, not every frame.
        Color _shownColour = Color.clear;
        float _shownStrength = -1f;

        public static ThrowArc Attach(LocalPlayerController player)
        {
            if (player == null) return null;
            var arc = player.gameObject.AddComponent<ThrowArc>();
            arc._player = player;
            return arc;
        }

        void Awake()
        {
            Material material = EffectResources.Additive(EffectResources.Beam);
            _arc = Line("Throw Arc", material, loop: false);
            _arc.widthCurve = AnimationCurve.Linear(0f, 0.02f, 1f, 0.05f);
            _ring = Line("Throw Landing", material, loop: true);
        }

        LineRenderer Line(string name, Material material, bool loop)
        {
            var go = new GameObject(name);
            // In the world, not under the player: it is laid out in world space each frame.
            var line = go.AddComponent<LineRenderer>();
            line.useWorldSpace = true;
            line.loop = loop;
            line.textureMode = LineTextureMode.Stretch;
            line.sharedMaterial = material;
            line.shadowCastingMode = ShadowCastingMode.Off;
            line.receiveShadows = false;
            line.numCapVertices = 2;
            line.numCornerVertices = 2;
            line.positionCount = 0;
            line.enabled = false;
            return line;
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

            // Skip the stretch right in front of the eye.
            int first = 0;
            while (first < count - 2 && (_path[first] - eye).sqrMagnitude < SkipNear * SkipNear) first++;
            int drawn = count - first;
            if (drawn < 2)
            {
                Show(false);
                return;
            }
            System.Array.Copy(_path, first, _drawn, 0, drawn);
            _drawn[drawn - 1] = end;

            Color colour = item.color;
            // Brighter while aimed and waiting, as it is about to go.
            float strength = belt.IsAiming ? 1f : 0.75f;
            _arc.positionCount = drawn;
            _arc.SetPositions(_drawn);
            if (colour != _shownColour || strength != _shownStrength)
            {
                _shownColour = colour;
                _shownStrength = strength;
                _arc.colorGradient = Fade(colour, strength);
                var ringColour = new Color(colour.r, colour.g, colour.b, 0.9f * strength);
                _ring.startColor = _ring.endColor = ringColour;
            }

            // The ring where it ends, lying on what it lands on, the size of its blast.
            float radius = item.projectile.explosionRadius > 0f ? item.projectile.explosionRadius : 0.5f;
            Vector3 up = normal.sqrMagnitude > 0.01f ? normal.normalized : Vector3.up;
            Vector3 across = Vector3.Cross(up, Mathf.Abs(up.y) < 0.95f ? Vector3.up : Vector3.forward).normalized;
            Vector3 other = Vector3.Cross(up, across);
            Vector3 centre = end + up * 0.04f;
            for (int i = 0; i < RingSegments; i++)
            {
                float a = 2f * Mathf.PI * i / RingSegments;
                _circle[i] = centre + (across * Mathf.Cos(a) + other * Mathf.Sin(a)) * radius;
            }
            _ring.positionCount = RingSegments;
            _ring.SetPositions(_circle);
            _ring.widthMultiplier = Mathf.Clamp(radius * 0.025f, 0.04f, 0.12f);
            Show(true);
        }

        /// <summary>Fades in from just in front of the player and stays bright to where it lands.</summary>
        static Gradient Fade(Color colour, float strength)
        {
            var gradient = new Gradient();
            gradient.SetKeys(
                new[] { new GradientColorKey(colour, 0f), new GradientColorKey(colour, 1f) },
                new[] { new GradientAlphaKey(0f, 0f), new GradientAlphaKey(0.85f * strength, 0.15f), new GradientAlphaKey(0.85f * strength, 1f) });
            return gradient;
        }

        void Show(bool show)
        {
            if (_arc != null && _arc.enabled != show) _arc.enabled = show;
            if (_ring != null && _ring.enabled != show) _ring.enabled = show;
        }

        void OnDestroy()
        {
            if (_arc != null) Destroy(_arc.gameObject);
            if (_ring != null) Destroy(_ring.gameObject);
        }
    }
}
