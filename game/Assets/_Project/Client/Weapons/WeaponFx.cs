using System;
using UnityEngine;
using UnityEngine.Rendering;
using Recoil.Client.Player;
using Recoil.Client.Visuals;
using Recoil.Shared.Simulation;
using Recoil.Shared.Weapons;
using Random = UnityEngine.Random;

namespace Recoil.Client.Weapons
{
    /// <summary>
    /// Everything a fight looks like apart from the bodies: muzzle flashes (ours and other
    /// players'), bullets in flight, bullet holes with whatever flies out of that kind of surface, blood
    /// (or, if that is turned off, a burst of energy) where a shot lands on a player, projectiles and their trails, explosions with fire, smoke, a shock
    /// ring and a scorch mark, and the flashes when a player is taken out or arrives.
    ///
    /// Everything is made up front and reused, so firing allocates nothing. Particles come
    /// from a few shared systems; flashes, holes and rings from small pools.
    /// </summary>
    public sealed class WeaponFx : MonoBehaviour
    {
        const int TracerCount = 40;
        const int ProjectileCount = 32;
        const int WorldFlashCount = 10;
        /// <summary>
        /// How fast a bullet is drawn flying, m/s. Slower than a real one, on purpose: fast
        /// enough that it still lands almost as the trigger is pulled, slow enough to be seen
        /// leaving the gun and crossing the range.
        /// </summary>
        const float BulletSpeed = 360f;
        /// <summary>The glowing streak a bullet drags behind it, in metres.</summary>
        const float StreakLength = 4.5f;
        /// <summary>Closer than this there is nothing to draw: the bullet is there already.</summary>
        const float MinTracerDistance = 1.5f;
        const float FlashTime = 0.04f;
        /// <summary>How long a projectile takes to drift from the muzzle onto its true path.</summary>
        const float MuzzleBlendTime = 0.15f;

        // Colours stay at or below 1: the additive material lifts them into glowing (EffectResources.Glow).
        static readonly Color BulletTracer = new Color(1f, 0.82f, 0.5f);
        static readonly Color FireGlow = new Color(1f, 0.62f, 0.25f);
        /// <summary>The round itself: solid and bright, so it shows against a pale wall or the sky, where a glow alone washes out.</summary>
        static readonly Color BulletBody = new Color(1f, 0.9f, 0.55f);
        static readonly Vector3 BulletSize = new Vector3(0.045f, 0.045f, 0.24f);
        /// <summary>A round is drawn full size from this far away, smaller nearer.</summary>
        const float TracerFullSizeAt = 25f;
        /// <summary>Nearer the camera than this, the round is not drawn at all.</summary>
        const float TracerNearest = 1.5f;
        static readonly Color FlashColor = new Color(1f, 0.72f, 0.35f);
        static readonly Color SparkColor = new Color(1f, 0.72f, 0.38f);
        static readonly Color DustColor = new Color(0.62f, 0.6f, 0.56f, 0.55f);
        static readonly Color BloodDrop = new Color(0.30f, 0.012f, 0.010f, 0.95f), BloodMist = new Color(0.36f, 0.03f, 0.025f, 0.5f);
        /// <summary>How far behind someone who is shot a wall can be and still be spattered.</summary>
        const float SpatterReach = 3f;

        /// <summary>An explosion went off: where, and how big. The camera shakes if we are near.</summary>
        public event Action<Vector3, float> Exploded;

        /// <summary>One bullet in flight: a solid round at the front, a streak behind it, and what it does on arrival.</summary>
        struct Tracer
        {
            public LineRenderer Line;
            public Transform Round;
            public MeshRenderer RoundRenderer;
            public Vector3 From, Direction;
            public float Length, Travelled;
            public bool Active;
            /// <summary>It ends on level geometry: sparks, dust and a hole when it gets there.</summary>
            public bool Impact;
            public Vector3 ImpactPoint, ImpactNormal, ImpactTravel;
            public float ImpactSize;
        }

        struct ProjectileVisual
        {
            /// <summary>Unscaled; it carries the trail, and the model or the plain shape under it.</summary>
            public Transform Transform;
            /// <summary>The plain shape, sized per projectile, for when there is no model.</summary>
            public Transform Ball;
            public Renderer Renderer;
            /// <summary>The detailed model (Resources/Models/Projectiles.bytes), at its own size.</summary>
            public Transform Model;
            public MeshFilter ModelFilter;
            public MeshRenderer ModelRenderer;
            public TrailRenderer Trail;
            public int Id;
            public bool Active, Seen;
            public Vector3 MuzzleOffset;
            public float Age;
            /// <summary>Degrees a second about the model's own axes: a knife turning end over end, a disc spinning.</summary>
            public Vector3 Spin, SpinAngle;
            /// <summary>A grenade: it tumbles freely, is knocked into another spin each time it bounces, and rolls.</summary>
            public bool Tumbles;
            public Quaternion Turn;
            /// <summary>How it is turning now: about which way in the world, and degrees a second.</summary>
            public Vector3 Rate;
            public float SinceTouch;
        }

        struct WorldFlash
        {
            public Transform Transform;
            public MeshRenderer Renderer;
            public float Timer;
        }

        readonly Tracer[] _tracers = new Tracer[TracerCount];
        readonly ProjectileVisual[] _projectiles = new ProjectileVisual[ProjectileCount];
        readonly WorldFlash[] _worldFlashes = new WorldFlash[WorldFlashCount];
        // Made on first use: Unity 6.3 refuses to make one while a component is being constructed
        // (a field initializer), which left every muzzle flash failing.
        MaterialPropertyBlock _block;
        int _nextTracer, _nextWorldFlash;

        WeaponViewModel _viewModel;
        LocalPlayerController _player;
        GameObject _pool;
        FxParticles _sparks, _dust, _smoke, _fire, _energy, _chips, _splinters, _blood;
        FxQuads _holes, _scorches, _rings;
        SurfaceDecals _marks;
        FxBlasts _blasts;
        FxLights _lights;
        Material _tracerMaterial, _energyTracerMaterial;
        GameObject _flash;
        MeshRenderer _flashRenderer;
        Light _flashLight;
        float _flashTimer;
        static Mesh _flashMesh;

        /// <summary>True once every pool is built; until then (or if building failed) every effect is skipped.</summary>
        bool _ready;

        /// <summary>The grenade in the player's hand, if there is one: a thrown item's picture starts where it let go.</summary>
        public HeldThrowable Hand { get; set; }

        public void Initialize(WeaponViewModel viewModel, LocalPlayerController player)
        {
            _viewModel = viewModel;
            _player = player;
            try
            {
                Build();
                _ready = true;
            }
            catch (Exception e)
            {
                // Effects are only pictures: without them the game plays on, and this says once why they are missing.
                _ready = false;
                Debug.LogError("Recoil: the weapon effects could not be set up, so shots will show no flashes, tracers or impacts. " +
                               "The cause follows.", this);
                Debug.LogException(e, this);
            }
        }

