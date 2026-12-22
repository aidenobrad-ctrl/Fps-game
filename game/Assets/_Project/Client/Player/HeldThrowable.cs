using UnityEngine;
using Recoil.Client.Cosmetics;
using Recoil.Client.Visuals;
using Recoil.Client.Weapons;
using Recoil.Shared.Cosmetics;
using Recoil.Shared.Loadouts;
using Recoil.Shared.Weapons;

namespace Recoil.Client.Player
{
    /// <summary>
    /// The grenade (or other throwable) in your hand, in the first-person view, while a throw
    /// is in hand. The gun goes down (see <c>ViewModelInput.Lowered</c>), and your right hand
    /// comes up from below holding the item itself, the same model that flies, pulls back a
    /// little through the wind-up, and holds there while the throw is held and aimed. Let go,
    /// and the arm swings forward as the item leaves it and drops out of view; interrupted,
    /// the hand goes down still holding it.
    ///
    /// The throw arc (<see cref="ThrowArc"/>) starts at the item in the hand, and the thrown
    /// item's own flight is drawn from where the hand let it go (<see cref="TakeRelease"/>).
    /// </summary>
    [DefaultExecutionOrder(55)]
    public sealed class HeldThrowable : MonoBehaviour
    {
        // The pose of the hand's grip, in the camera's space: held up to throw, out of view below, and swung through.
        static readonly Vector3 HeldAt = new Vector3(0.15f, -0.115f, 0.33f);
        static readonly Vector3 HeldEuler = new Vector3(-10f, -48f, -28f);
        static readonly Vector3 BelowAt = new Vector3(0.2f, -0.4f, 0.22f);
        static readonly Vector3 BelowEuler = new Vector3(25f, -48f, -28f);
        static readonly Vector3 SwungAt = new Vector3(0.05f, -0.26f, 0.5f);
        static readonly Vector3 SwungEuler = new Vector3(35f, -35f, -15f);
        /// <summary>Through the wind-up the hand draws back by this much, to throw.</summary>
        static readonly Vector3 DrawnBack = new Vector3(0.02f, 0.025f, -0.045f);
        /// <summary>Where the item sits in the closed hand, and how it is turned (fuse up), in the grip's frame.</summary>
        static readonly Vector3 InHand = new Vector3(-0.012f, 0.015f, 0.008f);
        static readonly Vector3 InHandEuler = new Vector3(-90f, 0f, 0f);
        /// <summary>The arc starts this far up and forward of the item's middle: from its top, not inside it.</summary>
        static readonly Vector3 LineFrom = new Vector3(0f, 0.025f, 0.02f);

        const float RaiseTime = 0.14f, SwingTime = 0.12f, DropTime = 0.16f;
        /// <summary>How long the point it was let go from is kept for the thrown item's picture to start at (online, the news comes later).</summary>
        const float ReleaseKept = 0.75f;

        LocalPlayerController _player;
        NearView _near;
        Transform _root, _grip, _item;
        FirstPersonArms _arms;
        UtilityDefinition _built;
        CharacterLook _builtLook;
        int _builtLayers;
        bool _builtOk;

        float _raise;          // 0 below, 1 held up
        float _swing = -1f;    // after a throw: 0 to 1 through the swing and drop; -1 when not swinging
        UtilityDefinition _holding;
        float _time;

        WeaponStats _releasedStats;
        Vector3 _releasedAt;
        float _releasedTime = -10f;

        /// <summary>The item is in the hand and in view this frame.</summary>
        public bool Showing { get; private set; }
        /// <summary>Where the arc starts: the top of the item in the hand, in the world. Only while <see cref="Showing"/>.</summary>
        public Vector3 LineStart => _grip != null ? _near.True(_grip.TransformPoint(InHand + LineFrom)) : transform.position;

        public static HeldThrowable Attach(LocalPlayerController player, Transform viewModel)
        {
            if (player == null || viewModel == null) return null;
            var held = viewModel.gameObject.AddComponent<HeldThrowable>();
            held._player = player;
            held._near = NearView.On(viewModel);
            player.UtilityThrown += held.OnThrown;
            return held;
        }

