using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.UIElements;
using Recoil.Client.FiringRange;
using Recoil.Client.Audio;
using Recoil.Client.Loadouts;
using Recoil.Client.Player;
using Recoil.Client.Settings;
using Recoil.Client.Visuals;
using Recoil.Shared.Combat;
using Recoil.Shared.Loadouts;
using Recoil.Shared.Movement;
using Recoil.Shared.Simulation;
using Recoil.Shared.Weapons;
using Cursor = UnityEngine.Cursor;

namespace Recoil.Client.UI
{
    /// <summary>
    /// The in-game HUD and pause menu, built with UI Toolkit. The layout lives in
    /// Resources/UI/HudLayout.uxml and the look in HudStyles.uss; this class only moves
    /// data into it: crosshair spread, optics, ammo, weapon slots, utility, hit markers,
    /// damage numbers, movement readout, session stats, the loadout screen and a few settings.
    /// </summary>
    [RequireComponent(typeof(UIDocument))]
    public sealed class HudController : MonoBehaviour
    {
        const int DamageNumberCount = 32;
        const float DamageNumberLife = 0.8f;
        const float HitMarkerTime = 0.18f;
        const float CrosshairThickness = 4f;
        const float CrosshairLength = 10f;
        const float SlowRefreshInterval = 0.1f;

        static readonly Color HitColor = Color.white;
        /// <summary>A shot that rang off someone's weapon.</summary>
        static readonly Color WeaponHitColor = new Color(0.55f, 0.82f, 1f);
        /// <summary>A shot that landed on armor, which took some of it.</summary>
        static readonly Color ArmorHitColor = new Color(0.62f, 0.74f, 0.86f);
        static readonly Color HeadshotColor = new Color(1f, 0.72f, 0.1f);
        static readonly Color KillColor = new Color(1f, 0.33f, 0.27f);

        // Body hits are small and white (steel grey-blue where armor took some of it); head hits are big, gold and pop in, so the two can be
        // told apart at a glance. A finishing hit is red, and bigger again if it was to the head.
        const float BodyNumberSize = 22f, HeadNumberSize = 36f, KillNumberSize = 30f, HeadKillNumberSize = 42f;
        const float PopTime = 0.14f;
        // Hits on the same target this close together are one number: a whole shotgun blast reads as one total.
        const float MergeWindow = 0.08f;

        struct DamageNumber
        {
            public Label Label;
            public Vector3 World;
            public float Age;
            public float Drift;
            public bool Active;
            public object Target;
            public float Damage;
            public bool Head, Killed, Armored;
            /// <summary>How much bigger it starts than it settles. Head hits pop harder.</summary>
            public float Pop;
        }

        LocalPlayerController _player;
        Camera _camera;
        RangeStats _stats;
        LoadoutLibrary _library;
        LoadoutPanel _loadoutPanel;

        VisualElement _root;
        bool _ready;

        VisualElement _lineTop, _lineBottom, _lineLeft, _lineRight, _centreDot;
        VisualElement _reticle, _reticleDot, _reticleCross, _reticleChevron;
        VisualElement _scope, _scopeHousing, _scopeMiddle, _scopeLens, _scopeReticle;
        Label _scopeInfo;
        // The reticle as last painted, and whether the sight settings have changed since.
        (ScopeReticle Style, ReticleInk Ink, GlowColour Glow) _paintedReticle;
        bool _sightsChanged = true;
        Texture2D _scopeReticleTexture;
        float _shownLensSize = -1f;
        Vector2 _scopeSway;
        Vector2 _lastViewAngles;
        bool _haveViewAngles;
        float _scopeClock;
        int _rangeMetres = -1;
        string _shownScopeInfo;
        VisualElement _hitMarker;
        VisualElement[] _hitTicks;
        VisualElement _damageLayer, _hints, _pause, _slots, _utilities, _quick, _quickList;
        VisualElement _reloadBar, _reloadFill, _chargeBar, _chargeFill;
        Label _rangefinder, _ammoMag, _ammoReserve, _weaponStatus, _weaponName, _moveState, _moveSpeed;
        Label _statAccuracy, _statHeadshots, _statShots, _statKills, _statTtk;
        Label _loadoutTitle;
        VisualElement[] _slotCards = new VisualElement[0];
        static readonly string[] SlotRoles = { "PRIMARY", "SECONDARY", "MELEE" };
        VisualElement[] _utilityRows = new VisualElement[0];
        Label[] _utilityCounts = new Label[0];
        int[] _shownUtilityCharges = new int[0];
        static readonly string[] UtilityKeys = { "G", "F" };

        readonly DamageNumber[] _numbers = new DamageNumber[DamageNumberCount];
        int _nextNumber;

        const int HurtCount = 6;
        const float HurtLife = 1.3f;

        struct HurtArc
        {
            public VisualElement Pivot, Bar;
            public Vector3 Source;
            public float Age, Strength;
            public bool Active;
        }

        readonly HurtArc[] _hurts = new HurtArc[HurtCount];
        int _nextHurt;
        Label _fps;
        float _fpsSmoothed;
        string _shownFps;
        bool _showDebug;

        float _gap = 12f;
        float _hitTimer, _hitDuration = HitMarkerTime, _hitScale = 1f;
        float _slowTimer;
        int _shownAmmo = int.MinValue, _shownStatsVersion = -1;
        string _shownStatus;
        bool _shownReloadBar, _shownChargeBar, _shownScope;
        ReticleStyle _shownReticle = (ReticleStyle)255;

        public bool IsPaused { get; private set; }

        /// <summary>The quick loadout picker is open.</summary>
        public bool IsQuickSwapOpen { get; private set; }
        bool _resumeInputNextFrame;

        public event Action ResetStatsRequested;