        void Build()
        {

            Transform pool = new GameObject("Effects").transform;
            _pool = pool.gameObject;

            Material additiveSpark = EffectResources.Additive(EffectResources.Spark);
            Material additiveGlow = EffectResources.Additive(EffectResources.Soft);
            Material alphaSmoke = EffectResources.Alpha(EffectResources.Smoke);

            _sparks = new FxParticles(pool, "Sparks", additiveSpark, stretch: true, gravity: 1.2f, drag: 0.6f, maxParticles: 800,
                FxParticles.Fade(Color.white, new Color(1f, 0.45f, 0.15f), 0.2f), FxParticles.Curve(1f, 0.6f));
            _dust = new FxParticles(pool, "Dust", alphaSmoke, stretch: false, gravity: -0.03f, drag: 2.5f, maxParticles: 300,
                SmokeFade(), FxParticles.Curve(0.6f, 1.5f));
            _smoke = new FxParticles(pool, "Smoke", alphaSmoke, stretch: false, gravity: -0.06f, drag: 1.2f, maxParticles: 300,
                SmokeFade(), FxParticles.Curve(0.5f, 1.4f, 2f));
            _fire = new FxParticles(pool, "Fire", additiveGlow, stretch: false, gravity: -0.15f, drag: 3.5f, maxParticles: 300,
                FireFade(), FxParticles.Curve(0.6f, 1.2f, 0.9f));
            _energy = new FxParticles(pool, "Energy", additiveGlow, stretch: false, gravity: 0f, drag: 4f, maxParticles: 800,
                FxParticles.Fade(Color.white, Color.white, 0.3f), FxParticles.Curve(1f, 0.3f));

            _chips = new FxParticles(pool, "Chips", EffectResources.Alpha(EffectResources.Chip), stretch: false, gravity: 1.5f, drag: 0.5f, maxParticles: 400,
                FxParticles.Fade(Color.white, Color.white, 0.75f), FxParticles.Curve(1f, 0.9f));
            _splinters = new FxParticles(pool, "Splinters", EffectResources.Alpha(EffectResources.Chip), stretch: true, gravity: 1.1f, drag: 1.4f, maxParticles: 300,
                FxParticles.Fade(Color.white, Color.white, 0.75f), FxParticles.Curve(1f, 0.9f));
            _blood = new FxParticles(pool, "Blood", EffectResources.Alpha(EffectResources.Drop), stretch: true, gravity: 1.2f, drag: 1.1f, maxParticles: 500,
                FxParticles.Fade(Color.white, Color.white, 0.6f), FxParticles.Curve(1f, 0.6f));

            _marks = new SurfaceDecals(pool);
            _blasts = new FxBlasts(pool, 5);
            // For a mark on something that is not one of the level's own blocks, or without the detailed pictures.
            _holes = new FxQuads(pool, "Bullet Hole", EffectResources.Alpha(EffectResources.Hole), 96);
            _scorches = new FxQuads(pool, "Scorch", EffectResources.Alpha(EffectResources.Scorch), 12);
            _rings = new FxQuads(pool, "Ring", EffectResources.Additive(EffectResources.Ring), 8);
            _lights = new FxLights(pool, 6);

            _tracerMaterial = EffectResources.Additive(EffectResources.Spark);
            _energyTracerMaterial = EffectResources.Additive(EffectResources.Soft);
            for (int i = 0; i < TracerCount; i++)
            {
                var go = new GameObject("Tracer");
                go.transform.SetParent(pool, false);
                var line = go.AddComponent<LineRenderer>();
                line.useWorldSpace = true;
                line.positionCount = 2;
                // Thin at the tail, wide at the round.
                line.startWidth = 0.012f;
                line.endWidth = 0.075f;
                line.textureMode = LineTextureMode.Stretch;
                line.sharedMaterial = _tracerMaterial;
                line.shadowCastingMode = ShadowCastingMode.Off;
                line.receiveShadows = false;
                line.enabled = false;
                _tracers[i].Line = line;

                GameObject round = GreyboxKit.Visual(pool, "Bullet", PrimitiveType.Sphere,
                    Vector3.zero, BulletSize, GreyboxMaterials.Unlit(BulletBody), castShadows: false);
                round.SetActive(false);
                _tracers[i].Round = round.transform;
                _tracers[i].RoundRenderer = round.GetComponent<MeshRenderer>();
            }

            for (int i = 0; i < ProjectileCount; i++)
            {
                var root = new GameObject("Projectile");
                root.transform.SetParent(pool, false);
                GameObject ball = GreyboxKit.Visual(root.transform, "Shape", PrimitiveType.Sphere,
                    Vector3.zero, Vector3.one * 0.1f, GreyboxMaterials.Unlit(BulletTracer), castShadows: false);
                var model = new GameObject("Model");
                model.transform.SetParent(root.transform, false);
                var modelFilter = model.AddComponent<MeshFilter>();
                var modelRenderer = model.AddComponent<MeshRenderer>();
                modelRenderer.shadowCastingMode = ShadowCastingMode.Off;
                var trail = root.AddComponent<TrailRenderer>();
                trail.emitting = false;
                trail.textureMode = LineTextureMode.Stretch;
                trail.shadowCastingMode = ShadowCastingMode.Off;
                trail.receiveShadows = false;
                trail.minVertexDistance = 0.15f;
                trail.autodestruct = false;
                root.SetActive(false);
                _projectiles[i].Transform = root.transform;
                _projectiles[i].Ball = ball.transform;
                _projectiles[i].Renderer = ball.GetComponent<Renderer>();
                _projectiles[i].Model = model.transform;
                _projectiles[i].ModelFilter = modelFilter;
                _projectiles[i].ModelRenderer = modelRenderer;
                _projectiles[i].Trail = trail;
            }

            Material[] flashMaterials = { additiveSpark, EffectResources.Additive(EffectResources.Star) };
            for (int i = 0; i < WorldFlashCount; i++)
            {
                var go = new GameObject("Muzzle Flash");
                go.transform.SetParent(pool, false);
                go.AddComponent<MeshFilter>().sharedMesh = FlashMesh();
                var renderer = go.AddComponent<MeshRenderer>();
                renderer.sharedMaterials = flashMaterials;
                renderer.shadowCastingMode = ShadowCastingMode.Off;
                renderer.receiveShadows = false;
                go.SetActive(false);
                _worldFlashes[i].Transform = go.transform;
                _worldFlashes[i].Renderer = renderer;
            }

            // Our own flash rides on the weapon in our hands.
            _flash = new GameObject("Muzzle Flash");
            _flash.transform.SetParent(_viewModel.Muzzle, false);
            _flash.AddComponent<MeshFilter>().sharedMesh = FlashMesh();
            _flashRenderer = _flash.AddComponent<MeshRenderer>();
            _flashRenderer.sharedMaterials = flashMaterials;
            _flashRenderer.shadowCastingMode = ShadowCastingMode.Off;
            _flashRenderer.receiveShadows = false;
            _flash.SetActive(false);

            var lightObject = new GameObject("Muzzle Light");
            lightObject.transform.SetParent(_viewModel.Muzzle, false);
            _flashLight = lightObject.AddComponent<Light>();
            _flashLight.type = LightType.Point;
            _flashLight.color = new Color(1f, 0.72f, 0.4f);
            _flashLight.range = 7f;
            _flashLight.intensity = 3.5f;
            _flashLight.shadows = LightShadows.None;
            _flashLight.enabled = false;
        }

        void OnDestroy()
        {
            // The pool is not parented to anything, so it has to be taken down by hand.
            if (_pool != null) Destroy(_pool);
        }

