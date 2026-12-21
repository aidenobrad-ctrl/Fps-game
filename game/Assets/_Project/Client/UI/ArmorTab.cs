using System;
using UnityEngine;
using UnityEngine.UIElements;
using Recoil.Client.Cosmetics;
using Recoil.Client.Loadouts;
using Recoil.Client.Online;
using Recoil.Shared.Combat;
using Recoil.Shared.Cosmetics;
using Recoil.Shared.Loadouts;
using Recoil.Shared.Progression;

namespace Recoil.Client.UI
{
    /// <summary>
    /// The ARMOR tab of the loadout screen. For each part of the body, the layers go on in
    /// order, one over another: picking a layer puts on every one under it too. Beside them
    /// the player's own soldier turns, wearing what is picked, with what it all stops, how much
    /// it slows them, and the level that opens the next piece.
    ///
    /// Unlike weapons, a locked layer cannot be worn anywhere, so picking one only tells what
    /// it does and when it opens.
    /// </summary>
    sealed class ArmorTab
    {
        const int PictureWidth = 250, PictureHeight = 380;
        /// <summary>Clear of the Customize screen's stage, in case both are ever up at once.</summary>
        const float StageAside = 60f;

        static readonly (string Title, HitZone Zone)[] Protected =
        {
            ("Head", HitZone.Head), ("Body", HitZone.Body), ("Arms and legs", HitZone.Limb),
        };

        readonly LoadoutLibrary _library;
        readonly Action<Action<LoadoutData>> _edit;
        readonly Action _redraw;

        readonly VisualElement _picture;
        readonly VisualElement[] _bars = new VisualElement[Protected.Length];
        readonly Label[] _values = new Label[Protected.Length];
        readonly VisualElement _speedBar, _xpBar;
        readonly Label _speed, _level, _xp, _next;

        CharacterPreview _preview;
        string _held;
        CharacterLook _plainLook;
        bool _dragging;
        float _dragX;

        // The layer being described: the last one clicked. 0 is "No armor".
        ArmorArea _area = ArmorArea.Chest;
        int _layer = 1;

        /// <summary>The picture and the totals, for the pane beside the list.</summary>
        public VisualElement View { get; }

        /// <param name="edit">Changes the equipped loadout and saves it.</param>
        /// <param name="redraw">Draws the screen again, when only what is described has changed.</param>
        public ArmorTab(LoadoutLibrary library, Action<Action<LoadoutData>> edit, Action redraw)
        {
            _library = library;
            _edit = edit;
            _redraw = redraw;

            View = new VisualElement();
            View.AddToClassList("armor-view");
            _picture = new VisualElement();
            _picture.AddToClassList("armor-picture");
            _picture.style.width = PictureWidth;
            _picture.style.height = PictureHeight;
            _picture.RegisterCallback<PointerDownEvent>(e =>
            {
                _dragging = true;
                _dragX = e.position.x;
                _picture.CapturePointer(e.pointerId);
            });
            _picture.RegisterCallback<PointerMoveEvent>(e =>
            {
                if (!_dragging) return;
                if (_preview != null) _preview.Turn(-(e.position.x - _dragX) * 0.6f);
                _dragX = e.position.x;
            });
            _picture.RegisterCallback<PointerUpEvent>(e =>
            {
                _dragging = false;
                _picture.ReleasePointer(e.pointerId);
            });
            View.Add(_picture);

            var totals = new VisualElement();
            totals.AddToClassList("armor-totals");
            View.Add(totals);

            Heading(totals, "DAMAGE STOPPED");
            for (int i = 0; i < Protected.Length; i++) _bars[i] = Row(totals, Protected[i].Title, out _values[i]);
            Heading(totals, "MOVEMENT");
            _speedBar = Row(totals, "Speed", out _speed);

            _level = Heading(totals, "LEVEL");
            var track = new VisualElement();
            track.AddToClassList("bar-track");
            track.style.flexGrow = 0;
            _xpBar = new VisualElement();
            _xpBar.AddToClassList("bar-base");
            _xpBar.AddToClassList("armor-xp");
            track.Add(_xpBar);
            totals.Add(track);
            _xp = Note(totals);
            _next = Note(totals);
        }