        /// <summary>Resources path of the panel settings asset the Project Doctor generates.</summary>
        public const string PanelResource = "UI/HudPanel";
        public const string ThemeResource = "UI/RecoilTheme";

        /// <summary>Creates the HUD object, its panel and its document.</summary>
        public static HudController Create()
        {
            var go = new GameObject("HUD");
            var document = go.AddComponent<UIDocument>();
            document.panelSettings = LoadPanel();
            document.visualTreeAsset = Resources.Load<VisualTreeAsset>("UI/HudLayout");

            var hud = go.AddComponent<HudController>();
            hud.BuildView(document);
            return hud;
        }

        /// <summary>The panel every screen of the game draws on.</summary>
        public static PanelSettings LoadPanel()
        {
            // Prefer the saved asset: it is what makes a built player include UI Toolkit's shaders.
            var asset = Resources.Load<PanelSettings>(PanelResource);
            if (asset != null) return asset;

            var settings = ScriptableObject.CreateInstance<PanelSettings>();
            settings.name = "HUD Panel (runtime)";
            ConfigurePanel(settings, Resources.Load<ThemeStyleSheet>(ThemeResource));
            return settings;
        }

        /// <summary>The HUD scales from a 1920x1080 reference by screen height. Shared with the Editor tool that saves the asset.</summary>
        public static void ConfigurePanel(PanelSettings settings, ThemeStyleSheet theme)
        {
            settings.themeStyleSheet = theme;
            settings.scaleMode = PanelScaleMode.ScaleWithScreenSize;
            settings.referenceResolution = new Vector2Int(1920, 1080);
            settings.screenMatchMode = PanelScreenMatchMode.MatchWidthOrHeight;
            settings.match = 1f;
        }

        void BuildView(UIDocument document)
        {
            _root = document.rootVisualElement;
            if (_root == null || _root.Q<VisualElement>("hud") == null)
            {
                Debug.LogError("Recoil HUD: could not load Resources/UI/HudLayout.uxml. The game runs, but without a HUD.");
                return;
            }

            _root.pickingMode = PickingMode.Ignore;
            _root.style.position = Position.Absolute;
            _root.style.left = 0f;
            _root.style.top = 0f;
            _root.style.right = 0f;
            _root.style.bottom = 0f;

            var styles = Resources.Load<StyleSheet>("UI/HudStyles");
            if (styles != null) _root.styleSheets.Add(styles);
            else Debug.LogWarning("Recoil HUD: Resources/UI/HudStyles.uss not found; the HUD will be unstyled.");

            _lineTop = _root.Q<VisualElement>("ch-top");
            _lineBottom = _root.Q<VisualElement>("ch-bottom");
            _lineLeft = _root.Q<VisualElement>("ch-left");
            _lineRight = _root.Q<VisualElement>("ch-right");
            _centreDot = _root.Q<VisualElement>("ch-dot");
            _reticle = _root.Q<VisualElement>("reticle");
            _reticleDot = _root.Q<VisualElement>("ret-dot");
            _reticleCross = _root.Q<VisualElement>("ret-cross");
            _reticleChevron = _root.Q<VisualElement>("ret-chevron");
            _scope = _root.Q<VisualElement>("scope");
            _scopeHousing = _root.Q<VisualElement>("scope-housing");
            _scopeMiddle = _root.Q<VisualElement>("scope-middle");
            _scopeLens = _root.Q<VisualElement>("scope-lens");
            _scopeReticle = _root.Q<VisualElement>("scope-reticle");
            _scopeInfo = _root.Q<Label>("scope-info");
            _scopeLens.style.backgroundImage = new StyleBackground(ToTexture("Scope Lens", ScopePainter.PaintLens(LensTextureSize), LensTextureSize));
            GameSettings.Changed += OnSettingsChanged;

            _hitMarker = _root.Q<VisualElement>("hitmarker");
            _hitTicks = new VisualElement[_hitMarker.childCount];
            for (int i = 0; i < _hitTicks.Length; i++) _hitTicks[i] = _hitMarker[i];

            _damageLayer = _root.Q<VisualElement>("damage-layer");
            _hints = _root.Q<VisualElement>("hints");
            _pause = _root.Q<VisualElement>("pause");
            _slots = _root.Q<VisualElement>("slots");
            _utilities = _root.Q<VisualElement>("utilities");
            _quick = _root.Q<VisualElement>("quick");
            _quickList = _root.Q<VisualElement>("quick-list");
            _loadoutTitle = _root.Q<Label>("loadout-title");
            Label updateName = _root.Q<Label>("update-name");
            if (updateName != null) updateName.text = "RECOIL  ·  " + Recoil.Client.Duel.DuelUi.LatestUpdate;
            _reloadBar = _root.Q<VisualElement>("reload-bar");
            _reloadFill = _root.Q<VisualElement>("reload-fill");
            _chargeBar = _root.Q<VisualElement>("charge-bar");
            _chargeFill = _root.Q<VisualElement>("charge-fill");

            _rangefinder = _root.Q<Label>("rangefinder");
            _ammoMag = _root.Q<Label>("ammo-mag");
            _ammoReserve = _root.Q<Label>("ammo-reserve");
            _weaponStatus = _root.Q<Label>("weapon-status");
            _weaponName = _root.Q<Label>("weapon-name");
            _moveState = _root.Q<Label>("move-state");
            _moveSpeed = _root.Q<Label>("move-speed");
            _statAccuracy = _root.Q<Label>("stat-accuracy");
            _statHeadshots = _root.Q<Label>("stat-headshots");
            _statShots = _root.Q<Label>("stat-shots");
            _statKills = _root.Q<Label>("stat-kills");
            _statTtk = _root.Q<Label>("stat-ttk");

            for (int i = 0; i < DamageNumberCount; i++)
            {
                var label = new Label { pickingMode = PickingMode.Ignore };
                label.AddToClassList("damage-number");
                _damageLayer.Add(label);
                _numbers[i].Label = label;
            }

            // Hurt arcs: each a pivot at the screen centre, turned to face where a hit came
            // from, with a red bar out at the edge of a circle round the crosshair.
            VisualElement hurtLayer = _root.Q<VisualElement>("hurt-layer");
            for (int i = 0; i < HurtCount; i++)
            {
                var pivot = new VisualElement { pickingMode = PickingMode.Ignore };
                pivot.AddToClassList("hurt-pivot");
                var bar = new VisualElement { pickingMode = PickingMode.Ignore };
                bar.AddToClassList("hurt-bar");
                pivot.Add(bar);
                hurtLayer.Add(pivot);
                pivot.style.display = DisplayStyle.None;
                _hurts[i].Pivot = pivot;
                _hurts[i].Bar = bar;
            }
            _fps = _root.Q<Label>("fps");
            UiSounds.Attach(_pause);
            UiSounds.Attach(_quick);

            BindSettings();
            _ready = true;
        }

