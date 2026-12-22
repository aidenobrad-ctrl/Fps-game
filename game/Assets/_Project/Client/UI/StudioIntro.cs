using System;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.UIElements;
using Recoil.Client.Settings;
using Cursor = UnityEngine.Cursor;

namespace Recoil.Client.UI
{
    /// <summary>
    /// The film the game opens with: NXTBIT GAMES PRESENTS, flat on black; then the game's own guns,
    /// quickly: a magazine home, a bolt forward, and nine of them firing, each cut shorter than the
    /// last; a revolver that looks at you and fires; and RECOIL, slammed home by it on a wall hung
    /// with guns. The camera pulls back from that wall, which is one side of the armoury behind the
    /// menu (<see cref="MenuRoom"/>), its lamps come on, and the word is left hanging as the menu's
    /// title while the buttons slide in under it. Fourteen seconds, once each time the game is
    /// started; any key, click or gamepad button skips it.
    ///
    /// It is drawn live by a shader (Resources/Shaders/StudioIntro.shader) and kept in step with
    /// its sound (Resources/Audio/Intro). Both are made by art/intro/build_intro.py, which is
    /// where to change the names, the letters or the timing; it also makes the pictures of the
    /// guns and of the title. A computer that cannot draw it goes straight to the menu.
    /// </summary>
    [DisallowMultipleComponent]
    public sealed class StudioIntro : MonoBehaviour
    {
        /// <summary>How long the film is, and when the menu first shows through it (END and FLY in build_intro.py).</summary>
        public const float Length = 14.25f, MenuFrom = 12.75f;
        /// <summary>When the menu's buttons start to slide in, and what <see cref="Seconds"/> is when there is no film.</summary>
        public const float Arrives = Length - 0.55f, Over = 99f;
        public const string ShaderResource = "Shaders/StudioIntro", SoundResource = "Audio/Intro";
        /// <summary>The guns it shows, and the word RECOIL as the film leaves it, which is the menu's title.</summary>
        public const string GunsResource = "UI/IntroGuns", CloseGunsResource = "UI/IntroGuns2", TitleResource = "UI/RecoilWordmark";

        const float SkipSeconds = 0.3f;
        /// <summary>A key still held from starting the game should not skip it.</summary>
        const float NoSkipBefore = 0.35f;
        const int LettersWide = 2048, LettersHigh = 512;
        const int BakePass = 0, FilmPass = 1;

        static readonly int LettersId = Shader.PropertyToID("_Letters"), TimeId = Shader.PropertyToID("_T"), SizeId = Shader.PropertyToID("_Size");
        static readonly int GunsId = Shader.PropertyToID("_Guns"), CloseGunsId = Shader.PropertyToID("_Guns2"), MarkId = Shader.PropertyToID("_Mark"), DockId = Shader.PropertyToID("_Dock");
        static bool _played;

        Material _material;
        RenderTexture _letters, _film;
        Texture2D _guns, _closeGuns;
        VisualElement _picture, _title;
        AudioSource _sound;
        Action _menuShows, _menuArrives;
        float _time, _lastHeard, _began;
        int _settle = 3;
        float _skipping = -1f;

        /// <summary>Whether the film is on screen.</summary>
        public static bool Playing { get; private set; }

        /// <summary>How far into the film it is, for the room it ends in; <see cref="Over"/> when it is not playing, or is being skipped.</summary>
        public static float Seconds { get; private set; } = Over;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics()
        {
            _played = false;
            Playing = false;
            Seconds = Over;
        }

        /// <summary>
        /// Plays the film over whatever is on screen, the first time this is called.
        /// <paramref name="menuShows"/> is called once, when the menu starts to show, and
        /// <paramref name="menuArrives"/> once, when it is time for its buttons to come in: both
        /// straight away if there is no film to play. <paramref name="title"/> is the menu's picture of the
        /// word RECOIL: the film ends with the word landing exactly on it, and it is kept out of
        /// sight until then.
        /// </summary>
        public static void Play(Action menuShows, Action menuArrives = null, VisualElement title = null)
        {
            if (_played || Application.isBatchMode || !Begin(menuShows, menuArrives, title))
            {
                menuShows?.Invoke();
                menuArrives?.Invoke();
            }
            _played = true;
        }

        static bool Begin(Action menuShows, Action menuArrives, VisualElement title)
        {
            var shader = Resources.Load<Shader>(ShaderResource);
            if (shader == null || !shader.isSupported || !SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.ARGBHalf))
            {
                Debug.LogWarning("Recoil: the start-up film cannot be drawn on this computer, so the game opens on the menu.");
                return false;
            }