        public void Dispose()
        {
            if (_preview != null) UnityEngine.Object.Destroy(_preview.gameObject);
            _preview = null;
        }

        /// <summary>Whether the tab is on the screen. The soldier is only drawn while it is.</summary>
        public void SetShown(bool shown)
        {
            if (_preview != null && _preview.gameObject.activeSelf != shown) _preview.gameObject.SetActive(shown);
        }

        // ------------------------------------------------------------------ the list

        /// <summary>Every part of the body, each with "No armor" and its layers.</summary>
        /// <param name="header">Adds a heading to the list.</param>
        /// <param name="item">Adds a button: its text, whether it is on, what it does, and the level that opens it (0 if open).</param>
        public void Fill(LoadoutData equipped, Action<string> header, Action<string, bool, Action, int> item)
        {
            ArmorData worn = ArmorRules.Limit(equipped.armor, _library.ArmorLevel());
            for (int a = 0; a < ArmorData.Areas; a++)
            {
                var area = (ArmorArea)a;
                int on = worn.Get(area), open = ArmorRules.OpenLayers(area, _library.ArmorLevel());
                header(ArmorRules.Title(area).ToUpperInvariant());
                item("No armor", on == 0, () => Choose(area, 0), 0);
                for (int n = 1; n <= ArmorData.MaxLayers; n++)
                {
                    int number = n;
                    ArmorLayer layer = ArmorRules.Layer(area, n);
                    item(layer.Name, n <= on, () => Choose(area, number), n <= open ? 0 : layer.UnlockLevel);
                }
            }
        }

        void Choose(ArmorArea area, int layer)
        {
            _area = area;
            _layer = layer;
            bool open = layer <= ArmorRules.OpenLayers(area, _library.ArmorLevel());
            if (open && ArmorData.Clean(_library.Equipped.armor).Get(area) != layer)
            {
                _edit(data =>
                {
                    data.armor = ArmorData.Clean(data.armor);
                    data.armor.Set(area, layer);
                });
            }
            else
            {
                _redraw();
            }
        }

        // ------------------------------------------------------------------ the pane

        /// <summary>The name, kind, description and numbers of the layer last clicked.</summary>
        public (string Name, string Kind, string Description, string Numbers) Describe()
        {
            string title = ArmorRules.Title(_area);
            ArmorLayer layer = ArmorRules.Layer(_area, _layer);
            if (layer == null)
                return ("No armor", title.ToUpperInvariant(), "Nothing over the uniform here. You move at full speed, and every hit does its full damage.", "");

            string where = _area == ArmorArea.Head ? "head" : _area == ArmorArea.Chest ? "body" : "arms and legs";
            string numbers = "Stops " + layer.Protection + "% of the damage to your " + where + (_layer > 1 ? ", on top of the layers under it" : "") +
                             ".   Slows you by " + layer.Weight.ToString("0.#") + "%.";
            if (layer.UnlockLevel > _library.ArmorLevel())
                numbers = (layer.Plural ? "Unlock at level " : "Unlocks at level ") + layer.UnlockLevel + ".   " + numbers;
            return (layer.Name, title.ToUpperInvariant() + "  ·  LAYER " + _layer + " OF " + ArmorData.MaxLayers, layer.Description, numbers);
        }

        /// <summary>Dresses the soldier in the picture, and redraws the totals.</summary>
        public void Refresh(Loadout loadout)
        {
            int level = _library.ArmorLevel();
            ArmorData worn = ArmorRules.Limit(loadout.Armor, level);
            var everything = new ArmorData { head = ArmorData.MaxLayers, chest = ArmorData.MaxLayers, arms = ArmorData.MaxLayers, legs = ArmorData.MaxLayers };
            for (int i = 0; i < Protected.Length; i++)
            {
                int stopped = ArmorRules.Protection(worn, Protected[i].Zone);
                // A full bar is every layer there is.
                _bars[i].style.width = Length.Percent(100f * stopped / Mathf.Max(1, ArmorRules.Protection(everything, Protected[i].Zone)));
                _values[i].text = stopped + "%";
            }
            float speed = 100f * ArmorRules.SpeedMultiplier(worn);
            _speedBar.style.width = Length.Percent(speed);
            _speed.text = speed.ToString("0.#") + "%";

            RefreshLevel(level);
            ShowSoldier(loadout, worn);
        }