        void BindSettings()
        {
            _root.Q<Button>("btn-resume").clicked += () => SetPaused(false);
            Button settings = _root.Q<Button>("btn-settings");
            if (settings != null) settings.clicked += () => SettingsScreen.Open();
            Button customize = _root.Q<Button>("btn-customize");
            if (customize != null) customize.clicked += () => CustomizeScreen.Open(Cosmetics.CosmeticsLibrary.Local, _library);
            _root.Q<Button>("btn-reset").clicked += () => ResetStatsRequested?.Invoke();
            _root.Q<Button>("btn-quit").clicked += Quit;
        }

        public void Bind(LocalPlayerController player, Camera playerCamera, RangeStats stats, LoadoutLibrary library)
        {
            _player = player;
            _camera = playerCamera;
            _stats = stats;
            _library = library;
            _player.HitConfirmed += OnHitConfirmed;
            _player.LoadoutChanged += OnLoadoutChanged;
            _player.ActiveWeaponChanged += OnActiveWeaponChanged;
            _library.Changed += OnLibraryChanged;

            if (!_ready) return;
            _loadoutPanel = new LoadoutPanel(_root.Q<VisualElement>("loadouts"), library);
            // Deploy: the chosen loadout is already equipped; close the menu and get back in.
            _loadoutPanel.DeployRequested += () => SetPaused(false);
            OnLoadoutChanged();
            OnActiveWeaponChanged(player.ActiveBuild);
            OnLibraryChanged();
        }

        void OnDestroy()
        {
            GameSettings.Changed -= OnSettingsChanged;
            if (_scopeReticleTexture != null) Destroy(_scopeReticleTexture);
            if (_library != null) _library.Changed -= OnLibraryChanged;
            if (_loadoutPanel != null) _loadoutPanel.Dispose();
            if (_player == null) return;
            _player.HitConfirmed -= OnHitConfirmed;
            _player.LoadoutChanged -= OnLoadoutChanged;
            _player.ActiveWeaponChanged -= OnActiveWeaponChanged;
        }

        public void SetPaused(bool paused)
        {
            bool wasPaused = IsPaused;
            IsPaused = paused;

            if (_player != null) _player.InputEnabled = !paused;
            Cursor.lockState = paused ? CursorLockMode.None : CursorLockMode.Locked;
            Cursor.visible = paused;
            if (_ready) _pause.style.display = paused ? DisplayStyle.Flex : DisplayStyle.None;

            if (paused && !wasPaused && _ready)
            {
                foreach (VisualElement card in _pause.Children()) UiMotion.Enter(card);
            }
            if (paused)
            {
                SetQuickSwapOpen(false);
            }
            if (_loadoutPanel != null) _loadoutPanel.SetOpen(paused);
            if (wasPaused && !paused) GameSettings.Save();
        }

        /// <summary>
        /// The quick picker: every loadout on one small list, chosen by number key or click.
        /// It stands in for choosing a loadout between rounds until there are rounds.
        /// </summary>
        public void SetQuickSwapOpen(bool open)
        {
            if (!_ready || open == IsQuickSwapOpen || (open && IsPaused)) return;
            IsQuickSwapOpen = open;
            _quick.style.display = open ? DisplayStyle.Flex : DisplayStyle.None;

            if (open)
            {
                _player.InputEnabled = false;
                Cursor.lockState = CursorLockMode.None;
                Cursor.visible = true;
                RebuildQuickSwapList();
            }
            else if (!IsPaused)
            {
                Cursor.lockState = CursorLockMode.Locked;
                Cursor.visible = false;
                // Wait a frame before handing input back, so the number key that picked a
                // loadout is not also read as "switch to weapon slot".
                _resumeInputNextFrame = true;
            }
        }

        void RebuildQuickSwapList()
        {
            _quickList.Clear();
            IReadOnlyList<LoadoutData> all = _library.Custom;
            for (int i = 0; i < all.Count; i++)
            {
                string id = all[i].id;
                string number = i < 9 ? (i + 1) + "   " : "     ";
                var button = new Button(() => QuickEquip(id)) { text = number + all[i].name + "   " + QuickContents(all[i]) };
                button.AddToClassList("quick-item");
                button.EnableInClassList("quick-item--active", id == _library.EquippedId);
                _quickList.Add(button);
            }
        }

        /// <summary>The primary and the secondary, in brackets, so the quick list says what each loadout is.</summary>
        string QuickContents(LoadoutData data)
        {
            Loadout loadout = LoadoutRules.Resolve(data, _library.Catalog);
            string primary = loadout.Weapons[0] != null ? loadout.Weapons[0].Weapon.displayName : "-";
            string secondary = loadout.Weapons[1] != null ? loadout.Weapons[1].Weapon.displayName : "-";
            return "(" + primary + " / " + secondary + ")";
        }

