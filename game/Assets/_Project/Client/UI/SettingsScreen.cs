using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.UIElements;
using Recoil.Client.Audio;
using Recoil.Client.Settings;
using Recoil.Client.Visuals;

namespace Recoil.Client.UI
{
    /// <summary>
    /// Every setting in one place, in four tabs: gameplay (aim and feel), video (quality,
    /// window, frame rate), audio (a slider for each kind of sound) and sights (the scope's
    /// reticle and colours, the glow of red dots and holo sights, the dots on pistol sights,
    /// and how far scopes zoom, with a preview). Changes take effect as they are made; closing
    /// the screen saves them, and the gameplay and audio ones follow a signed-in account to
    /// other computers. Opened from the main menu and the pause menu.
    /// </summary>
    [DisallowMultipleComponent]
    public sealed class SettingsScreen : MonoBehaviour
    {
        static readonly string[] TabNames = { "GAMEPLAY", "VIDEO", "AUDIO", "SIGHTS" };
        const int PreviewSize = 236;
        static readonly List<string> QualityNames = new List<string> { "Auto", "Low", "Medium", "High", "Ultra" };
        static readonly List<string> WindowNames = new List<string> { "Fullscreen", "Borderless window", "Windowed" };

        static SettingsScreen _open;

        readonly List<Button> _tabs = new List<Button>();
        VisualElement _body;
        Label _hint;
        int _tab;
        // The Sights tab's preview: a scope's view, and swatches of the glow and the pistol dots.
        VisualElement _previewReticle, _previewGlow, _previewRearL, _previewRearR, _previewFront;
        readonly List<Texture2D> _previewTextures = new List<Texture2D>();
        Texture2D _previewReticleTexture;

        /// <summary>The screen is showing. Other screens leave Esc to it meanwhile.</summary>
        public static bool IsOpen => _open != null;

        public event Action Closed;

        public static SettingsScreen Open()
        {
            if (_open != null) return _open;
            var go = new GameObject("Settings Screen");
            var document = go.AddComponent<UIDocument>();
            document.panelSettings = HudController.LoadPanel();
            document.sortingOrder = 45f;
            var screen = go.AddComponent<SettingsScreen>();
            screen.Build(document.rootVisualElement);
            _open = screen;
            return screen;
        }

        public void Close()
        {
            if (this == null) return;
            Destroy(gameObject);
        }

        void OnDestroy()
        {
            foreach (Texture2D texture in _previewTextures) if (texture != null) Destroy(texture);
            if (_previewReticleTexture != null) Destroy(_previewReticleTexture);
            GameSettings.Save();
            if (_open == this) _open = null;
            Closed?.Invoke();
        }

        void Update()
        {
            Keyboard keyboard = Keyboard.current;
            if (keyboard != null && keyboard.escapeKey.wasPressedThisFrame)
            {
                UiSounds.Play(Sfx.UiBack);
                Close();
            }
        }

        void Build(VisualElement root)
        {
            var styles = Resources.Load<StyleSheet>("UI/HudStyles");
            if (styles != null) root.styleSheets.Add(styles);
            root.AddToClassList("hud");
            root.style.position = Position.Absolute;
            root.style.left = root.style.top = root.style.right = root.style.bottom = 0;
            root.style.backgroundColor = new Color(0.02f, 0.021f, 0.024f, 0.86f);
            root.style.alignItems = Align.Center;
            root.style.justifyContent = Justify.Center;
            UnityEngine.Cursor.lockState = CursorLockMode.None;
            UnityEngine.Cursor.visible = true;
            UiSounds.Attach(root);

            var card = new VisualElement();
            card.AddToClassList("pause-card");
            UiMotion.Enter(card);
            card.style.width = 720;
            card.style.minHeight = 560;
            root.Add(card);

            var title = new Label("SETTINGS");
            title.AddToClassList("pause-title");
            card.Add(title);

            var tabs = new VisualElement();
            tabs.AddToClassList("armory-tabs");
            card.Add(tabs);
            for (int i = 0; i < TabNames.Length; i++)
            {
                int index = i;
                var tab = new Button(() => SelectTab(index)) { text = TabNames[i] };
                tab.AddToClassList("armory-tab");
                tabs.Add(tab);
                _tabs.Add(tab);
            }

            _body = new VisualElement();
            _body.style.flexGrow = 1;
            card.Add(_body);

            _hint = new Label();
            _hint.AddToClassList("loadout-note");
            _hint.style.whiteSpace = WhiteSpace.Normal;
            _hint.style.marginTop = 10;
            card.Add(_hint);

            var buttons = new VisualElement();
            buttons.AddToClassList("pause-buttons");
            card.Add(buttons);
            var done = new Button(Close) { text = "Done" };
            done.AddToClassList("pause-button");
            done.AddToClassList("primary");
            buttons.Add(done);

            SelectTab(0);
        }