        // ------------------------------------------------------------------ shots

        /// <summary>Muzzle flash, once per shot. Only for weapons that go bang: not suppressed ones, blades, bows or thrown knives.</summary>
        public void PlayMuzzle(WeaponBuild build)
        {
            if (!_ready) return;
            if (!Flashes(build)) return;
            _flashTimer = FlashTime;
            _flash.SetActive(true);
            float size = Random.Range(0.8f, 1.25f);
            _flash.transform.localRotation = Quaternion.Euler(0f, 0f, Random.Range(0f, 360f));
            _flash.transform.localScale = new Vector3(size, size, size * Random.Range(0.8f, 1.3f)) * Scale(build);
            Tint(_flashRenderer, FlashTint(build));
            _flashLight.color = LightColor(build);
            _flashLight.enabled = true;

            Vector3 at = _viewModel.Muzzle.position;
            Vector3 forward = _viewModel.Muzzle.forward;
            for (int i = 0; i < 3; i++)
                _sparks.Emit(at, (forward + Random.insideUnitSphere * 0.35f).normalized * Random.Range(4f, 9f), Random.Range(0.006f, 0.012f), Random.Range(0.05f, 0.12f), SparkColor);
            if (Random.value < 0.35f)
                _smoke.Emit(at + forward * 0.05f, forward * 0.4f + Vector3.up * 0.2f, Random.Range(0.06f, 0.1f), Random.Range(0.4f, 0.7f), new Color(0.8f, 0.8f, 0.8f, 0.18f));
        }

        /// <summary>Another player's muzzle flash, out in the world.</summary>
        public void PlayRemoteMuzzle(Vector3 muzzle, Vector3 direction, WeaponBuild build)
        {
            if (!_ready) return;
            if (!Flashes(build) || direction.sqrMagnitude < 0.0001f) return;
            ref WorldFlash flash = ref _worldFlashes[_nextWorldFlash];
            _nextWorldFlash = (_nextWorldFlash + 1) % WorldFlashCount;
            flash.Transform.SetPositionAndRotation(muzzle, Quaternion.LookRotation(direction) * Quaternion.Euler(0f, 0f, Random.Range(0f, 360f)));
            flash.Transform.localScale = Vector3.one * Random.Range(1.1f, 1.5f) * Scale(build);
            Tint(flash.Renderer, FlashTint(build));
            flash.Timer = FlashTime * 1.4f;
            flash.Transform.gameObject.SetActive(true);
            _lights.Flash(muzzle, LightColor(build), 2.5f, 6f, 0.06f);
        }

        /// <summary>One bullet or pellet, seen leaving our gun and flying to where it lands.</summary>
        public void PlayTracer(in ShotPresentation shot)
        {
            if (!_ready || _viewModel == null || _viewModel.Muzzle == null) return;
            Vector3 muzzle = _viewModel.Muzzle.position, eye = transform.position;
            // A shot into the floor at your feet ends nearer your eye than the muzzle is: the
            // round would fly back past your face. Only the hit shows.
            if ((shot.End - eye).sqrMagnitude < (muzzle - eye).sqrMagnitude + 1f)
            {
                if (shot.HitWorld) PlayImpact(shot.End, shot.Normal, shot.End - shot.Origin, Calibre(shot.Build));
                return;
            }
            PlayTracer(shot, muzzle);
        }

        /// <summary>
        /// Draws a bullet in flight: a bright round with a streak behind it, from
        /// <paramref name="from"/> (our muzzle, or another player's) to where the shot ended.
        /// If it ends on the level, the sparks and the hole appear when the round gets there.
        ///
        /// Only the picture travels. What the shot hit was settled the moment it was fired,
        /// so nobody has to lead a target and every player sees the same result.
        /// </summary>
        public void PlayTracer(in ShotPresentation shot, Vector3 from)
        {
            if (!_ready) return;
            // The round leaves the visible muzzle but ends where the shot actually went.
            Vector3 toEnd = shot.End - from;
            float distance = toEnd.magnitude;
            if (!(distance > MinTracerDistance))
            {
                // Point blank (or a shot with nowhere to go): no flight to show.
                if (shot.HitWorld) PlayImpact(shot.End, shot.Normal, shot.End - shot.Origin, Calibre(shot.Build));
                return;
            }

            ref Tracer tracer = ref _tracers[_nextTracer];
            _nextTracer = (_nextTracer + 1) % TracerCount;
            // Taking over a round still in the air: let it land first, so no impact goes missing.
            if (tracer.Active && tracer.Impact) PlayImpact(tracer.ImpactPoint, tracer.ImpactNormal, tracer.ImpactTravel, tracer.ImpactSize);

            tracer.From = from;
            tracer.Direction = toEnd / distance;
            tracer.Length = distance;
            tracer.Travelled = 0f;
            tracer.Active = true;
            tracer.Impact = shot.HitWorld;
            tracer.ImpactPoint = shot.End;
            tracer.ImpactNormal = shot.Normal;
            tracer.ImpactTravel = shot.End - shot.Origin;
            tracer.ImpactSize = Calibre(shot.Build);

            bool energy = shot.Build != null && shot.Build.Weapon.audio.kind == ShotSoundKind.Energy;
            tracer.Line.sharedMaterial = energy ? _energyTracerMaterial : _tracerMaterial;
            Color color = energy ? Lighten(shot.Build.Weapon.view.accentColor, 0.3f) : BulletTracer;
            tracer.Line.startColor = new Color(color.r, color.g, color.b, 0f);
            tracer.Line.endColor = new Color(color.r, color.g, color.b, 1f);
            tracer.Line.enabled = true;

            tracer.RoundRenderer.sharedMaterial = GreyboxMaterials.Unlit(energy ? Lighten(shot.Build.Weapon.view.accentColor, 0.45f) : BulletBody);
            tracer.Round.rotation = Quaternion.LookRotation(tracer.Direction);
            tracer.Round.gameObject.SetActive(true);
            UpdateTracer(ref tracer, 0f);
        }

        /// <summary>How big a hole a weapon makes, where 1 is an assault rifle's.</summary>
        static float Calibre(WeaponBuild build)
        {
            if (build == null) return 1f;
            switch (build.Weapon.weaponClass)
            {
                case WeaponClass.Shotgun: return 0.72f;     // each pellet
                case WeaponClass.Pistol:
                case WeaponClass.Smg: return 0.86f;
                case WeaponClass.Lmg: return 1.1f;
                case WeaponClass.Marksman: return 1.2f;
                case WeaponClass.Sniper: return 1.5f;
                default: return 1f;
            }
        }