            var go = new GameObject("Studio Intro");
            var document = go.AddComponent<UIDocument>();
            document.panelSettings = HudController.LoadPanel();
            document.sortingOrder = 1000f;
            VisualElement root = document.rootVisualElement;
            if (root == null)
            {
                Destroy(go);
                return false;
            }

            var intro = go.AddComponent<StudioIntro>();
            intro._menuShows = menuShows;
            intro._menuArrives = menuArrives;
            intro._material = new Material(shader) { hideFlags = HideFlags.DontSave };
            intro._guns = Resources.Load<Texture2D>(GunsResource);
            if (intro._guns != null) intro._material.SetTexture(GunsId, intro._guns);
            intro._closeGuns = Resources.Load<Texture2D>(CloseGunsResource);
            if (intro._closeGuns != null) intro._material.SetTexture(CloseGunsId, intro._closeGuns);
            var mark = Resources.Load<Texture2D>(TitleResource);
            if (mark != null && title != null)
            {
                intro._material.SetTexture(MarkId, mark);
                intro._title = title;
                title.style.visibility = Visibility.Hidden;
            }
            intro.BakeLetters();
            intro.Show(root);
            intro.Draw(0f);
            Playing = true;
            Seconds = 0f;
            return true;
        }

        void BakeLetters()
        {
            _letters = new RenderTexture(LettersWide, LettersHigh, 0, RenderTextureFormat.ARGBHalf, RenderTextureReadWrite.Linear)
            {
                name = "Intro letters",
                filterMode = FilterMode.Bilinear,
                wrapMode = TextureWrapMode.Clamp,
                hideFlags = HideFlags.DontSave,
            };
            RenderTexture before = RenderTexture.active;
            Graphics.Blit(null, _letters, _material, BakePass);
            RenderTexture.active = before;
            _material.SetTexture(LettersId, _letters);
        }

        void Show(VisualElement root)
        {
            Fill(root);
            // Over everything, and taking every click, so nothing behind it can be pressed by accident.
            _picture = new VisualElement { pickingMode = PickingMode.Position };
            Fill(_picture);
            root.Add(_picture);

            var clip = Resources.Load<AudioClip>(SoundResource);
            if (clip == null) return;
            // On an object of its own: it rings on for a moment after the picture has gone.
            var go = new GameObject("Studio Intro sound");
            DontDestroyOnLoad(go);
            _sound = go.AddComponent<AudioSource>();
            _sound.clip = clip;
            _sound.playOnAwake = false;
            _sound.spatialBlend = 0f;
            _sound.priority = 0;
            _sound.ignoreListenerPause = true;
            _sound.volume = Mathf.Clamp01(GameSettings.EffectsVolume);
        }

        static void Fill(VisualElement element)
        {
            element.style.position = Position.Absolute;
            element.style.left = 0;
            element.style.top = 0;
            element.style.right = 0;
            element.style.bottom = 0;
        }

        void Update()
        {
            Cursor.visible = false;
            if (_settle > 0)
            {
                // The frames after loading are uneven: the film starts once they are over.
                if (--_settle > 0) return;
                _began = Time.realtimeSinceStartup;
                if (_sound != null) _sound.Play();
                return;
            }

            float step = Mathf.Min(Time.unscaledDeltaTime, 0.05f);
            _time += step;
            FollowSound();

            if (_skipping < 0f && _time > NoSkipBefore && _time < MenuFrom && AnythingPressed())
            {
                _skipping = SkipSeconds;
                _picture.pickingMode = PickingMode.Ignore;
                Seconds = Over;
                ShowMenu();
                BringMenu();
                ShowTitle();
            }
            if (_time >= MenuFrom) ShowMenu();
            if (_time >= Arrives) BringMenu();
            if (_skipping < 0f) Seconds = _time;

            if (_skipping >= 0f)
            {
                _skipping -= step;
                float left = Mathf.Clamp01(_skipping / SkipSeconds);
                _picture.style.opacity = left;
                if (_sound != null) _sound.volume = Mathf.Clamp01(GameSettings.EffectsVolume) * left;
                if (_skipping <= 0f)
                {
                    if (_sound != null) _sound.Stop();
                    End();
                    return;
                }
            }

            // Never longer than it should be, whatever the sound does.
            if (_time >= Length || Time.realtimeSinceStartup - _began > Length + 3f)
            {
                End();
                return;
            }
            Draw(_time);
        }

