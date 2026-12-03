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
    /// into the true path; with no hand to show, it starts low and to the right, where the hand
    /// would be. It is one steady, solid line: a bright core edged in black, so it reads on a
    /// pale wall or the sky as well as on a dark floor, exactly as thick on screen all along
    /// (<see cref="ThrowArcRibbon"/>), and as bright through a tap's wind-up as while held. Where
    /// it ends, the blast is marked on the surface it lands on: its area lightly filled, its edge
    /// a bold rim, its centre a dot. Whatever of either is behind a wall shows through, fainter,
    /// so a throw over cover can still be aimed.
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
        /// <summary>A point every 10 cm, so the bends are smooth even close to the eye.</summary>
        const float Spacing = 0.1f;
        const int MaxPoints = 400;
        /// <summary>
        /// The line starts from the throwing hand (with no hand shown, this far right of and below
        /// the eye) and eases into the true path over at least the first few metres, or over most
        /// of a long throw, so it rounds over the top rather than bending sharply. Seen from the
        /// eye a throw straight ahead is end on, one stroke up the screen; from the hand it sweeps
        /// up and out where it can be seen. It always ends exactly where the throw does.
        /// </summary>
        const float HandRight = 0.2f, HandDown = 0.2f, HandEase = 4f, HandEaseShare = 0.6f;
        /// <summary>How thick the line is, for each metre from the eye: about thirteen pixels at 1080p, the same everywhere along it.</summary>
        const float WidthPerMetre = 0.016f;
        /// <summary>How strongly what is behind a wall shows through.</summary>
        const float ThroughWalls = 0.45f;

        static readonly Color32 LineColour = new Color(1f, 0.95f, 0.7f);
        static readonly Color BlastColour = new Color(1f, 0.42f, 0.2f);
        static readonly int[] Strip = ThrowArcRibbon.Triangles(MaxPoints);

        LocalPlayerController _player;
        HeldThrowable _held;
        MeshRenderer _line, _lineHidden, _zone, _zoneHidden;
        Material _lineMaterial, _lineHiddenMaterial, _zoneMaterial, _zoneHiddenMaterial;
        Mesh _ribbon, _quad;
        readonly Vector3[] _path = new Vector3[480];
        readonly Vector3[] _drawn = new Vector3[MaxPoints];
        readonly Vector3[] _vertices = new Vector3[MaxPoints * 2];
        readonly Vector2[] _uvs = new Vector2[MaxPoints * 2];
        readonly float[] _alpha = new float[MaxPoints * 2];
        readonly Color32[] _colours = new Color32[MaxPoints * 2];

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
            EffectResources.Tint(_lineMaterial, Color.white);
            EffectResources.Tint(_lineHiddenMaterial, new Color(1f, 1f, 1f, ThroughWalls));
            EffectResources.Tint(_zoneMaterial, BlastColour);
            EffectResources.Tint(_zoneHiddenMaterial, new Color(BlastColour.r, BlastColour.g, BlastColour.b, ThroughWalls));

            // The line, laid out in world space every frame: one mesh, drawn twice.
            _ribbon = new Mesh { name = "Throw Arc" };
            _ribbon.MarkDynamic();
            _line = Shape("Throw Arc", _ribbon, _lineMaterial);
            _lineHidden = Shape("Throw Arc (behind walls)", _ribbon, _lineHiddenMaterial);
            _quad = Quad();
            _zone = Shape("Throw Landing", _quad, _zoneMaterial);
            _zoneHidden = Shape("Throw Landing (behind walls)", _quad, _zoneHiddenMaterial);
        }

        static MeshRenderer Shape(string name, Mesh mesh, Material material)
        {
            // In the world, not under the player.
            var go = new GameObject(name);
            go.AddComponent<MeshFilter>().sharedMesh = mesh;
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

            LayOutLine(eye, drawn, inHand ? FadeInHand : FadeIn);
            LayOutZone(item.projectile, end, normal);
            Show(true);
        }

        void LayOutLine(Vector3 eye, int drawn, float fadeIn)
        {
            ThrowArcRibbon.Build(_drawn, drawn, eye, WidthPerMetre, fadeIn, _vertices, _uvs, _alpha);
            int vertices = drawn * 2;
            for (int i = 0; i < vertices; i++)
            {
                Color32 colour = LineColour;
                colour.a = (byte)(255f * _alpha[i] + 0.5f);
                _colours[i] = colour;
            }
            // Cleared first, so no triangle is ever left pointing past fewer vertices.
            _ribbon.Clear(true);
            _ribbon.SetVertices(_vertices, 0, vertices);
            _ribbon.SetUVs(0, _uvs, 0, vertices);
            _ribbon.SetColors(_colours, 0, vertices);
            _ribbon.SetTriangles(Strip, 0, (drawn - 1) * 6, 0, true);
        }

        /// <summary>The blast marked where it ends, lying on what it lands on (a floor, or a wall for something that sticks).</summary>
        void LayOutZone(WeaponStats stats, Vector3 end, Vector3 normal)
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
            Destroy(_ribbon);
            Destroy(_quad);
        }
    }
}