        /// <summary>
        /// A bullet hitting level geometry: a hole such as that surface would have, and what comes
        /// out of it. Steel sparks, concrete throws chips and dust, wood splinters.
        /// </summary>
        /// <param name="size">The hole's size, where 1 is an assault rifle's.</param>
        public void PlayImpact(Vector3 point, Vector3 normal, Vector3 travel, float size = 1f)
        {
            if (!_ready) return;
            if (normal.sqrMagnitude < 0.0001f) return;
            if (Recoil.Client.Audio.SfxPlayer.Current != null) Recoil.Client.Audio.SfxPlayer.Current.PlayImpact(point);

            HoleKind kind = HoleKind.Stone;
            if (LevelSurfaces.Strike(point, normal, out LevelSurfaces.Struck struck))
            {
                kind = SurfaceDecals.KindOf(struck.Surface);
                if (_marks.Available) _marks.Place(struck, kind, size * Random.Range(0.9f, 1.1f));
                else _holes.Place(point, normal, Random.Range(0.06f, 0.09f) * size, Color.white);
            }
            else _holes.Place(point, normal, Random.Range(0.06f, 0.09f) * size, Color.white);

            Vector3 way = travel.sqrMagnitude > 0.0001f ? travel.normalized : -normal;
            Vector3 bounce = Vector3.Reflect(way, normal), at = point + normal * 0.01f;
            switch (kind)
            {
                case HoleKind.Metal:
                    Spray(_sparks, at, bounce * 0.7f + normal * 0.4f, 0.55f, Mathf.RoundToInt(Random.Range(9, 15) * size), 3f, 11f, 0.007f, 0.015f, 0.12f, 0.4f, SparkColor);
                    _energy.Emit(at, Vector3.zero, 0.16f * size, 0.05f, new Color(1f, 0.85f, 0.6f));
                    Puff(point, normal, 1, 0.08f, 0.14f, new Color(0.5f, 0.49f, 0.48f, 0.35f));
                    break;
                case HoleKind.Wood:
                    Spray(_splinters, at, normal * 0.9f + bounce * 0.3f, 0.6f, Mathf.RoundToInt(Random.Range(7, 12) * size), 1.5f, 5.5f, 0.008f, 0.018f, 0.35f, 0.8f, new Color(0.66f, 0.5f, 0.32f));
                    Puff(point, normal, 2, 0.1f, 0.2f, new Color(0.66f, 0.56f, 0.42f, 0.45f));
                    break;
                default:
                    Color stone = StoneColor(kind);
                    Spray(_chips, at, normal * 0.9f + bounce * 0.35f, 0.65f, Mathf.RoundToInt(Random.Range(7, 12) * size), 1.5f, 5f, 0.012f, 0.032f, 0.4f, 0.9f, stone * 0.85f);
                    Spray(_sparks, at, bounce * 0.6f + normal * 0.5f, 0.6f, Random.Range(0, 4), 2f, 6f, 0.007f, 0.012f, 0.08f, 0.2f, SparkColor);
                    Puff(point, normal, 3, 0.14f * size, 0.28f * size, new Color(stone.r, stone.g, stone.b, 0.55f));
                    break;
            }
        }

        static Color StoneColor(HoleKind kind)
        {
            switch (kind)
            {
                case HoleKind.Asphalt: return new Color(0.3f, 0.3f, 0.31f);
                case HoleKind.Plaster: return new Color(0.82f, 0.79f, 0.73f);
                case HoleKind.Brick: return new Color(0.62f, 0.36f, 0.26f);
                default: return new Color(0.62f, 0.6f, 0.56f);
            }
        }

        /// <summary>Bits thrown out of one place, mostly one way.</summary>
        static void Spray(FxParticles bits, Vector3 at, Vector3 way, float spread, int count, float slow, float fast, float small, float big, float brief, float lasting, Color color)
        {
            color.a = 1f;
            for (int i = 0; i < count; i++)
                bits.Emit(at, (way + Random.insideUnitSphere * spread).normalized * Random.Range(slow, fast), Random.Range(small, big), Random.Range(brief, lasting), color);
        }

        void Puff(Vector3 point, Vector3 normal, int count, float small, float big, Color color)
        {
            for (int i = 0; i < count; i++)
                _dust.Emit(point + normal * 0.03f, normal * Random.Range(0.5f, 1.8f) + Random.insideUnitSphere * 0.35f, Random.Range(small, big), Random.Range(0.45f, 0.95f), color);
        }

        /// <summary>
        /// A shot landing on a player: a mist of blood and drops that fly on the way the bullet was
        /// going, on to a wall close behind them. With blood turned off in the settings, a burst of
        /// energy in their colour instead. The wound itself is drawn by <see cref="Wounds"/>.
        /// </summary>
        /// <param name="armored">Armor took it: there is less blood.</param>
        public void PlayBodyHit(Vector3 point, Vector3 shotDirection, Color color, bool head, bool armored = false)
        {
            if (!_ready) return;
            Vector3 along = shotDirection.sqrMagnitude > 0.0001f ? shotDirection.normalized : Vector3.up;
            if (Settings.GameSettings.Blood)
            {
                Bleed(point, along, head, armored);
                return;
            }
            Color bright = Lighten(color, 0.35f);
            int count = head ? 22 : 12;
            for (int i = 0; i < count; i++)
            {
                Vector3 velocity = (along * 0.5f + Random.onUnitSphere).normalized * Random.Range(2f, head ? 7f : 5f);
                _energy.Emit(point, velocity, Random.Range(0.03f, 0.06f), Random.Range(0.18f, 0.38f), bright);
            }
            _energy.Emit(point, Vector3.zero, head ? 0.5f : 0.3f, 0.09f, bright);
        }

        void Bleed(Vector3 point, Vector3 along, bool head, bool armored)
        {
            float much = armored ? 0.4f : head ? 1.5f : 1f;
            // A little back out of where it went in, most of it on through.
            Spray(_blood, point - along * 0.02f, along * -0.8f, 0.7f, Mathf.RoundToInt(7 * much), 0.8f, 3f, 0.006f, 0.014f, 0.3f, 0.6f, BloodDrop);
            Spray(_blood, point + along * 0.12f, along, 0.45f, Mathf.RoundToInt(13 * much), 2f, 7f, 0.006f, 0.017f, 0.3f, 0.7f, BloodDrop);
            int mist = armored ? 1 : head ? 5 : 3;
            for (int i = 0; i < mist; i++)
                _dust.Emit(point + along * Random.Range(-0.03f, 0.2f), along * Random.Range(-0.4f, 1.8f) + Random.insideUnitSphere * 0.5f,
                    Random.Range(0.1f, 0.22f) * Mathf.Sqrt(much), Random.Range(0.25f, 0.5f), BloodMist);
            if (armored) return;

            // On whatever is close behind them, thinner the further it has gone; and now and then on the floor.
            Vector3 way = (along + Random.insideUnitSphere * 0.1f).normalized;
            if (LevelSurfaces.Trace(point, way, SpatterReach, out LevelSurfaces.Struck wall))
            {
                float gone = (wall.Block.TransformPoint(wall.Point) - point).magnitude / SpatterReach;
                if (Random.value > gone * 0.7f) _marks.Place(wall, HoleKind.Blood, Mathf.Lerp(0.45f, 0.95f, gone) * (head ? 1.2f : 1f) * Random.Range(0.85f, 1.15f));
            }
            if (Random.value < (head ? 0.7f : 0.4f) &&
                LevelSurfaces.Trace(point, (Vector3.down * 1.6f + along * Random.Range(0.2f, 0.9f) + Random.insideUnitSphere * 0.25f).normalized, SpatterReach, out LevelSurfaces.Struck floor))
                _marks.Place(floor, HoleKind.Blood, Random.Range(0.35f, 0.6f));
        }