        void QuickEquip(string id)
        {
            _library.Equip(id);
            SetQuickSwapOpen(false);
        }

        void OnApplicationFocus(bool hasFocus)
        {
            // Coming back to the window: take the mouse again unless a menu is open.
            if (hasFocus && !IsPaused)
            {
                Cursor.lockState = CursorLockMode.Locked;
                Cursor.visible = false;
            }
        }

        /// <summary>If anything listens, the pause menu's last button asks it instead of closing the game.</summary>
        public event Action QuitRequested;

        /// <summary>
        /// Switches the HUD between its firing range and match forms: in a match the range's
        /// key hints, stats panel and "Reset stats" button are hidden, and the last button
        /// of the pause menu reads as given.
        /// </summary>
        public void SetMatchMode(string quitLabel)
        {
            if (!_ready) return;
            _hints.style.display = DisplayStyle.None;
            _root.Q<VisualElement>("range-stats").style.display = DisplayStyle.None;
            // The match puts your health where the speed readout sits in the range.
            _root.Q<VisualElement>("movement").style.display = DisplayStyle.None;
            _root.Q<Button>("btn-reset").style.display = DisplayStyle.None;
            SetQuitLabel(quitLabel);
        }

        public void SetQuitLabel(string label)
        {
            if (_ready) _root.Q<Button>("btn-quit").text = label;
        }

        void Quit()
        {
            if (QuitRequested != null)
            {
                QuitRequested();
                return;
            }
#if UNITY_EDITOR
            UnityEditor.EditorApplication.isPlaying = false;
#else
            Application.Quit();
#endif
        }

        // ------------------------------------------------------------------ loadout

        void OnLibraryChanged()
        {
            if (!_ready) return;
            LoadoutData equipped = _library.Equipped;
            _loadoutTitle.text = equipped != null ? equipped.name.ToUpperInvariant() : string.Empty;
        }

        /// <summary>Redraws the weapon slots: after a weapon of ours broke or one was taken.</summary>
        public void RefreshSlots() => OnLoadoutChanged();

        void OnLoadoutChanged()
        {
            if (!_ready) return;
            // Online, which of our slots are shot out of our hands.
            byte broken = _player.Session != null && _player.Session.Local != null ? _player.Session.Local.Broken : (byte)0;

            // One card per weapon slot along the bottom of the screen: the key that draws it,
            // what kind of slot it is, and the weapon's name. The one in hand is lit up.
            _slots.Clear();
            _slotCards = new VisualElement[_player.SlotCount];
            for (int i = 0; i < _slotCards.Length; i++)
            {
                WeaponBuild build = _player.GetBuild(i);
                var card = new VisualElement { pickingMode = PickingMode.Ignore };
                card.AddToClassList("slot");
                bool shotOut = build == null && (broken & (1 << i)) != 0;
                card.EnableInClassList("slot--empty", build == null);
                card.EnableInClassList("slot--broken", shotOut);

                var head = new VisualElement { pickingMode = PickingMode.Ignore };
                head.AddToClassList("slot-head");
                var key = new Label((i + 1).ToString()) { pickingMode = PickingMode.Ignore };
                key.AddToClassList("slot-key");
                var role = new Label(i < SlotRoles.Length ? SlotRoles[i] : "") { pickingMode = PickingMode.Ignore };
                role.AddToClassList("slot-role");
                head.Add(key);
                head.Add(role);

                var name = new Label(build != null ? build.Weapon.displayName.ToUpperInvariant() : shotOut ? "BROKEN" : "—") { pickingMode = PickingMode.Ignore };
                name.AddToClassList("slot-name");

                card.Add(head);
                card.Add(name);
                _slots.Add(card);
                _slotCards[i] = card;
            }
            HighlightSlot(_player.Inventory.ActiveIndex);

            _utilities.Clear();
            UtilityBelt belt = _player.Utilities;
            _utilityRows = new VisualElement[belt.SlotCount];
            _utilityCounts = new Label[belt.SlotCount];
            _shownUtilityCharges = new int[belt.SlotCount];
            for (int i = 0; i < belt.SlotCount; i++)
            {
                UtilityDefinition item = belt.GetItem(i);
                var row = new VisualElement { pickingMode = PickingMode.Ignore };
                row.AddToClassList("utility");

                var key = new Label(i < UtilityKeys.Length ? UtilityKeys[i] : string.Empty) { pickingMode = PickingMode.Ignore };
                key.AddToClassList("utility-key");
                var name = new Label(item != null ? item.displayName.ToUpperInvariant() : "-") { pickingMode = PickingMode.Ignore };
                name.AddToClassList("utility-name");
                var count = new Label { pickingMode = PickingMode.Ignore };
                count.AddToClassList("utility-count");

                row.Add(key);
                row.Add(name);
                row.Add(count);
                _utilities.Add(row);
                _utilityRows[i] = row;
                _utilityCounts[i] = count;
                _shownUtilityCharges[i] = -1;
            }
        }

        void OnActiveWeaponChanged(WeaponBuild build)
        {
            if (!_ready) return;

            _weaponName.text = build.Weapon.displayName.ToUpperInvariant();
            _shownAmmo = int.MinValue;

            HighlightSlot(_player.Inventory.ActiveIndex);
        }

        void HighlightSlot(int active)
        {
            for (int i = 0; i < _slotCards.Length; i++) _slotCards[i].EnableInClassList("slot--active", i == active);
        }

        // ------------------------------------------------------------------ per frame

