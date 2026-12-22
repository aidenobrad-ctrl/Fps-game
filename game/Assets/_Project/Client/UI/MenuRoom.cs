using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.UIElements;

namespace Recoil.Client.UI
{
    /// <summary>
    /// The room behind the main menu: the armoury the start-up film ends in, with three of the
    /// game's own soldiers in it. Its pictures were rendered once (art/menu/build_room.py), one
    /// for each group of lamps, and Resources/Shaders/MenuRoom.shader puts them together live:
    /// the lamps come on as the film lands and flicker a little ever after, the people stand
    /// free of the wall and breathe, dust drifts in the light, and it all shifts slightly with
    /// the mouse, as a real room does when you move your head.
    ///
    /// The word RECOIL is the menu's own title, on top; the room keeps its bare stretch of wall,
    /// and the word's shadow on it, behind wherever that is. The pictures are only in memory
    /// while the menu is up.
    /// </summary>
    [DisallowMultipleComponent]
    public sealed class MenuRoom : MonoBehaviour
    {
        public const string ShaderResource = "Shaders/MenuRoom";
        /// <summary>The pictures, and what the shader calls them.</summary>
        public static readonly string[] Pictures = { "UI/Room0", "UI/Room1", "UI/Room2", "UI/Room3", "UI/RoomPair", "UI/RoomLeader", "UI/RoomMask" };
        static readonly string[] Names = { "_Room0", "_Room1", "_Room2", "_Room3", "_Pair", "_Leader", "_Mask" };

        /// <summary>Drawn at most this often: a still room needs no more, and it leaves the graphics card cool.</summary>
        const float MostPerSecond = 75f;
        /// <summary>Where the camera goes on another page: to the right, up, closer, and how far the lights go down.</summary>
        static readonly Vector4 Aside = new Vector4(0.30f, -0.04f, 0.55f, 0.62f);

        static readonly int TimeId = Shader.PropertyToID("_T"), ClockId = Shader.PropertyToID("_Clock"), SizeId = Shader.PropertyToID("_Size");
        static readonly int MarkId = Shader.PropertyToID("_Mark"), DockId = Shader.PropertyToID("_Dock"), CameraId = Shader.PropertyToID("_Camera"), SwayId = Shader.PropertyToID("_Sway");

        Material _material;
        RenderTexture _picture;
        readonly Texture2D[] _textures = new Texture2D[7];
        VisualElement _screen, _home, _title;
        Vector4 _dock = new Vector4(0.5f, 0.5f, 0.5f, 0f);
        Vector2 _look;
        float _aside, _free, _lastDrawn = -1f;
        bool _shown;

        /// <summary>Null if this computer cannot draw it; the menu then shows a still picture of the room.</summary>
        /// <param name="screen">What to draw it on, as its background.</param>
        /// <param name="home">The menu's home page. While another is up, the camera steps aside and the lights go down.</param>
        /// <param name="title">The home page's picture of the word RECOIL, if there is one.</param>
        public static MenuRoom Create(GameObject owner, VisualElement screen, VisualElement home, VisualElement title)
        {
            var shader = Resources.Load<Shader>(ShaderResource);
            if (Application.isBatchMode || shader == null || !shader.isSupported || !SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.ARGBHalf)) return null;
            var room = owner.AddComponent<MenuRoom>();
            room._material = new Material(shader) { hideFlags = HideFlags.DontSave };
            room._screen = screen;
            room._home = home;
            room._title = title;
            var mark = Resources.Load<Texture2D>(StudioIntro.TitleResource);
            if (mark != null) room._material.SetTexture(MarkId, mark);
            return room;
        }

        /// <summary>Whether the menu is up. When it is not, the pictures are let go.</summary>
        public void Show(bool shown)
        {
            if (shown == _shown) return;
            _shown = shown;
            if (!shown)
            {
                LetGo();
                return;
            }
            for (int i = 0; i < _textures.Length; i++)
            {
                _textures[i] = Resources.Load<Texture2D>(Pictures[i]);
                if (_textures[i] != null) _material.SetTexture(Names[i], _textures[i]);
            }
            _lastDrawn = -1f;
        }