        /// <summary>Keeps the picture with the sound: the shot has to land on its bang.</summary>
        void FollowSound()
        {
            if (_sound == null || !_sound.isPlaying) return;
            float heard = _sound.time;
            // Only while it is really moving: a computer with nothing to play it on may never get going.
            if (heard > _lastHeard && Mathf.Abs(heard - _time) > 0.05f) _time = heard;
            _lastHeard = heard;
        }

        static bool AnythingPressed()
        {
            Keyboard keyboard = Keyboard.current;
            if (keyboard != null && keyboard.anyKey.wasPressedThisFrame) return true;
            Mouse mouse = Mouse.current;
            if (mouse != null && (mouse.leftButton.wasPressedThisFrame || mouse.rightButton.wasPressedThisFrame)) return true;
            Gamepad pad = Gamepad.current;
            return pad != null && (pad.buttonSouth.wasPressedThisFrame || pad.buttonEast.wasPressedThisFrame || pad.startButton.wasPressedThisFrame);
        }

        void ShowMenu()
        {
            Action menuShows = _menuShows;
            _menuShows = null;
            menuShows?.Invoke();
        }

        void BringMenu()
        {
            Action menuArrives = _menuArrives;
            _menuArrives = null;
            menuArrives?.Invoke();
        }

        void ShowTitle()
        {
            if (_title != null) _title.style.visibility = Visibility.Visible;
            _title = null;
        }

        /// <summary>
        /// Where on the screen the menu has its title: the middle and the width, 0 to 1 from the
        /// bottom left, and 1 when that is known. Until the menu has been laid out, or when it is
        /// showing another page, it is not, and the word fades away where it is.
        /// </summary>
        Vector4 Dock() => DockOf(_title, _title?.panel?.visualTree?.worldBound ?? default);

        /// <summary>The same for any title, on a screen that covers <paramref name="whole"/>.</summary>
        internal static Vector4 DockOf(VisualElement title, Rect whole)
        {
            var nowhere = new Vector4(0.5f, 0.5f, 0.5f, 0f);
            if (title?.panel == null) return nowhere;
            Rect place = title.worldBound;
            if (!(whole.width > 1f && whole.height > 1f && place.width > 1f)) return nowhere;
            return new Vector4((place.center.x - whole.xMin) / whole.width, 1f - (place.center.y - whole.yMin) / whole.height, place.width / whole.width, 1f);
        }

        void Draw(float time)
        {
            // As sharp as the screen, within reason: a 4K screen shows it scaled up from 1440 lines.
            int high = Mathf.Clamp(Screen.height, 240, SystemInfo.graphicsMemorySize > 3000 ? 1440 : 1080);
            int wide = Mathf.Max(1, Mathf.RoundToInt(high * (float)Screen.width / Mathf.Max(1, Screen.height)));
            if (_film == null || _film.width != wide || _film.height != high)
            {
                Release(ref _film);
                _film = new RenderTexture(wide, high, 0, RenderTextureFormat.ARGBHalf, RenderTextureReadWrite.Linear)
                {
                    name = "Intro film",
                    filterMode = FilterMode.Bilinear,
                    wrapMode = TextureWrapMode.Clamp,
                    hideFlags = HideFlags.DontSave,
                };
                _picture.style.backgroundImage = Background.FromRenderTexture(_film);
            }
            _material.SetFloat(TimeId, time);
            _material.SetVector(SizeId, new Vector4(wide, high, 0f, 0f));
            _material.SetVector(DockId, Dock());
            RenderTexture before = RenderTexture.active;
            Graphics.Blit(null, _film, _material, FilmPass);
            RenderTexture.active = before;
        }

        void End()
        {
            Seconds = Over;
            ShowMenu();
            BringMenu();
            ShowTitle();
            Destroy(gameObject);
        }

        void OnDestroy()
        {
            Playing = false;
            Seconds = Over;
            ShowTitle();
            Cursor.visible = Cursor.lockState != CursorLockMode.Locked;
            if (_sound != null) Destroy(_sound.gameObject, _sound.isPlaying ? Mathf.Max(0f, _sound.clip.length - _sound.time) + 0.1f : 0f);
            Release(ref _film);
            Release(ref _letters);
            if (_material != null) Destroy(_material);
            // Nothing else shows these pictures, and they are large.
            if (_guns != null) Resources.UnloadAsset(_guns);
            if (_closeGuns != null) Resources.UnloadAsset(_closeGuns);
        }

        static void Release(ref RenderTexture texture)
        {
            if (texture == null) return;
            texture.Release();
            Destroy(texture);
            texture = null;
        }
    }
}