        void Update()
        {
            if (_resumeInputNextFrame)
            {
                _resumeInputNextFrame = false;
                if (_player != null && !IsPaused && !IsQuickSwapOpen) _player.InputEnabled = true;
            }

            Keyboard keyboard = Keyboard.current;
            if (keyboard != null)
            {
                if (TextEntry.Active) { }
                else if (keyboard.escapeKey.wasPressedThisFrame)
                {
                    // The Customize screen, open over the pause menu, takes Esc for itself.
                    if (CustomizeScreen.IsOpen || SettingsScreen.IsOpen || PlayersScreen.IsOpen || ReportDialog.IsOpen) { }
                    else if (IsQuickSwapOpen) SetQuickSwapOpen(false);
                    else SetPaused(!IsPaused);
                }
                // The rest are ignored while the pause menu is up, where the same keys are typed into the name box.
                else if (!IsPaused)
                {
                    if (keyboard.f5Key.wasPressedThisFrame) ResetStatsRequested?.Invoke();
                    if (keyboard.f3Key.wasPressedThisFrame) _showDebug = !_showDebug;
                    if (keyboard.f1Key.wasPressedThisFrame && _ready)
                        _hints.style.display = _hints.resolvedStyle.display == DisplayStyle.None ? DisplayStyle.Flex : DisplayStyle.None;
                    if (keyboard.bKey.wasPressedThisFrame && _library != null) SetQuickSwapOpen(!IsQuickSwapOpen);
                    else if (IsQuickSwapOpen) HandleQuickSwapKeys(keyboard);
                }
            }

            if (!_ready || _player == null || _player.Inventory == null) return;

            float dt = Time.deltaTime;
            MotorState motor = _player.MotorState;
            WeaponSimulator inHand = _player.ActiveWeapon;
            WeaponState weapon = inHand.State;

            UpdateSights(inHand, weapon, dt);
            UpdateHitMarker(dt);
            UpdateDamageNumbers(dt);
            UpdateHurt(Time.unscaledDeltaTime);
            if (Time.unscaledDeltaTime > 0f) _fpsSmoothed = Mathf.Lerp(_fpsSmoothed <= 0f ? 60f : _fpsSmoothed, 1f / Time.unscaledDeltaTime, 0.05f);
            UpdateWeaponPanel(inHand, weapon);
            UpdateUtilities();

            _slowTimer -= dt;
            if (_slowTimer <= 0f)
            {
                _slowTimer = SlowRefreshInterval;
                UpdateMovementPanel(motor);
                UpdateRangefinder();
                UpdateFps();
            }

            if (_stats != null && _stats.Version != _shownStatsVersion) UpdateStatsPanel();
        }

        /// <summary>Adds a button to the pause menu, above Quit: "Players" in a match, for example.</summary>
        public void AddPauseButton(string label, Action onClick)
        {
            if (!_ready) return;
            Button quit = _root.Q<Button>("btn-quit");
            if (quit == null || quit.parent == null) return;
            var button = new Button(onClick) { text = label };
            button.AddToClassList("pause-button");
            button.AddToClassList("menu-button");
            quit.parent.Insert(quit.parent.IndexOf(quit), button);
        }

        /// <summary>
        /// A red arc round the crosshair pointing to where a hit came from. It keeps pointing
        /// there as you turn, and fades over a second or so.
        /// </summary>
        public void ShowHurt(Vector3 source, float strength)
        {
            if (!_ready) return;
            // A hit from the same direction as one already showing refreshes it.
            for (int i = 0; i < HurtCount; i++)
            {
                ref HurtArc arc = ref _hurts[i];
                if (!arc.Active || (arc.Source - source).sqrMagnitude > 1f) continue;
                arc.Age = 0f;
                arc.Strength = Mathf.Clamp01(Mathf.Max(arc.Strength, strength));
                return;
            }
            ref HurtArc fresh = ref _hurts[_nextHurt];
            _nextHurt = (_nextHurt + 1) % HurtCount;
            fresh.Source = source;
            fresh.Age = 0f;
            fresh.Strength = Mathf.Clamp01(strength);
            fresh.Active = true;
            fresh.Pivot.style.display = DisplayStyle.Flex;
        }

        void UpdateHurt(float dt)
        {
            if (_camera == null) return;
            Vector3 forward = _camera.transform.forward;
            forward.y = 0f;
            for (int i = 0; i < HurtCount; i++)
            {
                ref HurtArc arc = ref _hurts[i];
                if (!arc.Active) continue;
                arc.Age += dt;
                if (arc.Age >= HurtLife)
                {
                    arc.Active = false;
                    arc.Pivot.style.display = DisplayStyle.None;
                    continue;
                }
                Vector3 toward = arc.Source - _camera.transform.position;
                toward.y = 0f;
                float angle = toward.sqrMagnitude > 0.01f && forward.sqrMagnitude > 0.0001f ? Vector3.SignedAngle(forward, toward, Vector3.up) : 0f;
                arc.Pivot.style.rotate = new Rotate(new Angle(angle, AngleUnit.Degree));
                float fade = 1f - arc.Age / HurtLife;
                arc.Bar.style.opacity = Mathf.Clamp01(fade * 1.6f) * Mathf.Lerp(0.55f, 1f, arc.Strength);
                arc.Bar.style.width = Mathf.Lerp(70f, 130f, arc.Strength);
            }
        }

        void UpdateFps()
        {
            if (_fps == null) return;
            string text = GameSettings.ShowFps ? Mathf.RoundToInt(_fpsSmoothed) + " FPS   " + (1000f / Mathf.Max(1f, _fpsSmoothed)).ToString("0.0") + " ms" : "";
            // F3: what the last bullet did, and anything that has gone wrong in effects, sound or the HUD.
            if (_showDebug && _player != null)
            {
                text += (text.Length > 0 ? "\n" : "") + _player.DescribeLastShot();
                if (_player.LastFault.Length > 0) text += "\nfault: " + _player.LastFault;
            }
            if (text == _shownFps) return;
            _shownFps = text;
            _fps.text = text;
        }

