using System.Collections.Generic;
using UnityEngine;
using Recoil.Client.Cosmetics;
using Recoil.Client.Settings;
using Recoil.Shared.Loadouts;
using Recoil.Shared.Weapons;

namespace Recoil.Client.Weapons
{
    /// <summary>What the first-person weapon model needs for one rendered frame.</summary>
    public struct ViewModelInput
    {
        public float AdsAmount;
        public bool Sprinting;
        /// <summary>Hands are busy (mantling, throwing): drop it out of view.</summary>
        public bool Lowered;
        /// <summary>
        /// How far the weapon is through being pulled out (0 to 1; 1 when it is not), and through
        /// being put away (0 to 1; 0 when it is not). The model rises and drops with these, so it
        /// is up exactly when the weapon can fire, however quick or slow that weapon is.
        /// </summary>
        public float Drawn, PutAway;
        public bool Reloading;
        /// <summary>How long the reload has gone on and how long all of it takes, in seconds; for a gun loaded a round at a time, opening it and each round.</summary>
        public float ReloadElapsed, ReloadTotal, ReloadIntro, RoundTime;
        /// <summary>Rounds in the gun, and when full (0 for what uses none).</summary>
        public int Rounds, Capacity;
        /// <summary>Charge weapons: 0..1 while the trigger is held.</summary>
        public float Charge;
        /// <summary>Do not draw the model at all (a full-screen scope is up).</summary>
        public bool Hidden;
        /// <summary>0 = standing still, 1 = sprint speed. 0 while airborne.</summary>
        public float MoveAmount;
        public float Yaw;
        public float Pitch;
        public bool Airborne;
        /// <summary>How fast the player is rising or falling, in m/s.</summary>
        public float VerticalSpeed;
        /// <summary>The trigger is being held back.</summary>
        public bool Trigger;
    }

    /// <summary>
    /// The weapon you see in first person. Purely cosmetic: it is posed from weapon and
    /// movement state each frame and never feeds back into the simulation. The model itself
    /// comes from <see cref="ViewModelBuilder"/>; its parts and the hands that load it follow
    /// <see cref="GunHandling"/>; and how the whole of it moves is worked out here, so there are no
    /// animation clips.
    /// </summary>
    public sealed class WeaponViewModel : MonoBehaviour
    {
        static readonly Vector3 SprintOffset = new Vector3(-0.06f, -0.035f, -0.05f);
        static readonly Vector3 SprintEuler = new Vector3(14f, -32f, 12f);
        static readonly Vector3 HandgunSprintOffset = new Vector3(-0.02f, -0.07f, -0.06f);
        static readonly Vector3 HandgunSprintEuler = new Vector3(32f, -8f, 4f);
        static readonly Vector3 LoweredOffset = new Vector3(0f, -0.34f, -0.05f);
        static readonly Vector3 LoweredEuler = new Vector3(28f, 0f, 0f);
        const float SwingTime = 0.3f;
        /// <summary>What a gun turns about as it is tipped to load it, in its own frame: about its grip.</summary>
        public static readonly Vector3 TipPivot = new Vector3(0f, -0.05f, 0f);

        ViewModelLayout _layout;
        FirstPersonArms _arms;
        Transform _muzzleAnchor;

        float _kick, _kickVelocity;
        float _sprintBlend, _lowerBlend = 1f;
        float _swing;
        Vector2 _sway;
        float _bobTime, _breathTime, _move, _float, _floatVelocity, _fell;
        bool _wasAirborne;
        NearView _near;
        float _lastYaw, _lastPitch;
        bool _hasLastAngles;

        /// <summary>
        /// Follows the muzzle of whichever weapon is shown. It outlives weapon switches, so
        /// effects can stay parented to it.
        /// </summary>
        public Transform Muzzle
        {
            get
            {
                if (_muzzleAnchor == null)
                {
                    _muzzleAnchor = new GameObject("MuzzleAnchor").transform;
                    _muzzleAnchor.SetParent(transform, false);
                }
                return _muzzleAnchor;
            }
        }