        void LateUpdate()
        {
            if (!_shown) return;
            float film = StudioIntro.Seconds;
            // Behind the film there is nothing to see until its camera pulls back.
            if (film < StudioIntro.MenuFrom - 0.1f) return;
            float now = Time.unscaledTime;
            // During the film every frame counts: the wall has to stay with the word in front of it.
            if (film >= StudioIntro.Over && _lastDrawn >= 0f && now - _lastDrawn < 1f / MostPerSecond) return;
            float step = _lastDrawn < 0f ? 0f : Mathf.Min(now - _lastDrawn, 0.1f);
            _lastDrawn = now;
            Draw(film, now, step);
        }

        void Draw(float film, float now, float step)
        {
            Rect screen = _screen.worldBound;
            if (!(screen.width > 1f && screen.height > 1f)) return;
            // As sharp as the screen, within reason: its pictures have 1440 lines.
            int high = Mathf.Clamp(Screen.height, 240, SystemInfo.graphicsMemorySize > 3000 ? 1440 : 1080);
            int wide = Mathf.Max(1, Mathf.RoundToInt(high * screen.width / screen.height));
            if (_picture == null || _picture.width != wide || _picture.height != high)
            {
                Release();
                _picture = new RenderTexture(wide, high, 0, RenderTextureFormat.ARGBHalf, RenderTextureReadWrite.Linear)
                {
                    name = "Menu room",
                    filterMode = FilterMode.Bilinear,
                    wrapMode = TextureWrapMode.Clamp,
                    hideFlags = HideFlags.DontSave,
                };
                _screen.style.backgroundImage = Background.FromRenderTexture(_picture);
            }

            // The title is only laid out while the home page is up: at other times, it is where it last was.
            bool home = _home.resolvedStyle.display != DisplayStyle.None;
            Vector4 dock = home ? StudioIntro.DockOf(_title, screen) : default;
            if (dock.w > 0f) _dock = dock;

            _aside = Mathf.MoveTowards(_aside, home ? 0f : 1f, step / 0.55f);
            float aside = Mathf.SmoothStep(0f, 1f, _aside);
            var mouse = Vector2.zero;
            if (Mouse.current != null && Application.isFocused)
            {
                Vector2 at = Mouse.current.position.ReadValue();
                mouse = new Vector2(Mathf.Clamp(at.x / Mathf.Max(1, Screen.width) * 2f - 1f, -1f, 1f), Mathf.Clamp(at.y / Mathf.Max(1, Screen.height) * 2f - 1f, -1f, 1f));
            }
            _look = Vector2.Lerp(_look, mouse, 1f - Mathf.Exp(-step * 3.5f));
            // Moving the head one way moves what is near the other way.
            float x = -0.030f * _look.x + 0.012f * Mathf.Sin(now * 0.21f), y = -0.010f * _look.y + 0.004f * Mathf.Sin(now * 0.29f + 1f);
            // Not while the film's camera is still moving, and gently from then on.
            _free = film < StudioIntro.Over ? 0f : Mathf.MoveTowards(_free, 1f, step / 1.5f);
            float free = Mathf.SmoothStep(0f, 1f, _free);

            _material.SetFloat(TimeId, film);
            _material.SetFloat(ClockId, now % 3600f);
            _material.SetVector(SizeId, new Vector4(wide, high, 0f, 0f));
            _material.SetVector(DockId, _dock);
            _material.SetVector(CameraId, Aside * aside);
            _material.SetVector(SwayId, new Vector4(x * free, y * free, home ? Mathf.Clamp01(1f - _aside * 6f) : 0f, 0f));
            RenderTexture before = RenderTexture.active;
            Graphics.Blit(null, _picture, _material, 0);
            RenderTexture.active = before;
        }

        void LetGo()
        {
            Release();
            for (int i = 0; i < _textures.Length; i++)
            {
                if (_textures[i] == null) continue;
                if (_material != null) _material.SetTexture(Names[i], null);
                Resources.UnloadAsset(_textures[i]);
                _textures[i] = null;
            }
        }

        void Release()
        {
            if (_picture == null) return;
            if (_screen != null) _screen.style.backgroundImage = StyleKeyword.None;
            _picture.Release();
            Destroy(_picture);
            _picture = null;
        }

        void OnDestroy()
        {
            LetGo();
            if (_material != null) Destroy(_material);
        }
    }
}