        void HandleQuickSwapKeys(Keyboard keyboard)
        {
            IReadOnlyList<LoadoutData> all = _library.Custom;
            for (int i = 0; i < all.Count && i < 9; i++)
            {
                if (!keyboard[Key.Digit1 + i].wasPressedThisFrame) continue;
                QuickEquip(all[i].id);
                return;
            }
        }

        void UpdateUtilities()
        {
            UtilityBelt belt = _player.Utilities;
            for (int i = 0; i < _utilityCounts.Length && i < belt.SlotCount; i++)
            {
                int charges = belt.GetState(i).Charges;
                if (charges == _shownUtilityCharges[i]) continue;
                _shownUtilityCharges[i] = charges;
                _utilityCounts[i].text = "x" + charges;
                _utilityRows[i].EnableInClassList("utility--empty", charges <= 0);
            }
        }

        /// <summary>Hip-fire crosshair, optic reticle and scope view, blended by how far the weapon is aimed.</summary>
        void UpdateSights(WeaponSimulator inHand, in WeaponState weapon, float dt)
        {
            WeaponStats stats = inHand.Stats;
            bool melee = stats.ballistics == BallisticsType.Melee;
            ReticleStyle reticle = _player.ActiveBuild.Reticle;

            // Convert the spread cone into pixels at the current field of view, so the gap
            // between the lines is where shots can actually land.
            float panelHeight = _root.resolvedStyle.height;
            if (float.IsNaN(panelHeight) || panelHeight <= 0f) panelHeight = 1080f;

            float spread = inHand.CurrentSpread * Mathf.Deg2Rad;
            float halfFov = _camera.fieldOfView * 0.5f * Mathf.Deg2Rad;
            float target = Mathf.Tan(spread) / Mathf.Tan(halfFov) * (panelHeight * 0.5f) + 3f;
            _gap = Mathf.Lerp(_gap, target, 1f - Mathf.Exp(-30f * dt));

            const float t = CrosshairThickness, len = CrosshairLength;
            Place(_lineTop, -t * 0.5f, -(_gap + len), t, len);
            Place(_lineBottom, -t * 0.5f, _gap, t, len);
            Place(_lineLeft, -(_gap + len), -t * 0.5f, len, t);
            Place(_lineRight, _gap, -t * 0.5f, len, t);

            // The lines fade out as the sights come up. A blade has no spread to show.
            float aimed = Mathf.SmoothStep(0f, 1f, weapon.AdsAmount);
            float lines = melee ? 0f : 1f - aimed;
            _lineTop.style.opacity = lines;
            _lineBottom.style.opacity = lines;
            _lineLeft.style.opacity = lines;
            _lineRight.style.opacity = lines;

            bool optic = reticle == ReticleStyle.Dot || reticle == ReticleStyle.Cross || reticle == ReticleStyle.Chevron;
            _reticle.style.opacity = optic ? aimed : 0f;
            _centreDot.style.opacity = optic || reticle == ReticleStyle.Scope ? 1f - aimed : 1f;

            if (_sightsChanged) ApplySightLook();
            if (reticle != _shownReticle)
            {
                _shownReticle = reticle;
                _reticleDot.style.display = reticle == ReticleStyle.Dot ? DisplayStyle.Flex : DisplayStyle.None;
                _reticleCross.style.display = reticle == ReticleStyle.Cross ? DisplayStyle.Flex : DisplayStyle.None;
                _reticleChevron.style.display = reticle == ReticleStyle.Chevron ? DisplayStyle.Flex : DisplayStyle.None;
            }

            bool swapping = weapon.Phase == WeaponPhase.Holstering || weapon.Phase == WeaponPhase.Equipping;
            UpdateScope(reticle == ReticleStyle.Scope && !swapping ? weapon.AdsAmount : 0f, panelHeight, dt);
        }

        // ------------------------------------------------------------------ the scope

        const int LensTextureSize = 512, ReticleTextureSize = 1024;
        /// <summary>The scope's view comes in over this stretch of aiming, closing in from this much bigger.</summary>
        const float ScopeFrom = 0.78f, ScopeFull = 0.94f, ScopeCloseIn = 0.3f;

        void OnSettingsChanged() => _sightsChanged = true;

        /// <summary>The reticle and the optics' glow in the colours chosen in Settings, Sights: painted again only when they change.</summary>
        void ApplySightLook()
        {
            _sightsChanged = false;
            Color glow = SightLook.Glow(GameSettings.Glow);
            _reticleDot.style.backgroundColor = glow;
            _reticle.Query(className: "ret-line").ForEach(line => line.style.backgroundColor = glow);

            var look = (GameSettings.Reticle, GameSettings.ScopeLines, GameSettings.Glow);
            if (_scopeReticleTexture != null && look.Equals(_paintedReticle)) return;
            _paintedReticle = look;
            if (_scopeReticleTexture != null) Destroy(_scopeReticleTexture);
            _scopeReticleTexture = ToTexture("Scope Reticle",
                ScopePainter.PaintReticle(ReticleTextureSize, look.Reticle, SightLook.Ink(look.ScopeLines), glow), ReticleTextureSize);
            _scopeReticle.style.backgroundImage = new StyleBackground(_scopeReticleTexture);
        }

