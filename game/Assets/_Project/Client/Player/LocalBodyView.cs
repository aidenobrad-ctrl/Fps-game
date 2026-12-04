using UnityEngine;
using UnityEngine.Rendering;
using Recoil.Client.Cosmetics;
using Recoil.Client.Visuals;
using Recoil.Client.Weapons;
using Recoil.Shared.Cosmetics;
using Recoil.Shared.Movement;
using Recoil.Shared.Weapons;

namespace Recoil.Client.Player
{
    /// <summary>
    /// The player's own body, the same soldier everyone else sees, in the player's own look.
    /// Look down and there are your chest, belt, legs and boots, walking, crouching and sliding
    /// as you do; on the ground is your whole shadow, head, arms and gun included.
    ///
    /// It is two soldiers posed alike. The one you see has its head (with the hair and
    /// headgear on it) and its arms folded away to nothing: the camera sits where the head
    /// would be, and the arms you see are the first-person ones on the weapon. It stands a
    /// little behind the eye, further the more you look down, so the camera never ends up
    /// inside the chest. The other is all there but drawn only as a shadow, holding your
    /// weapon. Neither has a collider, so nothing about it can be hit or block a shot.
    ///
    /// Crouched or sliding, the eye drops further than the body's hips do, which put the
    /// camera inside the vest, and all there was to see was armour. So the body you see
    /// crouches as deep as the eye goes (as far as its legs bend), and every frame, whatever
    /// the pose, it is moved back until the camera is clear in front of its chest: the chest and
    /// vest's own shape is measured from the model (<see cref="BodyProfile"/>).
    /// </summary>
    [DefaultExecutionOrder(50)]
    public sealed class LocalBodyView : MonoBehaviour
    {
        // How far the seen body stands behind the eye: a little looking ahead, more looking down.
        const float BackLevel = 0.08f, BackDown = 0.3f;
        // Folded away rather than removed, so the skin round the neck and shoulders closes up.
        static readonly Vector3 Folded = Vector3.one * 0.001f;
        /// <summary>
        /// How far in front of the chest (or above it) the camera is kept: the near clip plane
        /// (0.03 m) and its corners, and a little more.
        /// </summary>
        const float Clearance = 0.08f;

        LocalPlayerController _player;
        Transform _view;
        float _standEyeHeight;
        Transform _seenRoot, _shadowRoot;
        CharacterLookView _seen, _shadow;
        Transform _gun;
        WeaponBuild _held;
        CharacterLook _look;
        bool _shown = true;
        // The parts of the body the camera is kept out of: the chest and vest, and the belt and hips.
        static readonly string[] Kept = { "Torso", "Pelvis" };
        readonly BodyProfile[] _profiles = new BodyProfile[2];
        readonly Transform[] _keptBones = new Transform[2];
        readonly Vector3[] _keptPivots = new Vector3[2];

        /// <summary>Gives <paramref name="player"/> a body. Returns null (and the player has hands only, as before) if the soldier model is missing.</summary>
        /// <param name="camera">The camera, so the body is kept clear of where it really is (a landing dips it). May be null: then the eye.</param>
        public static LocalBodyView Attach(LocalPlayerController player, float standEyeHeight, Transform camera = null)
        {
            if (player == null || !SoldierView.Available) return null;
            var view = player.gameObject.AddComponent<LocalBodyView>();
            view._player = player;
            view._view = camera;
            view._standEyeHeight = standEyeHeight;
            try
            {
                view.Build();
            }
            catch (System.Exception e)
            {
                Debug.LogError("Recoil: the player's own body could not be built; playing with hands only. The cause follows.");
                Debug.LogException(e);
                Destroy(view);
                return null;
            }
            return view;
        }

        void Build()
        {
            _seenRoot = new GameObject("Own Body").transform;
            _seen = new CharacterLookView(_seenRoot, ShadowCastingMode.Off);
            _shadowRoot = new GameObject("Own Body Shadow").transform;
            _shadow = new CharacterLookView(_shadowRoot, ShadowCastingMode.ShadowsOnly);
            if (_seen.Soldier == null || _shadow.Soldier == null) throw new System.InvalidOperationException("the soldier model could not be built");

            SoldierView seen = _seen.Soldier;
            seen.Bone("Head").localScale = Folded;
            seen.Bone("UpperArmL").localScale = Folded;
            seen.Bone("UpperArmR").localScale = Folded;
            for (int i = 0; i < Kept.Length; i++)
            {
                _profiles[i] = ModelLibrary.Profile(SoldierView.Set, Kept[i]);
                _keptBones[i] = seen.Bone(Kept[i]);
                _keptPivots[i] = seen.Pivot(Kept[i]);
            }
            if (_profiles[0] == null) Debug.LogWarning("Recoil: the soldier's chest could not be measured; crouching may put the camera inside your own body.");
            _seen.SetSide(false, false);
            _shadow.SetSide(false, false);
            Dress();
        }

        /// <summary>The player's look, as chosen on the Customize screen; again whenever it changes.</summary>
        void Dress()
        {
            CharacterLook look = CosmeticsLibrary.Local?.Look ?? _look ?? new CharacterLook();
            if (ReferenceEquals(look, _look)) return;
            _look = look;
            _seen.Apply(look);
            _shadow.Apply(look);
            _held = null;     // the weapon skin may have changed with it
        }