        /// <summary>A shot ringing off someone's weapon: a spray of bright sparks back the way it came.</summary>
        public void PlayWeaponHit(Vector3 point, Vector3 shotDirection)
        {
            if (!_ready) return;
            Vector3 back = shotDirection.sqrMagnitude > 0.0001f ? -shotDirection.normalized : Vector3.up;
            for (int i = 0; i < 14; i++)
                _sparks.Emit(point, (back * 0.6f + Random.insideUnitSphere * 0.8f).normalized * Random.Range(3f, 9f),
                    Random.Range(0.01f, 0.018f), Random.Range(0.1f, 0.3f), SparkColor);
            _energy.Emit(point, Vector3.zero, 0.22f, 0.06f, new Color(1f, 0.9f, 0.7f));
        }

        /// <summary>A shot stopped in part by armor: a few dull sparks and a puff of dust and grit off the plate.</summary>
        public void PlayArmorHit(Vector3 point, Vector3 shotDirection)
        {
            if (!_ready) return;
            Vector3 back = shotDirection.sqrMagnitude > 0.0001f ? -shotDirection.normalized : Vector3.up;
            for (int i = 0; i < 6; i++)
                _sparks.Emit(point, (back * 0.5f + Random.insideUnitSphere * 0.9f).normalized * Random.Range(2f, 6f),
                    Random.Range(0.008f, 0.014f), Random.Range(0.08f, 0.2f), SparkColor);
            for (int i = 0; i < 3; i++)
                _dust.Emit(point + back * 0.02f, back * Random.Range(0.4f, 1.2f) + Random.insideUnitSphere * 0.4f,
                    Random.Range(0.05f, 0.1f), Random.Range(0.25f, 0.5f), DustColor);
        }

        /// <summary>A weapon shot to pieces: a burst of sparks, a flash, smoke and bits flying off.</summary>
        /// <param name="ours">Our own, in front of the camera: smaller, so it does not fill the view.</param>
        public void PlayWeaponBreak(Vector3 point, bool ours)
        {
            if (!_ready) return;
            float scale = ours ? 0.5f : 1f;
            for (int i = 0; i < 34; i++)
                _sparks.Emit(point, (Random.onUnitSphere + Vector3.up * 0.3f).normalized * Random.Range(4f, 12f) * scale,
                    Random.Range(0.012f, 0.022f) * scale, Random.Range(0.2f, 0.55f), SparkColor);
            for (int i = 0; i < 8; i++)
                _smoke.Emit(point + Random.insideUnitSphere * 0.05f, Random.onUnitSphere * 0.6f + Vector3.up * 0.4f,
                    Random.Range(0.15f, 0.3f) * scale, Random.Range(0.6f, 1.2f), new Color(0.35f, 0.34f, 0.33f, 0.5f));
            _energy.Emit(point, Vector3.zero, 0.6f * scale, 0.1f, new Color(1f, 0.8f, 0.5f));
            _lights.Flash(point, new Color(1f, 0.75f, 0.45f), 4f, 4f, 0.15f);
        }

        // ------------------------------------------------------------------ players

        /// <summary>A player taken out: their body comes apart into light.</summary>
        public void PlayDerez(Vector3 feet, float height, Color suit, Color trim)
        {
            if (!_ready) return;
            Color a = Lighten(suit, 0.25f);
            Color b = Lighten(trim, 0.35f);
            for (int i = 0; i < 56; i++)
            {
                Vector2 around = Random.insideUnitCircle * 0.28f;
                Vector3 at = feet + new Vector3(around.x, Random.Range(0.1f, height), around.y);
                Vector3 velocity = new Vector3(around.x * 2.5f, Random.Range(0.6f, 2.4f), around.y * 2.5f);
                _energy.Emit(at, velocity, Random.Range(0.05f, 0.11f), Random.Range(0.5f, 1.1f), i % 3 == 0 ? b : a);
            }
            _energy.Emit(feet + Vector3.up * height * 0.6f, Vector3.zero, 1.1f, 0.15f, b);
            _lights.Flash(feet + Vector3.up * height * 0.6f, trim, 3f, 5f, 0.3f);
            _rings.Place(feet + Vector3.up * 0.02f, Vector3.up, 0.4f, Hdr(b, 0.8f), 0.45f, 0.3f, 2.2f);
        }

        /// <summary>A player arriving: light rising from a ring at their feet.</summary>
        public void PlaySpawn(Vector3 feet, Color color)
        {
            if (!_ready) return;
            Color bright = Lighten(color, 0.3f);
            for (int i = 0; i < 32; i++)
            {
                float angle = i / 32f * Mathf.PI * 2f;
                Vector3 at = feet + new Vector3(Mathf.Cos(angle) * 0.55f, 0.05f, Mathf.Sin(angle) * 0.55f);
                _energy.Emit(at, Vector3.up * Random.Range(1.5f, 3.2f), Random.Range(0.04f, 0.07f), Random.Range(0.35f, 0.6f), bright);
            }
            _rings.Place(feet + Vector3.up * 0.02f, Vector3.up, 1.6f, Hdr(bright, 0.9f), 0.6f, 0.2f, 0.4f);
            _lights.Flash(feet + Vector3.up, color, 2f, 4f, 0.4f);
        }

        // ------------------------------------------------------------------ projectiles

        /// <summary>Starts drawing a projectile the simulation has just launched.</summary>
        public void TrackProjectile(int id, WeaponStats stats, Color bodyColor, Color accentColor) =>
            TrackProjectile(id, stats, bodyColor, accentColor, fromOwnMuzzle: true);