        /// <summary>
        /// The full scope: it comes in as the weapon is raised, the black closing in round the
        /// lens; its dark edge sways a little as the view turns and the player moves (the
        /// reticle stays at the centre, where the shots go); and under the crosshairs, the zoom
        /// and the distance to what is aimed at.
        /// </summary>
        void UpdateScope(float ads, float panelHeight, float dt)
        {
            Vector3 view = _camera.transform.eulerAngles;
            var angles = new Vector2(view.y, view.x);
            Vector2 turn = _haveViewAngles && dt > 0f
                ? new Vector2(Mathf.DeltaAngle(_lastViewAngles.x, angles.x), Mathf.DeltaAngle(_lastViewAngles.y, angles.y)) / dt
                : Vector2.zero;
            _lastViewAngles = angles;
            _haveViewAngles = true;

            float shown = Mathf.InverseLerp(ScopeFrom, ScopeFull, ads);
            bool scoped = shown > 0f;
            if (scoped != _shownScope)
            {
                _shownScope = scoped;
                _scope.style.display = scoped ? DisplayStyle.Flex : DisplayStyle.None;
                _scopeSway = Vector2.zero;
            }
            if (!scoped) return;

            // The lens is as wide as the screen is tall.
            if (!Mathf.Approximately(panelHeight, _shownLensSize))
            {
                _shownLensSize = panelHeight;
                _scopeLens.style.width = _scopeLens.style.height = panelHeight;
                _scopeMiddle.style.height = panelHeight;
                _scopeReticle.style.width = _scopeReticle.style.height = panelHeight;
                _scopeReticle.style.marginLeft = _scopeReticle.style.marginTop = -panelHeight * 0.5f;
            }

            float eased = shown * shown * (3f - 2f * shown);
            _scope.style.opacity = eased;
            float close = 1f + ScopeCloseIn * (1f - eased);
            _scopeHousing.style.scale = new Scale(new Vector3(close, close, 1f));
            _scopeReticle.style.scale = new Scale(new Vector3(close, close, 1f));

            // The sway: the housing lags the turn of the view, and bobs with a walk.
            _scopeClock += dt;
            Vector2 sway = Vector2.zero;
            if (GameSettings.ScopeSway)
            {
                float speed = _player.MotorState.HorizontalSpeed;
                sway = -turn * (panelHeight * 0.00045f)
                     + new Vector2(Mathf.Sin(_scopeClock * 6.5f), Mathf.Abs(Mathf.Cos(_scopeClock * 6.5f)) - 0.5f) * (speed * panelHeight * 0.0012f)
                     + new Vector2(Mathf.Sin(_scopeClock * 0.9f), Mathf.Sin(_scopeClock * 1.3f)) * (panelHeight * 0.003f);
                sway = Vector2.ClampMagnitude(sway, panelHeight * 0.06f);
            }
            _scopeSway = Vector2.Lerp(_scopeSway, sway, 1f - Mathf.Exp(-10f * dt));
            _scopeHousing.style.translate = new Translate(new Length(_scopeSway.x), new Length(_scopeSway.y), 0f);

            string info = _player.AimZoom.ToString("0.#") + "x" + (_rangeMetres >= 0 ? "     " + _rangeMetres + " m" : "");
            if (info != _shownScopeInfo)
            {
                _shownScopeInfo = info;
                _scopeInfo.text = info;
            }
        }

        static Texture2D ToTexture(string name, Color32[] pixels, int size)
        {
            var texture = new Texture2D(size, size, TextureFormat.RGBA32, true)
            {
                name = name,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = FilterMode.Trilinear,
                anisoLevel = 2,
            };
            texture.SetPixels32(pixels);
            texture.Apply(true, true);
            return texture;
        }

        static void Place(VisualElement element, float left, float top, float width, float height)
        {
            element.style.left = left;
            element.style.top = top;
            element.style.width = width;
            element.style.height = height;
        }

        void UpdateWeaponPanel(WeaponSimulator inHand, in WeaponState weapon)
        {
            WeaponStats stats = inHand.Stats;

            if (weapon.AmmoInMagazine != _shownAmmo)
            {
                _shownAmmo = weapon.AmmoInMagazine;
                if (stats.UsesAmmo)
                {
                    _ammoMag.text = _shownAmmo.ToString();
                    _ammoMag.EnableInClassList("ammo-mag--low", _shownAmmo * 4 <= stats.magazineSize);
                    _ammoReserve.text = inHand.InfiniteReserve ? "/ unlimited" : "/ " + weapon.AmmoReserve;
                }
                else
                {
                    _ammoMag.text = "-";
                    _ammoMag.EnableInClassList("ammo-mag--low", false);
                    _ammoReserve.text = string.Empty;
                }
            }

            bool reloading = weapon.Phase == WeaponPhase.Reloading;
            bool charging = weapon.ChargeAmount > 0f;
            string status = reloading ? "RELOADING"
                : weapon.Phase == WeaponPhase.Holstering || weapon.Phase == WeaponPhase.Equipping ? "SWAPPING"
                : charging ? "CHARGING"
                : string.Empty;
            if (status != _shownStatus)
            {
                _shownStatus = status;
                _weaponStatus.text = status;
            }

            if (reloading != _shownReloadBar)
            {
                _shownReloadBar = reloading;
                _reloadBar.style.display = reloading ? DisplayStyle.Flex : DisplayStyle.None;
            }
            if (reloading) _reloadFill.style.width = new Length(weapon.ReloadProgress * 100f, LengthUnit.Percent);

            if (charging != _shownChargeBar)
            {
                _shownChargeBar = charging;
                _chargeBar.style.display = charging ? DisplayStyle.Flex : DisplayStyle.None;
            }
            if (charging) _chargeFill.style.width = new Length(Mathf.Clamp01(weapon.ChargeAmount) * 100f, LengthUnit.Percent);
        }

        void UpdateMovementPanel(in MotorState motor)
        {
            string state;
            if (motor.Mantling) state = "MANTLE";
            else if (!motor.Grounded) state = "AIR";
            else if (motor.Stance == Stance.Sliding) state = "SLIDE";
            else if (motor.Stance == Stance.Crouching) state = "CROUCH";
            else if (motor.Sprinting) state = "SPRINT";
            else state = motor.HorizontalSpeed > 0.2f ? "RUN" : "IDLE";

            _moveState.text = state;
            _moveSpeed.text = motor.HorizontalSpeed.ToString("0.0") + " m/s";
        }