        /// <summary>
        /// Where a thrown item's picture should start: where the hand is letting go of it, or
        /// let go of one with these stats just now. Offline the picture is asked for in the
        /// same moment as the throw, before the hand has heard of it; online, when the server's
        /// word comes, after. Each release is given out once.
        /// </summary>
        public bool TakeRelease(WeaponStats stats, out Vector3 from)
        {
            from = default;
            if (stats == null) return false;
            if (Showing && _holding != null && ReferenceEquals(stats, _holding.projectile) && _item != null)
            {
                from = _near.True(_item.position);
                return true;
            }
            if (!ReferenceEquals(stats, _releasedStats) || Time.time - _releasedTime > ReleaseKept) return false;
            from = _releasedAt;
            _releasedStats = null;
            return true;
        }

        void OnThrown(UtilityDefinition item)
        {
            if (item == null || _holding == null) return;
            // Let go from where it is now (this frame's pose is not laid out yet; last frame's is close).
            _releasedStats = item.projectile;
            _releasedAt = _item != null && _item.gameObject.activeInHierarchy ? _near.True(_item.position) : transform.position;
            _releasedTime = Time.time;
            _swing = 0f;
            if (_item != null) _item.gameObject.SetActive(false);
        }

        void LateUpdate()
        {
            // Posed at its true size, and drawn in in front of everything (see NearView).
            _near.Open();
            Follow();
            _near.Shut();
        }

        void Follow()
        {
            float dt = Time.deltaTime;
            _time += dt;
            UtilityBelt belt = _player != null && _player.Simulation != null ? _player.Utilities : null;
            int slot = belt != null && _player.Alive && _player.isActiveAndEnabled ? belt.ThrowingSlot : -1;
            UtilityDefinition item = slot >= 0 ? belt.GetItem(slot) : null;

            if (item != null)
            {
                if (!ReferenceEquals(item, _holding) || _swing >= 0f)
                {
                    // A new throw: up from below, item in hand.
                    _holding = item;
                    _swing = -1f;
                    if (!Build(item))
                    {
                        Hide();
                        return;
                    }
                    if (_item != null) _item.gameObject.SetActive(true);
                }
                _raise = Mathf.MoveTowards(_raise, 1f, dt / RaiseTime);
                // Drawn back through the wind-up, all the way once it is held and aimed.
                float wound = belt.IsAiming || item.throwTime <= 0f ? 1f : 1f - Mathf.Clamp01(belt.ThrowTimer / item.throwTime);
                float up = Smooth(_raise);
                Vector3 at = Vector3.Lerp(BelowAt, HeldAt + DrawnBack * Smooth(wound), up);
                Quaternion turn = Quaternion.Euler(Vector3.Lerp(BelowEuler, HeldEuler, up));
                // A little breath while it is held.
                at.y += 0.002f * Mathf.Sin(_time * 1.8f) * up;
                Pose(at, turn, true);
                return;
            }

            if (_holding != null && _swing >= 0f)
            {
                // Let go: the arm swings through, then drops out of view.
                _swing = Mathf.MoveTowards(_swing, 1f, dt / (SwingTime + DropTime));
                float t = _swing * (SwingTime + DropTime);
                Vector3 at;
                Quaternion turn;
                if (t < SwingTime)
                {
                    float s = Smooth(t / SwingTime);
                    at = Vector3.Lerp(HeldAt + DrawnBack, SwungAt, s);
                    turn = Quaternion.Euler(Vector3.Lerp(HeldEuler, SwungEuler, s));
                }
                else
                {
                    float s = Smooth((t - SwingTime) / DropTime);
                    at = Vector3.Lerp(SwungAt, BelowAt, s);
                    turn = Quaternion.Euler(Vector3.Lerp(SwungEuler, BelowEuler, s));
                }
                Pose(at, turn, false);
                if (_swing >= 1f) Finish();
                return;
            }

            if (_holding != null && _raise > 0f)
            {
                // Interrupted: down it goes, still in hand.
                _raise = Mathf.MoveTowards(_raise, 0f, dt / RaiseTime);
                float up = Smooth(_raise);
                Pose(Vector3.Lerp(BelowAt, HeldAt, up), Quaternion.Euler(Vector3.Lerp(BelowEuler, HeldEuler, up)), false);
                if (_raise <= 0f) Finish();
                return;
            }

            Hide();
        }