        /// <param name="fromOwnMuzzle">False for a projectile someone else launched: it is drawn on its real path from the start.</param>
        public void TrackProjectile(int id, WeaponStats stats, Color bodyColor, Color accentColor, bool fromOwnMuzzle)
        {
            if (!_ready) return;
            for (int i = 0; i < ProjectileCount; i++)
            {
                ref ProjectileVisual visual = ref _projectiles[i];
                if (visual.Active) continue;

                Vector3 size;
                Material material;
                TrailRenderer trail = visual.Trail;
                trail.emitting = false;
                trail.sharedMaterial = null;
                if (stats.explosionRadius > 0f && stats.fuseTime > 0f)
                {
                    // A grenade: round, with a faint streak behind it.
                    size = Vector3.one * 0.13f;
                    material = GreyboxMaterials.Unlit(accentColor);
                    SetTrail(trail, EffectResources.Additive(EffectResources.Soft), accentColor, 0.04f, 0f, 0.25f);
                }
                else if (stats.explosionRadius > 0f)
                {
                    // A rocket: long, trailing smoke.
                    size = new Vector3(0.09f, 0.09f, 0.36f);
                    material = GreyboxMaterials.Unlit(accentColor);
                    SetTrail(trail, EffectResources.Alpha(EffectResources.Smoke), new Color(0.75f, 0.74f, 0.72f, 0.55f), 0.12f, 0.5f, 0.9f);
                }
                else if (stats.projectileGravity > 0f)
                {
                    // Bolts and blades.
                    size = new Vector3(0.016f, 0.034f, 0.3f);
                    material = GreyboxMaterials.Flat(bodyColor);
                    SetTrail(trail, EffectResources.Additive(EffectResources.Soft), new Color(1f, 1f, 1f, 0.35f), 0.012f, 0f, 0.08f);
                }
                else
                {
                    // Energy shots: a glowing streak.
                    float width = Mathf.Max(0.05f, stats.projectileRadius * 2f);
                    size = new Vector3(width, width, 0.42f);
                    material = GreyboxMaterials.Unlit(accentColor);
                    SetTrail(trail, EffectResources.Additive(EffectResources.Soft), Lighten(accentColor, 0.2f), width * 1.2f, 0f, 0.12f);
                }

                // The detailed model for this weapon or item, if there is one.
                string weaponId = WeaponIdOf(id);
                string modelName = ProjectileModels.For(weaponId, stats);
                ModelMesh model = modelName != null ? ModelLibrary.Get(ProjectileModels.Set, modelName) : null;
                if (model != null)
                {
                    visual.ModelFilter.sharedMesh = model.Mesh;
                    var materials = new Material[model.Zones.Length];
                    for (int z = 0; z < materials.Length; z++) materials[z] = ProjectileMaterial(model.Zones[z], modelName, bodyColor, accentColor);
                    visual.ModelRenderer.sharedMaterials = materials;
                    visual.ModelRenderer.enabled = true;
                    visual.Renderer.enabled = false;
                    visual.Model.localPosition = model.Pivot;
                    visual.Spin = ProjectileModels.Spin(modelName);
                }
                else
                {
                    visual.ModelRenderer.enabled = false;
                    visual.Renderer.enabled = true;
                    visual.Renderer.sharedMaterial = material;
                    visual.Ball.localScale = size;
                    visual.Spin = Vector3.zero;
                }
                visual.SpinAngle = new Vector3(0f, 0f, Random.Range(0f, 360f));
                visual.Model.localRotation = Quaternion.identity;
                visual.Tumbles = stats.fuseTime > 0f && stats.bounces > 0;
                visual.Turn = Random.rotation;
                visual.Rate = Random.insideUnitSphere * 90f;
                visual.SinceTouch = float.MaxValue;

                visual.Id = id;
                visual.Active = true;
                visual.Seen = true;
                visual.Age = 0f;
                // Starts at the muzzle (or the hand that threw it) and is updated onto its real path in LateUpdate.
                Vector3 from = _viewModel.Muzzle.position;
                if (fromOwnMuzzle && Hand != null && Hand.TakeRelease(stats, out Vector3 released)) from = released;
                visual.MuzzleOffset = fromOwnMuzzle ? from - _player.MotorState.EyePosition : Vector3.zero;
                visual.Transform.position = fromOwnMuzzle ? from : new Vector3(0f, -1000f, 0f);
                visual.Transform.gameObject.SetActive(true);
                trail.Clear();
                return;
            }
        }

        /// <summary>The weapon or item a projectile in flight came from, or null.</summary>
        string WeaponIdOf(int id)
        {
            if (_player == null || _player.Projectiles == null) return null;
            var live = _player.Projectiles.Live;
            for (int n = 0; n < live.Count; n++)
            {
                if (live[n].Id == id) return live[n].WeaponId;
            }
            return null;
        }

        /// <summary>
        /// A projectile model's materials: its body in the weapon's (or item's) colour, its
        /// accent in the accent colour, anything that burns or glows brightly unlit, and the
        /// shared dark and metal finishes.
        /// </summary>
        /// <summary>The material for one part of a projectile's model, in flight or in the hand (<c>HeldThrowable</c>).</summary>
        internal static Material ProjectileMaterial(ModelZone zone, string model, Color body, Color accent)
        {
            switch (zone)
            {
                case ModelZone.Primary: return GreyboxMaterials.Flat(body);
                case ModelZone.Trim: return GreyboxMaterials.Flat(accent);
                // A rocket motor's flame, a detonator's light: fire-coloured, whatever the weapon's colours.
                case ModelZone.Glow: return GreyboxMaterials.Unlit(FireGlow);
                case ModelZone.Metal: return ModelMaterials.Metal;
                default: return ModelMaterials.Dark;
            }
        }

        public void OnProjectileEvent(ProjectileEvent projectileEvent)
        {
            if (!_ready) return;
            switch (projectileEvent.Kind)
            {
                case ProjectileEventKind.Explosion:
                    PlayExplosion(projectileEvent.Point, projectileEvent.Normal, projectileEvent.Radius);
                    break;
                case ProjectileEventKind.Impact:
                    if (projectileEvent.HitTarget) PlayBodyHit(projectileEvent.Point, Vector3.up, Color.white, false);
                    else PlayImpact(projectileEvent.Point, projectileEvent.Normal, -projectileEvent.Normal);
                    break;
            }
        }

        /// <summary>
        /// An explosion: a white flash, a burst of fire that turns to rolling smoke (<see cref="FxBlasts"/>),
        /// dust driven out along the ground, earth and stones thrown up and raining back, sparks, a haze
        /// that hangs about, and soot where it was.
        /// </summary>
        public void PlayExplosion(Vector3 point, Vector3 normal, float radius)
        {
            if (!_ready) return;
            radius = Mathf.Max(radius, 1f);

            // What it went off against, or the floor just below.
            Vector3 surface = normal, at = point;
            bool grounded = normal.y > 0.6f;
            if (Physics.Raycast(point + Vector3.up * 0.2f, Vector3.down, out RaycastHit hit, 1.6f, GameLayers.WorldMask, QueryTriggerInteraction.Ignore))
            {
                grounded = true;
                if (surface.sqrMagnitude < 0.0001f || surface.y > 0.6f)
                {
                    surface = hit.normal;
                    at = hit.point;
                }
            }
            if (surface.sqrMagnitude < 0.0001f) surface = Vector3.up;

            _lights.Flash(at + surface * 0.6f, new Color(1f, 0.93f, 0.8f), 22f, radius * 4.5f, 0.09f);
            _lights.Flash(at + surface * 0.9f, new Color(1f, 0.55f, 0.22f), 10f, radius * 3.2f, 0.5f);
            _energy.Emit(at + surface * 0.35f, Vector3.zero, radius * 1.1f, 0.055f, new Color(1f, 0.95f, 0.85f));

            float size = radius * 1.45f;
            if (_blasts.Available) _blasts.Play(grounded ? new Vector3(point.x, at.y, point.z) : point - Vector3.up * size * 0.22f, size, transform.position);
            else
            {
                for (int i = 0; i < 18; i++)
                    _fire.Emit(point + Random.insideUnitSphere * radius * 0.2f, Random.onUnitSphere * Random.Range(1.5f, 5f) + Vector3.up * 1.2f,
                        Random.Range(0.5f, 0.9f) * radius * 0.6f, Random.Range(0.3f, 0.6f), Color.white);
            }

            // Dust, low and fast, all round.
            Vector3 side = Vector3.Cross(surface, Mathf.Abs(surface.y) < 0.9f ? Vector3.up : Vector3.right).normalized, other = Vector3.Cross(surface, side);
            int puffs = 30;
            for (int i = 0; i < puffs; i++)
            {
                float angle = (i + Random.value) / puffs * Mathf.PI * 2f;
                Vector3 way = side * Mathf.Cos(angle) + other * Mathf.Sin(angle);
                _dust.Emit(at + way * radius * 0.12f + surface * 0.12f, way * Random.Range(1.3f, 2.9f) * radius + surface * Random.Range(0.1f, 0.9f),
                    Random.Range(0.14f, 0.27f) * radius, Random.Range(0.7f, 1.5f), new Color(0.6f, 0.56f, 0.5f, Random.Range(0.22f, 0.42f)));
            }
            // Earth and stones, big slow ones and small fast ones.
            for (int i = 0; i < 46; i++)
            {
                bool big = i % 5 == 0;
                Vector3 way = (surface * Random.Range(0.5f, 1.5f) + Random.insideUnitSphere).normalized;
                float shade = Random.Range(0.13f, 0.34f);
                _chips.Emit(at + surface * 0.08f, way * (big ? Random.Range(3.5f, 8f) : Random.Range(6f, 16f)), big ? Random.Range(0.05f, 0.1f) : Random.Range(0.018f, 0.045f),
                    Random.Range(0.8f, 1.7f), new Color(shade, shade * 0.94f, shade * 0.86f));
            }
            for (int i = 0; i < 40; i++)
                _sparks.Emit(at + surface * 0.15f, (Random.onUnitSphere + surface * 0.55f).normalized * Random.Range(9f, 26f),
                    Random.Range(0.010f, 0.022f), Random.Range(0.15f, 0.55f), SparkColor);
            // The haze that is left.
            for (int i = 0; i < 7; i++)
                _smoke.Emit(at + surface * Random.Range(0.3f, 0.9f) + Random.insideUnitSphere * radius * 0.22f, Random.insideUnitSphere * 0.5f + Vector3.up * Random.Range(0.2f, 0.6f),
                    Random.Range(0.3f, 0.5f) * radius, Random.Range(2.6f, 4.4f), new Color(0.44f, 0.42f, 0.39f, 0.2f));

            _scorches.Place(at, surface, radius * 0.62f, Color.white, 45f, 0.6f);
            Exploded?.Invoke(point, radius);
        }