        void UpdateRangefinder()
        {
            Transform view = _camera.transform;
            bool hit = Physics.Raycast(view.position, view.forward, out RaycastHit info, 500f,
                GameLayers.ShotMask, QueryTriggerInteraction.Ignore);
            _rangeMetres = hit ? Mathf.RoundToInt(info.distance) : -1;
            _rangefinder.text = hit ? _rangeMetres + " m" : string.Empty;
        }

        void UpdateStatsPanel()
        {
            _shownStatsVersion = _stats.Version;
            _statAccuracy.text = "Accuracy  " + (_stats.Shots > 0 ? Mathf.RoundToInt(_stats.Accuracy * 100f) + "%" : "-");
            _statHeadshots.text = "Headshots  " + (_stats.Hits > 0 ? Mathf.RoundToInt(_stats.HeadshotRate * 100f) + "%" : "-");
            _statShots.text = "Shots  " + _stats.Shots + "   Landed  " + _stats.ShotsLanded;
            _statKills.text = "Kills  " + _stats.Kills + "   Damage  " + Mathf.RoundToInt(_stats.DamageDealt);
            _statTtk.text = "Last time to kill  " + (_stats.LastTimeToKill >= 0f ? _stats.LastTimeToKill.ToString("0.00") + " s" : "-");
        }

        // ------------------------------------------------------------------ hit feedback

        void OnHitConfirmed(HitReport hit)
        {
            if (!_ready) return;

            Color color = hit.Killed ? KillColor : hit.Zone == HitZone.Head ? HeadshotColor : hit.Zone == HitZone.Weapon ? WeaponHitColor : hit.Armored ? ArmorHitColor : HitColor;
            for (int i = 0; i < _hitTicks.Length; i++) _hitTicks[i].style.backgroundColor = color;

            _hitDuration = HitMarkerTime * (hit.Killed ? 1.8f : 1f);
            _hitTimer = _hitDuration;
            _hitScale = hit.Killed ? 1.45f : hit.Zone == HitZone.Head ? 1.2f : 1f;

            // A shot on a weapon does no damage: there is no number to show.
            if (GameSettings.ShowDamageNumbers && hit.Zone != HitZone.Weapon) SpawnDamageNumber(hit, color);
        }

        void UpdateHitMarker(float dt)
        {
            if (_hitTimer <= 0f) return;

            _hitTimer -= dt;
            float t = Mathf.Clamp01(_hitTimer / _hitDuration);
            float scale = _hitScale * (1f + 0.3f * t);
            _hitMarker.style.opacity = t;
            _hitMarker.style.scale = new Scale(new Vector3(scale, scale, 1f));
        }

        void SpawnDamageNumber(in HitReport hit, Color color)
        {
            bool head = hit.Zone == HitZone.Head;

            // Another pellet of the same blast on the same target: add it to that number.
            for (int i = 0; i < DamageNumberCount; i++)
            {
                ref DamageNumber recent = ref _numbers[i];
                if (!recent.Active || recent.Age > MergeWindow) continue;
                bool same = hit.Target != null ? recent.Target == hit.Target : (recent.World - hit.Point).sqrMagnitude < 1.5f;
                if (!same) continue;

                recent.Damage += hit.Damage;
                recent.Head |= head;
                recent.Armored |= hit.Armored;
                recent.Killed |= hit.Killed;
                StyleDamageNumber(ref recent);
                return;
            }

            ref DamageNumber number = ref _numbers[_nextNumber];
            _nextNumber = (_nextNumber + 1) % DamageNumberCount;

            number.World = hit.Point;
            number.Age = 0f;
            number.Drift = UnityEngine.Random.Range(-28f, 28f);
            number.Active = true;
            number.Target = hit.Target;
            number.Damage = hit.Damage;
            number.Head = head;
            number.Armored = hit.Armored;
            number.Killed = hit.Killed;
            StyleDamageNumber(ref number);
        }

        static void StyleDamageNumber(ref DamageNumber number)
        {
            number.Label.text = Mathf.Max(1, Mathf.RoundToInt(number.Damage)).ToString();
            number.Label.style.color = number.Killed ? KillColor : number.Head ? HeadshotColor : number.Armored ? ArmorHitColor : HitColor;
            number.Label.style.fontSize = number.Killed
                ? (number.Head ? HeadKillNumberSize : KillNumberSize)
                : (number.Head ? HeadNumberSize : BodyNumberSize);
            number.Pop = number.Head || number.Killed ? 1.7f : 1.2f;
        }

        void UpdateDamageNumbers(float dt)
        {
            IPanel panel = _damageLayer.panel;
            Transform view = _camera.transform;

            for (int i = 0; i < DamageNumberCount; i++)
            {
                ref DamageNumber number = ref _numbers[i];
                if (!number.Active) continue;

                number.Age += dt;
                bool expired = number.Age >= DamageNumberLife;
                bool inFront = Vector3.Dot(view.forward, number.World - view.position) > 0.1f;
                if (expired || !inFront || panel == null)
                {
                    number.Label.style.display = DisplayStyle.None;
                    if (expired) number.Active = false;
                    continue;
                }

                // Pinned to where the shot landed, rising and fading out.
                float t = number.Age / DamageNumberLife;
                Vector2 position = RuntimePanelUtils.CameraTransformWorldToPanel(panel, number.World, _camera);
                number.Label.style.left = position.x + number.Drift * t;
                number.Label.style.top = position.y - 28f - 70f * t;
                number.Label.style.opacity = t < 0.6f ? 1f : 1f - (t - 0.6f) / 0.4f;
                float pop = Mathf.Lerp(number.Pop, 1f, Mathf.Clamp01(number.Age / PopTime));
                number.Label.style.scale = new Scale(new Vector3(pop, pop, 1f));
                number.Label.style.display = DisplayStyle.Flex;
            }
        }
    }
}