        void RefreshLevel(int level)
        {
            // Whichever level is further on: the account's, or the one earned on this computer.
            long into, needed;
            LevelData account = ProgressionCache.Current != null ? ProgressionCache.Current.level : null;
            if (account != null && account.level >= DeviceProgress.Level)
            {
                into = account.xpIntoLevel;
                needed = account.level >= account.maxLevel ? 0 : account.xpForNextLevel;
            }
            else
            {
                Levels.LevelFor(DeviceProgress.Xp, out into, out needed);
            }
            _level.text = "LEVEL " + level;
            _xpBar.style.width = Length.Percent(needed > 0 ? 100f * Mathf.Clamp01(into / (float)needed) : 100f);
            _xp.text = needed > 0 ? into + " / " + needed + " XP to level " + (level + 1) + ". Every match you finish earns XP." : "Top level";

            ArmorLayer next = null;
            for (int a = 0; a < ArmorData.Areas; a++)
            {
                for (int n = 1; n <= ArmorData.MaxLayers; n++)
                {
                    ArmorLayer layer = ArmorRules.Layer((ArmorArea)a, n);
                    if (layer.UnlockLevel > level && (next == null || layer.UnlockLevel < next.UnlockLevel)) next = layer;
                }
            }
            string text = next != null ? "Next: " + next.Name + " at level " + next.UnlockLevel + "." : "You have opened all the armor.";
            // The server only knows the account's level.
            if (account != null && account.level < level) text += "\nFind match goes by your account's level, " + account.level + ".";
            _next.text = text;
        }

        void ShowSoldier(Loadout loadout, ArmorData worn)
        {
            if (_preview == null)
            {
                _preview = CharacterPreview.Create(null, PictureWidth * 2, PictureHeight * 2, StageAside);
                _picture.style.backgroundImage = Background.FromRenderTexture(_preview.Texture);
                _held = null;
            }
            CharacterLook look = CosmeticsLibrary.Local?.Look ?? (_plainLook ??= new CharacterLook());
            _preview.Show(look, worn);

            Recoil.Shared.Weapons.WeaponBuild primary = loadout.Weapons[0];
            CosmeticItem skin = primary != null ? look.SkinFor(primary.Weapon.weaponId) : null;
            string held = primary == null ? "" : primary.Weapon.weaponId + "|" + string.Join(",", primary.FittedIds()) + "|" + (skin != null ? skin.Id : "");
            if (held == _held) return;
            _held = held;
            _preview.Hold(primary, skin);
        }

        // ------------------------------------------------------------------ pieces of the pane

        static Label Heading(VisualElement parent, string text)
        {
            var label = new Label(text);
            label.AddToClassList("armory-group");
            parent.Add(label);
            return label;
        }

        static Label Note(VisualElement parent)
        {
            var label = new Label();
            label.AddToClassList("armor-note");
            parent.Add(label);
            return label;
        }

        /// <summary>A name, a bar and a number. Returns the bar's filled part.</summary>
        static VisualElement Row(VisualElement parent, string title, out Label value)
        {
            var row = new VisualElement();
            row.AddToClassList("bar-row");
            var label = new Label(title);
            label.AddToClassList("bar-label");
            label.style.width = 100;
            row.Add(label);
            var track = new VisualElement();
            track.AddToClassList("bar-track");
            var bar = new VisualElement();
            bar.AddToClassList("bar-base");
            track.Add(bar);
            row.Add(track);
            value = new Label();
            value.AddToClassList("armor-value");
            row.Add(value);
            parent.Add(row);
            return bar;
        }
    }
}