        // ------------------------------------------------------------------ per frame

        void Update()
        {
            if (!_ready) return;
            float dt = Time.deltaTime;

            if (_flashTimer > 0f)
            {
                _flashTimer -= dt;
                if (_flashTimer <= 0f)
                {
                    _flash.SetActive(false);
                    _flashLight.enabled = false;
                }
            }

            for (int i = 0; i < WorldFlashCount; i++)
            {
                ref WorldFlash flash = ref _worldFlashes[i];
                if (flash.Timer <= 0f) continue;
                flash.Timer -= dt;
                if (flash.Timer <= 0f) flash.Transform.gameObject.SetActive(false);
            }

            for (int i = 0; i < TracerCount; i++)
            {
                if (_tracers[i].Active) UpdateTracer(ref _tracers[i], dt);
            }

            _marks.Update();
            _blasts.Update(dt, transform.position);
            _holes.Update(dt);
            _scorches.Update(dt);
            _rings.Update(dt);
            _lights.Update(dt);
        }

        /// <summary>Runs after the player's update, so projectile positions use this frame's tick blend.</summary>
        void LateUpdate()
        {
            if (!_ready || _player == null || _player.Projectiles == null) return;

            for (int i = 0; i < ProjectileCount; i++) _projectiles[i].Seen = false;

            float alpha = _player.TickAlpha;
            var live = _player.Projectiles.Live;
            for (int n = 0; n < live.Count; n++)
            {
                Projectile projectile = live[n];
                for (int i = 0; i < ProjectileCount; i++)
                {
                    ref ProjectileVisual visual = ref _projectiles[i];
                    if (!visual.Active || visual.Id != projectile.Id) continue;

                    visual.Seen = true;
                    visual.Age += Time.deltaTime;
                    float settle = 1f - Mathf.Clamp01(visual.Age / MuzzleBlendTime);
                    Vector3 position = Vector3.Lerp(projectile.PreviousPosition, projectile.Position, alpha);
                    visual.Transform.position = position + visual.MuzzleOffset * settle;
                    if (visual.Tumbles) Tumble(ref visual, projectile);
                    else if (projectile.Velocity.sqrMagnitude > 0.01f)
                        visual.Transform.rotation = Quaternion.LookRotation(projectile.Velocity);
                    if (!visual.Tumbles && visual.Spin != Vector3.zero)
                    {
                        visual.SpinAngle += visual.Spin * Time.deltaTime;
                        visual.Model.localRotation = Quaternion.Euler(visual.SpinAngle);
                    }
                    // Start the trail once the projectile is on its real path, not from where it was parked.
                    if (!visual.Trail.emitting && visual.Trail.sharedMaterial != null && visual.Transform.position.y > -500f && visual.Age > 0f)
                    {
                        visual.Trail.Clear();
                        visual.Trail.emitting = visual.Trail.time > 0f;
                    }
                    break;
                }
            }

            // Anything the simulation no longer has is gone.
            for (int i = 0; i < ProjectileCount; i++)
            {
                ref ProjectileVisual visual = ref _projectiles[i];
                if (!visual.Active || visual.Seen) continue;
                visual.Active = false;
                visual.Trail.emitting = false;
                visual.Trail.Clear();
                visual.Transform.gameObject.SetActive(false);
            }
        }

        /// <summary>Turns a grenade: end over end through the air, a new spin off each bounce, rolling as fast as it travels, and still once it lies.</summary>
        static void Tumble(ref ProjectileVisual visual, in Projectile projectile)
        {
            const float airSpin = 430f, fastestRoll = 1500f;
            float dt = Time.deltaTime;
            Vector3 flat = new Vector3(projectile.Velocity.x, 0f, projectile.Velocity.z);
            float speed = flat.magnitude;
            Vector3 axis = speed > 0.01f ? Vector3.Cross(Vector3.up, flat / speed) : Vector3.zero;
            bool touched = projectile.SinceTouch < visual.SinceTouch;
            bool rolling = projectile.SinceTouch < 0.07f && projectile.SinceTouch < projectile.Age - 0.01f && Mathf.Abs(projectile.Velocity.y) < 0.6f;
            Vector3 roll = axis * Mathf.Min(speed / Mathf.Max(0.02f, projectile.Stats.projectileRadius) * Mathf.Rad2Deg, fastestRoll);

            if (projectile.Resting) visual.Rate = Vector3.zero;
            else if (rolling) visual.Rate = Vector3.Lerp(visual.Rate, roll, 1f - Mathf.Exp(-18f * dt));
            else if (touched && projectile.SinceTouch < projectile.Age - 0.01f) visual.Rate = roll * 0.6f + Random.insideUnitSphere * Mathf.Min(420f, 60f * speed);
            else if (visual.Age <= dt * 1.5f) visual.Rate = axis * airSpin + Random.insideUnitSphere * 120f;
            visual.SinceTouch = projectile.SinceTouch;

            float turning = visual.Rate.magnitude;
            if (turning > 0.01f) visual.Turn = Quaternion.AngleAxis(turning * dt, visual.Rate / turning) * visual.Turn;
            visual.Transform.rotation = Quaternion.identity;
            visual.Model.localRotation = visual.Turn;
        }