        void SelectTab(int tab)
        {
            _tab = tab;
            for (int i = 0; i < _tabs.Count; i++) _tabs[i].EnableInClassList("armory-tab--active", i == _tab);
            _body.Clear();
            switch (_tab)
            {
                case 0: BuildGameplay(); break;
                case 1: BuildVideo(); break;
                case 2: BuildAudio(); break;
                default: BuildSights(); break;
            }
        }

        // ------------------------------------------------------------------ tabs

        void BuildGameplay()
        {
            AddSlider("Sensitivity", GameSettings.MinSensitivity, GameSettings.MaxSensitivity, GameSettings.Sensitivity, v => GameSettings.Sensitivity = v);
            AddSlider("Aim sensitivity", GameSettings.MinAdsMultiplier, GameSettings.MaxAdsMultiplier, GameSettings.AdsSensitivityMultiplier, v => GameSettings.AdsSensitivityMultiplier = v);
            var fov = new SliderInt("Field of view", Mathf.RoundToInt(GameSettings.MinFieldOfView), Mathf.RoundToInt(GameSettings.MaxFieldOfView)) { showInputField = true };
            fov.SetValueWithoutNotify(Mathf.RoundToInt(GameSettings.FieldOfView));
            fov.RegisterValueChangedCallback(e => Change(() => GameSettings.FieldOfView = e.newValue));
            _body.Add(fov);
            AddToggle("Damage numbers", GameSettings.ShowDamageNumbers, v => GameSettings.ShowDamageNumbers = v);
            AddToggle("Toggle sprint", GameSettings.ToggleSprint, v => GameSettings.ToggleSprint = v);
            AddToggle("Camera shake", GameSettings.CameraShake, v => GameSettings.CameraShake = v);
            AddToggle("Show chat", GameSettings.ShowChat, v => GameSettings.ShowChat = v);
            AddToggle("Filter strong language", GameSettings.FilterChat, v => GameSettings.FilterChat = v);
            _hint.text = "Sensitivity, field of view, damage numbers and toggle sprint follow your account to other computers. " +
                         "In a match, Enter or T chats to everyone and Y to your team.";
        }

        void BuildVideo()
        {
            // Choosing a quality by hand starts from whatever Auto had.
            var quality = new DropdownField("Quality", QualityNames, GameSettings.AutoGraphics ? 0 : (int)GameSettings.Quality + 1);
            quality.RegisterValueChangedCallback(_ =>
            {
                Change(() =>
                {
                    GameSettings.AutoGraphics = quality.index <= 0;
                    if (quality.index > 0) GameSettings.Quality = (GraphicsQuality)(quality.index - 1);
                });
                SelectTab(_tab);
            });
            _body.Add(quality);

            var window = new DropdownField("Display", WindowNames, (int)GameSettings.Window);
            window.RegisterValueChangedCallback(_ => Change(() => GameSettings.Window = (WindowMode)window.index));
            _body.Add(window);

            var caps = new List<string>();
            foreach (int cap in GameSettings.FrameCaps) caps.Add(cap == 0 ? "No limit" : cap + " fps");
            var frameCap = new DropdownField("Frame rate limit", caps, Mathf.Max(0, Array.IndexOf(GameSettings.FrameCaps, GameSettings.FrameCap)));
            frameCap.RegisterValueChangedCallback(_ => Change(() => GameSettings.FrameCap = GameSettings.FrameCaps[Mathf.Max(0, frameCap.index)]));
            _body.Add(frameCap);

            if (Visuals.RayTracing.Available && !GameSettings.AutoGraphics)
                AddToggle("Ray tracing", GameSettings.RayTracing, v => GameSettings.RayTracing = v);
            AddToggle("VSync", GameSettings.VSync, v => GameSettings.VSync = v);
            if (!GameSettings.AutoGraphics)
                AddSlider("Render scale", GameSettings.MinRenderScale, GameSettings.MaxRenderScale, GameSettings.RenderScale, v => GameSettings.RenderScale = v);
            AddToggle("Show frame rate", GameSettings.ShowFps, v => GameSettings.ShowFps = v);
            if (GameSettings.AutoGraphics)
            {
                _hint.text = "Auto picks what this computer runs smoothly, and corrects itself from how your matches run. Right now: " +
                             QualityNames[(int)GameSettings.Quality + 1] +
                             (GameSettings.RenderScale < 0.995f ? " at " + Mathf.RoundToInt(GameSettings.RenderScale * 100f) + "% resolution" : "") +
                             (Visuals.RayTracing.Active ? " with ray tracing" : "") + ". Pick another quality to set everything yourself. " +
                             "Video settings stay on this computer.";
                return;
            }
            _hint.text = (Visuals.RayTracing.Available
                             ? "Ray tracing follows the sun's and the sky's light through the level for true shadows; higher quality uses more rays. "
                             : "") +
                         "Low turns off bloom and soft shadows for the most frames. Render scale below 1 draws the world at a lower " +
                         "resolution, which is faster; the interface stays sharp. VSync ignores the frame rate limit. " +
                         "Video settings stay on this computer.";
        }