        /// <summary>The weapon in the shadow's hands, in the player's skin: rebuilt when the weapon in hand changes.</summary>
        void Arm()
        {
            WeaponBuild build = _player.Simulation != null ? _player.ActiveBuild : null;
            if (ReferenceEquals(build, _held)) return;
            _held = build;
            SoldierView soldier = _shadow.Soldier;
            if (_gun != null) Destroy(_gun.gameObject);
            _gun = null;
            soldier.Hold(null, null);
            if (build == null) return;

            ViewModelLayout layout = ViewModelBuilder.Build(soldier.WeaponMount, build, _look?.SkinFor(build.Weapon.weaponId), castShadows: true);
            _gun = layout.Root;
            if (_gun == null) return;
            _gun.localPosition = layout.Handgun ? new Vector3(-0.14f, -0.06f, 0.36f) : new Vector3(0f, 0f, -layout.RearZ - 0.03f);
            _gun.localRotation = layout.Kind == ViewModelKind.Blade || layout.Kind == ViewModelKind.Thrown ? Quaternion.Euler(-60f, 0f, 0f) : Quaternion.identity;
            foreach (Renderer renderer in _gun.GetComponentsInChildren<Renderer>(true))
                renderer.shadowCastingMode = ShadowCastingMode.ShadowsOnly;
            soldier.Hold(layout.Grip, layout.Support);
        }

        void LateUpdate()
        {
            if (_player == null || _seen == null) return;
            bool show = _player.Alive && _player.isActiveAndEnabled;
            if (show != _shown)
            {
                _shown = show;
                _seenRoot.gameObject.SetActive(show);
                _shadowRoot.gameObject.SetActive(show);
            }
            if (!show) return;

            Dress();
            Arm();

            MotorState motor = _player.MotorState;
            float yaw = _player.ViewYaw, pitch = _player.ViewPitch;
            Quaternion facing = Quaternion.Euler(0f, yaw, 0f);
            Vector3 feet = _player.ViewFeet;
            var motion = new SoldierMotion
            {
                Velocity = motor.Velocity,
                Yaw = yaw,
                Pitch = pitch,
                EyeHeight = _player.ViewEyeHeight,
                StandEyeHeight = _standEyeHeight,
                Stance = motor.Stance,
                Grounded = motor.Grounded,
            };

            // The shadow stands exactly where the player is, aiming where they aim.
            _shadowRoot.SetPositionAndRotation(feet, facing);
            _shadow.Animate(motion, Time.deltaTime);

            // The body you see stays upright under you (only looking up leans it back), a step behind the eye.
            float down = Mathf.Clamp01(pitch / 70f);
            _seenRoot.SetPositionAndRotation(feet - facing * Vector3.forward * Mathf.Lerp(BackLevel, BackDown, down), facing);
            motion.Pitch = Mathf.Min(pitch, 0f) * 0.5f;
            // Crouched, its hips drop as far as the eye does, not the share others see.
            motion.EyeHeight = _standEyeHeight - (_standEyeHeight - motion.EyeHeight) / SoldierView.CrouchShare;
            _seen.Animate(motion, Time.deltaTime);
            // Where the camera really is: the eye, dipped by a landing.
            KeepClear(_view != null ? _view.position : feet + Vector3.up * _player.ViewEyeHeight);
        }

        /// <summary>
        /// Moves the body you see back, along the way its chest faces, until the camera at
        /// <paramref name="camera"/> is at least <see cref="Clearance"/> in front of the chest
        /// and vest and of the belt and hips, or clear above them. Usually nothing to do
        /// standing; in a crouch, a slide or a hard landing it is what keeps the camera out of
        /// the armour.
        /// </summary>
        void KeepClear(Vector3 camera)
        {
            Transform torso = _keptBones[0];
            if (torso == null) return;
            // Twice: moving back for one part can leave a little to make up for the other, turned differently.
            for (int pass = 0; pass < 2; pass++)
            {
                float back = 0f;
                for (int i = 0; i < Kept.Length; i++)
                {
                    if (_profiles[i] == null || _keptBones[i] == null) continue;
                    // The bones rest unturned at their joints, so this is the camera in the rest pose's frame.
                    Vector3 rest = _keptBones[i].InverseTransformPoint(camera) + _keptPivots[i];
                    back = Mathf.Max(back, _profiles[i].ShortBy(rest, Clearance));
                }
                if (back <= 0f) return;
                _seenRoot.position -= torso.forward * back;
            }
        }

        // A player switched off (between rounds, say) takes their body with them; LateUpdate brings it back.
        void OnDisable()
        {
            _shown = false;
            if (_seenRoot != null) _seenRoot.gameObject.SetActive(false);
            if (_shadowRoot != null) _shadowRoot.gameObject.SetActive(false);
        }

        void OnDestroy()
        {
            _seen?.Destroy();
            _shadow?.Destroy();
            if (_seenRoot != null) Destroy(_seenRoot.gameObject);
            if (_shadowRoot != null) Destroy(_shadowRoot.gameObject);
        }
    }
}