        /// <summary>
        /// Where the muzzle really is in the world, for what leaves it: it is drawn much nearer the
        /// eye (see <see cref="NearView"/>). Up against a wall, this side of it.
        /// </summary>
        public Vector3 MuzzlePoint => Near.TrueInFront(Muzzle.position);

        NearView Near => _near != null ? _near : _near = NearView.On(transform);

        /// <summary>A hand or a part of the gun has just done something that makes a sound.</summary>
        public event System.Action<HandlingCue> Handled;

        WeaponBuild _shownBuild;
        SightDots _builtDots;

        void OnEnable()
        {
            if (CosmeticsLibrary.Local != null) CosmeticsLibrary.Local.Changed += OnLookChanged;
            GameSettings.Changed += OnSettingsChanged;
        }

        void OnDisable()
        {
            if (CosmeticsLibrary.Local != null) CosmeticsLibrary.Local.Changed -= OnLookChanged;
            GameSettings.Changed -= OnSettingsChanged;
        }

        /// <summary>New colours for a handgun's sight dots: rebuild it with them.</summary>
        void OnSettingsChanged()
        {
            if (_shownBuild != null && GameSettings.PistolDots != _builtDots) Show(_shownBuild);
        }

        /// <summary>A new skin chosen while this weapon is out: put it on straight away.</summary>
        void OnLookChanged()
        {
            if (_shownBuild != null) Show(_shownBuild);
        }

        /// <summary>The armor on the arms that hold the weapon, from the next <see cref="Show"/>. Null for none.</summary>
        public ArmorData Armor { get; set; }

        /// <summary>Replaces the model with the one for this weapon and its attachments, in the player's skin for it.</summary>
        public void Show(WeaponBuild build)
        {
            if (_layout.Root != null) Destroy(_layout.Root.gameObject);
            Near.Open();

            _shownBuild = build;
            _builtDots = GameSettings.PistolDots;
            _layout = ViewModelBuilder.Build(transform, build, CosmeticsLibrary.SkinFor(build.Weapon.weaponId));
            if (_layout.Handling != null) _layout.Handling.Heard += cue => Handled?.Invoke(cue);
            try
            {
                _arms = FirstPersonArms.Attach(_layout, CosmeticsLibrary.Local?.Look, transform, Armor);
            }
            catch (System.Exception e)
            {
                // The weapon is still there to shoot with; only the arms are missing.
                _arms = null;
                Debug.LogException(e, this);
            }
            _kick = _kickVelocity = 0f;
            _swing = 0f;
            // Starts out of view; Drawn brings it up as it is pulled out.
            _layout.Root.localPosition = _layout.HipPosition + LoweredOffset;
            _layout.Root.localRotation = Quaternion.Euler(_layout.HipEuler);
            Near.Refresh();
            Near.Dress(_layout.Root);
            Near.Shut();
        }

        /// <summary>Turns the weapon over to have a look at it, or stops looking. Shooting, aiming, running or loading it stops it too.</summary>
        public void Inspect() => _layout.Handling?.Inspect();

        /// <summary>Call once for every shot fired or swing started.</summary>
        public void OnFired(WeaponBuild build)
        {
            if (_layout.Kind == ViewModelKind.Blade)
            {
                _swing = SwingTime;
                return;
            }

            _layout.Handling?.Fired();

            // Heavier-hitting weapons kick the model harder.
            WeaponStats stats = build.Weapon.stats;
            float punch = stats.damage * Mathf.Max(1, stats.pellets);
            _kickVelocity += Mathf.Lerp(12f, 34f, Mathf.InverseLerp(15f, 130f, punch));
        }