        void BuildAudio()
        {
            AddSlider("Master", 0f, 1f, GameSettings.MasterVolume, v => GameSettings.MasterVolume = v);
            AddSlider("Effects", 0f, 1f, GameSettings.EffectsVolume, v => GameSettings.EffectsVolume = v, Sfx.Hit);
            AddSlider("Music", 0f, 1f, GameSettings.MusicVolume, v => GameSettings.MusicVolume = v);
            AddSlider("Interface", 0f, 1f, GameSettings.InterfaceVolume, v => GameSettings.InterfaceVolume = v, Sfx.UiClick);
            _hint.text = "Effects are weapons, footsteps and explosions. Music plays in the menus and at the big moments of a match. " +
                         "Interface is clicks, countdowns and objective calls.";
        }

        void BuildSights()
        {
            var row = new VisualElement();
            row.style.flexDirection = FlexDirection.Row;
            _body.Add(row);
            var choices = new VisualElement();
            choices.style.flexGrow = 1;
            choices.style.flexShrink = 1;
            choices.style.marginRight = 18;
            row.Add(choices);
            row.Add(BuildSightPreview());

            AddChoice(choices, "Scope reticle", SightLook.ReticleNames, (int)GameSettings.Reticle, i => GameSettings.Reticle = (ScopeReticle)i);
            AddChoice(choices, "Scope lines", SightLook.InkNames, (int)GameSettings.ScopeLines, i => GameSettings.ScopeLines = (ReticleInk)i);
            AddChoice(choices, "Glow colour", SightLook.GlowNames, (int)GameSettings.Glow, i => GameSettings.Glow = (GlowColour)i);
            AddChoice(choices, "Pistol sight dots", SightLook.DotNames, (int)GameSettings.PistolDots, i => GameSettings.PistolDots = (SightDots)i);
            AddChoice(choices, "Scope zoom", SightLook.ZoomNames, (int)GameSettings.ScopeZoom, i => GameSettings.ScopeZoom = (ScopeZoom)i);
            var sway = new Toggle("Scope sways as you move");
            sway.SetValueWithoutNotify(GameSettings.ScopeSway);
            sway.RegisterValueChangedCallback(e => Change(() => GameSettings.ScopeSway = e.newValue));
            choices.Add(sway);
            RefreshSightPreview();
            _hint.text = "The reticle is what you see through a sniper's scope; the glow colour lights its centre and your red dots " +
                         "and holo sights. Pistol sights have three dots: put the front one between the rear two, level with them, " +
                         "on what you want to hit. The scope's crosshair always stays where your shots go, even as its edge sways. " +
                         "Sights settings stay on this computer.";
        }

        /// <summary>The preview: a little range through the scope, and under it the glow and the pistol dots.</summary>
        VisualElement BuildSightPreview()
        {
            var column = new VisualElement();
            column.style.width = PreviewSize;
            column.style.flexShrink = 0;
            column.style.alignItems = Align.Center;

            var scope = new VisualElement();
            scope.style.width = scope.style.height = PreviewSize;
            scope.style.overflow = Overflow.Hidden;
            scope.style.borderTopLeftRadius = scope.style.borderTopRightRadius = scope.style.borderBottomLeftRadius = scope.style.borderBottomRightRadius = 6;
            scope.style.backgroundImage = new StyleBackground(Keep(ToTexture("Preview Range", ScopePainter.PaintPreviewScene(128), 128)));
            column.Add(scope);
            var lens = Layer(scope);
            lens.style.backgroundImage = new StyleBackground(Keep(ToTexture("Preview Lens", ScopePainter.PaintLens(256), 256)));
            _previewReticle = Layer(scope);

            // Under it: a red dot's glow, then a pistol's sights from behind, dot, dot, dot.
            var swatches = new VisualElement();
            swatches.style.flexDirection = FlexDirection.Row;
            swatches.style.alignItems = Align.Center;
            swatches.style.marginTop = 10;
            column.Add(swatches);
            _previewGlow = Swatch(swatches, 10, 5);
            _previewGlow.style.marginRight = 26;
            var sights = new VisualElement();
            sights.style.flexDirection = FlexDirection.Row;
            sights.style.alignItems = Align.FlexEnd;
            sights.style.backgroundColor = new Color(0.06f, 0.065f, 0.07f);
            sights.style.paddingLeft = sights.style.paddingRight = 6;
            sights.style.paddingTop = sights.style.paddingBottom = 5;
            swatches.Add(sights);
            _previewRearL = Swatch(sights, 10, 2);
            _previewRearL.style.marginRight = 8;
            _previewFront = Swatch(sights, 7, 2);
            _previewFront.style.marginRight = 8;
            _previewRearR = Swatch(sights, 10, 2);
            return column;
        }