        void Pose(Vector3 at, Quaternion turn, bool holding)
        {
            if (_root == null) return;
            if (!_root.gameObject.activeSelf) _root.gameObject.SetActive(true);
            _grip.localPosition = at;
            _grip.localRotation = turn;
            _arms?.Update();
            Showing = holding && _item != null && _item.gameObject.activeSelf;
        }

        void Finish()
        {
            _holding = null;
            _swing = -1f;
            _raise = 0f;
            Hide();
        }

        void Hide()
        {
            Showing = false;
            if (_root != null && _root.gameObject.activeSelf) _root.gameObject.SetActive(false);
        }

        /// <summary>The hand, arm and item for this throwable, in the player's look and armor; again if any of them has changed.</summary>
        bool Build(UtilityDefinition item)
        {
            CharacterLook look = CosmeticsLibrary.Local?.Look;
            int layers = _player.Loadout?.Armor != null ? _player.Loadout.Armor.arms : 0;
            if (ReferenceEquals(item, _built) && ReferenceEquals(look, _builtLook) && layers == _builtLayers) return _builtOk;
            if (_root != null) Destroy(_root.gameObject);
            _root = _grip = _item = null;
            _arms = null;
            _built = item;
            _builtLook = look;
            _builtLayers = layers;
            try
            {
                _root = new GameObject("Throwable In Hand").transform;
                _root.SetParent(transform, false);
                _grip = new GameObject("Grip").transform;
                _grip.SetParent(_root, false);
                _grip.localPosition = BelowAt;
                _grip.localRotation = Quaternion.Euler(BelowEuler);

                string modelName = ProjectileModels.For(item.utilityId, item.projectile);
                ModelMesh model = modelName != null ? ModelLibrary.Get(ProjectileModels.Set, modelName) : null;
                if (model != null)
                {
                    var itemObject = new GameObject(item.utilityId);
                    _item = itemObject.transform;
                    _item.SetParent(_grip, false);
                    _item.localPosition = InHand;
                    _item.localRotation = Quaternion.Euler(InHandEuler);
                    ModelLibrary.Attach(itemObject, model,
                        zone => WeaponFx.ProjectileMaterial(zone, modelName, item.color, item.color), castShadows: false);
                }

                var layout = new ViewModelLayout
                {
                    // (The hand goes with the grip, which is what moves.)
                    Root = _grip,
                    Grip = _grip,
                    Kind = ViewModelKind.Thrown,
                    OneHanded = true,
                    Handling = new GunHandling(null, HandHolds.Of(HandHolds.Thrown), null, default),
                };
                _arms = FirstPersonArms.Attach(layout, look, transform, _player.Loadout?.Armor);
                _near.Dress(_root);
                _root.gameObject.SetActive(false);
                _builtOk = _item != null || _arms != null;
                return _builtOk;
            }
            catch (System.Exception e)
            {
                // The throw still works, and the arc still shows; only the hand is missing.
                Debug.LogError("Recoil: the grenade in hand could not be built; throwing without it. The cause follows.");
                Debug.LogException(e, this);
                if (_root != null) Destroy(_root.gameObject);
                _root = _grip = _item = null;
                _arms = null;
                _builtOk = false;
                return false;
            }
        }

        static float Smooth(float t)
        {
            t = Mathf.Clamp01(t);
            return t * t * (3f - 2f * t);
        }

        void OnDestroy()
        {
            if (_player != null) _player.UtilityThrown -= OnThrown;
            if (_root != null) Destroy(_root.gameObject);
        }
    }
}