        /// <summary>Takes down everything still showing, for a new round.</summary>
        public void ClearWorld()
        {
            if (!_ready) return;
            for (int i = 0; i < TracerCount; i++)
            {
                ref Tracer tracer = ref _tracers[i];
                tracer.Active = false;
                tracer.Impact = false;
                tracer.Line.enabled = false;
                tracer.Round.gameObject.SetActive(false);
            }
            _marks.Clear();
            _blasts.HideAll();
            _holes.HideAll();
            _scorches.HideAll();
            _rings.HideAll();
            _sparks.Clear();
            _dust.Clear();
            _smoke.Clear();
            _fire.Clear();
            _energy.Clear();
            _chips.Clear();
            _splinters.Clear();
            _blood.Clear();
        }

        // ------------------------------------------------------------------ helpers

        static bool Flashes(WeaponBuild build)
        {
            ShotSoundKind kind = build.Weapon.audio.kind;
            bool bang = kind == ShotSoundKind.Ballistic || kind == ShotSoundKind.Energy || kind == ShotSoundKind.Thump;
            return bang && !build.Suppressed && build.Weapon.stats.ballistics != BallisticsType.Melee;
        }

        static float Scale(WeaponBuild build) => Mathf.Lerp(0.8f, 1.5f, Mathf.Clamp01(build.Weapon.audio.weight));

        static Color FlashTint(WeaponBuild build)
        {
            Color color = build.Weapon.audio.kind == ShotSoundKind.Energy ? Lighten(build.Weapon.view.accentColor, 0.2f) : FlashColor;
            return Hdr(color, 1f) * 1.2f;
        }

        static Color LightColor(WeaponBuild build) =>
            build.Weapon.audio.kind == ShotSoundKind.Energy ? build.Weapon.view.accentColor : FlashColor;

        /// <summary>A colour moved towards white, for things that glow.</summary>
        static Color Lighten(Color color, float amount)
        {
            Color c = Color.Lerp(color, Color.white, amount);
            c.a = 1f;
            return c;
        }

        /// <summary>A tint for a renderer's own colour, which replaces the material's glow, so it carries the glow itself.</summary>
        static Color Hdr(Color color, float alpha) =>
            new Color(color.r * EffectResources.Glow, color.g * EffectResources.Glow, color.b * EffectResources.Glow, alpha);

        void Tint(Renderer renderer, Color color)
        {
            _block ??= new MaterialPropertyBlock();
            _block.SetColor(EffectResources.ColorProperty, color);
            renderer.SetPropertyBlock(_block);
        }

        static void SetTrail(TrailRenderer trail, Material material, Color color, float startWidth, float endWidth, float time)
        {
            trail.sharedMaterial = material;
            trail.startColor = color;
            trail.endColor = new Color(color.r, color.g, color.b, 0f);
            trail.startWidth = startWidth;
            trail.endWidth = endWidth;
            trail.time = time;
        }

        void UpdateTracer(ref Tracer tracer, float dt)
        {
            tracer.Travelled += BulletSpeed * dt;

            // The round has arrived: it is gone, and whatever it struck shows it.
            if (tracer.Travelled >= tracer.Length)
            {
                if (tracer.Round.gameObject.activeSelf) tracer.Round.gameObject.SetActive(false);
                if (tracer.Impact)
                {
                    tracer.Impact = false;
                    PlayImpact(tracer.ImpactPoint, tracer.ImpactNormal, tracer.ImpactTravel, tracer.ImpactSize);
                }
            }

            // The streak catches up with where the round stopped, then it is over.
            float tail = Mathf.Max(0f, tracer.Travelled - StreakLength);
            if (tail >= tracer.Length)
            {
                tracer.Active = false;
                tracer.Line.enabled = false;
                return;
            }

            float head = Mathf.Min(tracer.Travelled, tracer.Length);
            Vector3 front = tracer.From + tracer.Direction * head;
            tracer.Line.SetPosition(0, tracer.From + tracer.Direction * tail);
            tracer.Line.SetPosition(1, front);
            // Sized to be seen far off, not to fill the view up close: the round and its
            // streak shrink as they come near the camera, and vanish inside a metre and a half.
            float away = (front - transform.position).magnitude;
            float size = Mathf.Clamp(away / TracerFullSizeAt, 0.08f, 1f);
            tracer.Line.widthMultiplier = size;
            if (tracer.Travelled < tracer.Length)
            {
                tracer.Round.position = front;
                tracer.Round.localScale = BulletSize * size;
                bool show = away > TracerNearest;
                if (tracer.Round.gameObject.activeSelf != show) tracer.Round.gameObject.SetActive(show);
            }
        }

        static Gradient SmokeFade()
        {
            var gradient = new Gradient();
            gradient.SetKeys(
                new[] { new GradientColorKey(Color.white, 0f), new GradientColorKey(Color.white, 1f) },
                new[] { new GradientAlphaKey(0f, 0f), new GradientAlphaKey(1f, 0.12f), new GradientAlphaKey(0.6f, 0.5f), new GradientAlphaKey(0f, 1f) });
            return gradient;
        }

        static Gradient FireFade()
        {
            var gradient = new Gradient();
            gradient.SetKeys(
                new[]
                {
                    new GradientColorKey(new Color(1f, 0.95f, 0.8f), 0f),
                    new GradientColorKey(new Color(1f, 0.6f, 0.2f), 0.25f),
                    new GradientColorKey(new Color(0.8f, 0.22f, 0.06f), 0.6f),
                    new GradientColorKey(new Color(0.15f, 0.05f, 0.02f), 1f),
                },
                new[] { new GradientAlphaKey(1f, 0f), new GradientAlphaKey(0.9f, 0.5f), new GradientAlphaKey(0f, 1f) });
            return gradient;
        }

        /// <summary>
        /// A muzzle flash: two crossed flames along the barrel (+Z) and a star facing forward.
        /// Two parts, for the flame and star materials.
        /// </summary>
        static Mesh FlashMesh()
        {
            if (_flashMesh != null) return _flashMesh;
            const float length = 0.26f, width = 0.07f, star = 0.09f;
            var mesh = new Mesh { name = "Muzzle Flash" };
            mesh.vertices = new[]
            {
                new Vector3(0f, -width, 0f), new Vector3(0f, width, 0f), new Vector3(0f, width, length), new Vector3(0f, -width, length),
                new Vector3(-width, 0f, 0f), new Vector3(width, 0f, 0f), new Vector3(width, 0f, length), new Vector3(-width, 0f, length),
                new Vector3(-star, -star, 0.01f), new Vector3(star, -star, 0.01f), new Vector3(star, star, 0.01f), new Vector3(-star, star, 0.01f),
            };
            mesh.uv = new[]
            {
                new Vector2(0f, 0f), new Vector2(0f, 1f), new Vector2(1f, 1f), new Vector2(1f, 0f),
                new Vector2(0f, 0f), new Vector2(0f, 1f), new Vector2(1f, 1f), new Vector2(1f, 0f),
                new Vector2(0f, 0f), new Vector2(1f, 0f), new Vector2(1f, 1f), new Vector2(0f, 1f),
            };
            var white = new Color32(255, 255, 255, 255);
            mesh.colors32 = new[] { white, white, white, white, white, white, white, white, white, white, white, white };
            mesh.subMeshCount = 2;
            mesh.SetTriangles(new[] { 0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7 }, 0);
            mesh.SetTriangles(new[] { 8, 9, 10, 8, 10, 11 }, 1);
            mesh.RecalculateBounds();
            _flashMesh = mesh;
            return mesh;
        }
    }
}