        static VisualElement Layer(VisualElement parent)
        {
            var layer = new VisualElement();
            layer.style.position = Position.Absolute;
            layer.style.left = layer.style.top = layer.style.right = layer.style.bottom = 0;
            parent.Add(layer);
            return layer;
        }

        static VisualElement Swatch(VisualElement parent, float size, float radius)
        {
            var swatch = new VisualElement();
            swatch.style.width = swatch.style.height = size;
            swatch.style.borderTopLeftRadius = swatch.style.borderTopRightRadius = swatch.style.borderBottomLeftRadius = swatch.style.borderBottomRightRadius = radius;
            parent.Add(swatch);
            return swatch;
        }

        void RefreshSightPreview()
        {
            if (_previewReticle == null) return;
            Color glow = SightLook.Glow(GameSettings.Glow);
            if (_previewReticleTexture != null) Destroy(_previewReticleTexture);
            _previewReticleTexture = ToTexture("Preview Reticle",
                ScopePainter.PaintReticle(512, GameSettings.Reticle, SightLook.Ink(GameSettings.ScopeLines), glow), 512);
            _previewReticle.style.backgroundImage = new StyleBackground(_previewReticleTexture);
            _previewGlow.style.backgroundColor = glow;
            Color? front = SightLook.FrontDot(GameSettings.PistolDots), rear = SightLook.RearDot(GameSettings.PistolDots);
            Color plain = new Color(0.02f, 0.02f, 0.025f);
            _previewRearL.style.backgroundColor = _previewRearR.style.backgroundColor = rear ?? plain;
            _previewFront.style.backgroundColor = front ?? plain;
        }

        Texture2D Keep(Texture2D texture)
        {
            _previewTextures.Add(texture);
            return texture;
        }

        static Texture2D ToTexture(string name, Color32[] pixels, int size)
        {
            var texture = new Texture2D(size, size, TextureFormat.RGBA32, true) { name = name, wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Trilinear };
            texture.SetPixels32(pixels);
            texture.Apply(true, true);
            return texture;
        }

        void AddChoice(VisualElement parent, string label, string[] names, int value, Action<int> set)
        {
            var dropdown = new DropdownField(label, new List<string>(names), Mathf.Clamp(value, 0, names.Length - 1));
            dropdown.RegisterValueChangedCallback(_ =>
            {
                Change(() => set(Mathf.Max(0, dropdown.index)));
                RefreshSightPreview();
            });
            parent.Add(dropdown);
        }

        // ------------------------------------------------------------------ helpers

        /// <param name="preview">A sound to play when the slider is let go, to hear the new level.</param>
        void AddSlider(string label, float low, float high, float value, Action<float> set, Sfx? preview = null)
        {
            var slider = new Slider(label, low, high) { showInputField = true };
            slider.SetValueWithoutNotify(value);
            slider.RegisterValueChangedCallback(e => Change(() => set(e.newValue)));
            if (preview.HasValue)
            {
                Sfx sound = preview.Value;
                slider.RegisterCallback<PointerCaptureOutEvent>(_ =>
                {
                    if (sound == Sfx.UiClick) UiSounds.Play(sound);
                    else if (SfxPlayer.Current != null) SfxPlayer.Current.Play(sound);
                    else UiSounds.Play(Sfx.UiClick);
                });
            }
            _body.Add(slider);
        }

        void AddToggle(string label, bool value, Action<bool> set)
        {
            var toggle = new Toggle(label);
            toggle.SetValueWithoutNotify(value);
            toggle.RegisterValueChangedCallback(e => Change(() => set(e.newValue)));
            _body.Add(toggle);
        }

        static void Change(Action change)
        {
            change();
            GameSettings.Apply();
        }
    }
}