        public void Tick(in ViewModelInput input, float deltaTime)
        {
            if (_layout.Root == null) return;
            float dt = Mathf.Min(deltaTime, 1f / 30f);
            // Posed at its true size, beside arms of their true length, and drawn in at the end.
            Near.Open();

            if (_layout.Root.gameObject.activeSelf == input.Hidden) _layout.Root.gameObject.SetActive(!input.Hidden);

            // The gun's own parts and the hands that work them: loading it, or working its bolt.
            GunHandling handling = _layout.Handling;
            handling?.Tick(new HandlingInput
            {
                Reloading = input.Reloading, Elapsed = input.ReloadElapsed, Total = input.ReloadTotal,
                IntroTime = input.ReloadIntro, RoundTime = input.RoundTime,
                Rounds = input.Rounds, Capacity = input.Capacity, FingerOff = input.Sprinting,
                Trigger = input.Trigger, Aiming = input.AdsAmount > 0.02f || input.Lowered || input.Drawn < 1f || input.PutAway > 0f,
            }, deltaTime);
            foreach (GunPart part in _layout.Parts != null ? (IEnumerable<GunPart>)_layout.Parts.Values : System.Array.Empty<GunPart>()) part.Apply();
            // Loading it takes both hands off a run.
            bool running = input.Sprinting && !(handling != null && handling.Busy);

            _sprintBlend = Mathf.MoveTowards(_sprintBlend, running ? 1f : 0f, dt / 0.16f);
            _lowerBlend = Mathf.MoveTowards(_lowerBlend, input.Lowered ? 1f : 0f, dt / (input.Lowered ? 0.12f : 0.24f));
            // Out of view as far as the weapon is from being ready: rising as it is pulled out, dropping as it is put away.
            float swap = Mathf.Max(1f - Mathf.SmoothStep(0f, 1f, Mathf.Clamp01(input.Drawn)), Mathf.SmoothStep(0f, 1f, Mathf.Clamp01(input.PutAway)));
            float lowered = Mathf.Max(_lowerBlend, swap);

            // Recoil kick: an impulse per shot, pulled back by a damped spring.
            const float stiffness = 260f, damping = 26f;
            _kickVelocity += (-stiffness * _kick - damping * _kickVelocity) * dt;
            _kick += _kickVelocity * dt;

            // Sway: the weapon lags slightly behind the view as it turns.
            if (!_hasLastAngles)
            {
                _lastYaw = input.Yaw;
                _lastPitch = input.Pitch;
                _hasLastAngles = true;
            }
            float yawRate = Mathf.DeltaAngle(_lastYaw, input.Yaw) / Mathf.Max(deltaTime, 0.0001f);
            float pitchRate = (input.Pitch - _lastPitch) / Mathf.Max(deltaTime, 0.0001f);
            _lastYaw = input.Yaw;
            _lastPitch = input.Pitch;
            var swayTarget = new Vector2(
                Mathf.Clamp(-yawRate * 0.00012f, -0.025f, 0.025f),
                Mathf.Clamp(pitchRate * 0.00012f, -0.025f, 0.025f));
            _sway = Vector2.Lerp(_sway, swayTarget, 1f - Mathf.Exp(-12f * dt));

            float ads = Mathf.SmoothStep(0f, 1f, input.AdsAmount);

            // Steps: the weapon dips as each foot lands and swings a little from side to side,
            // more at a run, much less when aiming. Two steps to each cycle of _bobTime.
            // They die away as the feet leave the ground and come back with the next step, so that a
            // jump at a run is one movement, not a stop and a start.
            _move = Mathf.MoveTowards(_move, input.Airborne ? 0f : input.MoveAmount, dt * (input.Airborne ? 2.8f : 4.5f));
            float move = _move;
            _bobTime += dt * Mathf.Lerp(7.5f, 12.5f, move) * (move > 0.02f ? 1f : 0f) * (input.Airborne ? 0.35f : 1f);
            float stride = move * (1f - 0.85f * ads) * (1f + 0.6f * _sprintBlend);
            float dip = Mathf.Abs(Mathf.Sin(_bobTime));
            var bob = new Vector3(Mathf.Sin(_bobTime) * 0.009f, -dip * 0.009f + 0.0045f, 0f) * stride;
            var bobTurn = new Vector3(dip * 1.2f, Mathf.Sin(_bobTime) * 1.1f, Mathf.Sin(_bobTime) * -1.8f) * stride;

            // Breathing while standing still: a slow rise and fall, smaller when aiming.
            _breathTime += dt * 1.6f;
            float breath = (1f - move) * (1f - 0.7f * ads);
            bob += new Vector3(0f, Mathf.Sin(_breathTime) * 0.0016f, 0f) * breath;
            bobTurn += new Vector3(Mathf.Sin(_breathTime) * 0.35f, Mathf.Sin(_breathTime * 0.5f) * 0.2f, 0f) * breath;

            // It has weight: it hangs back as the player goes up, floats as they come down, and
            // sinks into the hands on landing, further the harder it was, all on one soft spring.
            if (input.Airborne) _fell = Mathf.Max(0f, -input.VerticalSpeed);
            if (_wasAirborne && !input.Airborne) _floatVelocity -= Mathf.Clamp((_fell - 1f) * 0.07f, 0f, 0.5f);
            _wasAirborne = input.Airborne;
            float hang = input.Airborne ? Mathf.Clamp(input.VerticalSpeed * -0.0026f, -0.015f, 0.015f) : 0f;
            _floatVelocity += (110f * (hang - _float) - 17f * _floatVelocity) * dt;
            _float = Mathf.Clamp(_float + _floatVelocity * dt, -0.05f, 0.03f);
            float loose = 1f - 0.65f * ads;
            bob += new Vector3(0f, _float * loose, 0f);
            bobTurn += new Vector3(_float * -130f * loose, 0f, _float * 45f * loose);

            Vector3 position = Vector3.Lerp(_layout.HipPosition, _layout.AdsPosition, ads);
            // A gun is canted at the hip and comes level as it is raised to aim; a blade only turns a little.
            Quaternion rotation = Quaternion.Slerp(Quaternion.Euler(_layout.HipEuler), Quaternion.identity,
                _layout.Kind == ViewModelKind.Gun || _layout.Kind == ViewModelKind.Launcher ? ads : ads * 0.3f);

            float sprint = _sprintBlend * (1f - ads);
            position += (_layout.Handgun ? HandgunSprintOffset : SprintOffset) * sprint;
            rotation *= Quaternion.Euler((_layout.Handgun ? HandgunSprintEuler : SprintEuler) * sprint);

            // Tipped about where the grip is, so it turns in the hand that holds it.
            if (handling != null)
            {
                Quaternion tip = Quaternion.Euler(handling.TipTurn * (1f - 0.6f * ads));
                position += handling.Tip * (1f - 0.6f * ads) + rotation * (TipPivot - tip * TipPivot);
                rotation *= tip;
            }
            position += LoweredOffset * lowered;
            rotation *= Quaternion.Euler(LoweredEuler * lowered);

            float kickScale = Mathf.Lerp(1f, 0.5f, ads);
            position += new Vector3(_sway.x, _sway.y, 0f) * (1f - 0.7f * ads) + bob;
            position += Vector3.back * (_kick * 0.06f * kickScale);
            rotation *= Quaternion.Euler(-_kick * 3.2f * kickScale + bobTurn.x, bobTurn.y, bobTurn.z);

            // Charging: the weapon draws back and trembles harder as power builds.
            if (input.Charge > 0f)
            {
                float tremble = input.Charge * 0.004f;
                position += new Vector3(Random.Range(-tremble, tremble), Random.Range(-tremble, tremble), -0.03f * input.Charge);
            }

            // A blade sweeps across the view from right to left.
            if (_swing > 0f)
            {
                _swing -= dt;
                float t = 1f - Mathf.Clamp01(_swing / SwingTime);
                float arc = Mathf.Sin(t * Mathf.PI);
                position += new Vector3(Mathf.Lerp(0.08f, -0.32f, t), 0.06f * arc, 0.12f * arc);
                rotation *= Quaternion.Euler(Mathf.Lerp(-10f, 35f, t), Mathf.Lerp(40f, -75f, t), -30f * arc);
            }

            _layout.Root.localPosition = position;
            _layout.Root.localRotation = rotation;

            _arms?.Update();

            Transform anchor = Muzzle;
            anchor.SetPositionAndRotation(_layout.Muzzle.position, _layout.Muzzle.rotation);
            Near.Shut();
        }
    }
}
