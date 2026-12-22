using UnityEngine;
using Recoil.Shared.Weapons;

namespace Recoil.Client.Weapons
{
    /// <summary>
    /// A weapon in a soldier's hands, seen from outside: another player's, or the one that casts the
    /// player's own shadow. It is worked and loaded just as it is in the first-person view, from as
    /// little as is known of it there: when it fires, and when they are loading it.
    /// </summary>
    public sealed class HeldGun
    {
        /// <summary>How much of the tipping of the gun in the first-person view shows from outside, where it stays nearer the shoulder.</summary>
        const float TipShare = 0.5f;

        readonly ViewModelLayout _layout;
        readonly WeaponStats _stats;
        readonly Vector3 _at;
        readonly Quaternion _turn;
        /// <summary>How long after a shot the trigger is still held back: until the next, for a gun that goes on firing.</summary>
        readonly float _holds;
        float _loading, _sinceShot = 100f;
        bool _wasEmpty;

        /// <param name="layout">The weapon, already placed in the soldier's hands.</param>
        public HeldGun(in ViewModelLayout layout, WeaponBuild build)
        {
            _layout = layout;
            _stats = build.ResolveStats();
            _holds = _stats.fireMode == FireMode.Automatic ? 1.4f * _stats.SecondsPerShot : 0f;
            _at = layout.Root.localPosition;
            _turn = layout.Root.localRotation;
            if (layout.Handling != null) layout.Handling.Heard += cue => Heard?.Invoke(cue);
        }

        /// <summary>Something that makes a sound has just happened to it.</summary>
        public event System.Action<HandlingCue> Heard;

        public void Fired()
        {
            _sinceShot = 0f;
            _layout.Handling?.Fired();
        }

        /// <param name="empty">It was empty when they started to load it.</param>
        public void Tick(bool reloading, bool empty, bool running, float dt)
        {
            GunHandling handling = _layout.Handling;
            if (handling == null || _layout.Root == null || _layout.Parts == null) return;
            _loading = reloading ? _loading + dt : 0f;
            _sinceShot += dt;
            // (What it was at the start is what counts: rounds are going in.)
            if (_loading <= dt) _wasEmpty = empty;
            bool byRound = _stats.reloadStyle == ReloadStyle.PerRound;
            handling.Tick(new HandlingInput
            {
                Reloading = reloading, Elapsed = _loading, Total = _wasEmpty ? _stats.emptyReloadTime : _stats.reloadTime,
                IntroTime = _stats.reloadIntroTime, RoundTime = byRound ? _stats.reloadTime : 0f,
                Rounds = reloading && _wasEmpty ? 0 : 1, Capacity = _stats.magazineSize, FingerOff = running,
                Trigger = _sinceShot < _holds,
            }, dt);
            foreach (GunPart part in _layout.Parts.Values) part.Apply();
            Quaternion tip = Quaternion.Euler(handling.TipTurn * TipShare);
            _layout.Root.localPosition = _at + _turn * (handling.Tip * TipShare + WeaponViewModel.TipPivot - tip * WeaponViewModel.TipPivot);
            _layout.Root.localRotation = _turn * tip;
        }
    }
}
