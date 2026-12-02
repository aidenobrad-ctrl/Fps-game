using System;
using UnityEngine;
using Recoil.Shared.Simulation;

namespace Recoil.Shared.Loadouts
{
    /// <summary>One utility slot's state.</summary>
    public struct UtilitySlotState
    {
        public int Charges;
        /// <summary>Time until this slot can be thrown again.</summary>
        public float Cooldown;
        /// <summary>Progress towards getting a charge back, in seconds.</summary>
        public float RechargeTimer;
    }

    /// <summary>
    /// Runs the two utility slots: charges, the wind-up of a throw, cooldowns and recharging.
    /// Like the weapon simulator it only decides when a throw is released; the caller turns
    /// that into a projectile.
    ///
    /// A throw starts when the button is pressed and leaves the hand when the wind-up is over,
    /// so a tap throws at once. Held past the wind-up, the throw waits, aimed (the game draws
    /// where it will land), until the button is let go.
    /// </summary>
    public sealed class UtilityBelt
    {
        readonly UtilityDefinition[] _items;
        readonly int[] _maxCharges;
        readonly UtilitySlotState[] _slots;
        int _throwing = -1;
        float _throwTimer;
        InputButtons _previousButtons;

        /// <summary>Presentation hook: a throw has started. Argument is the slot.</summary>
        public event Action<int> ThrowStarted;

        public int SlotCount => _items.Length;

        /// <summary>A throw is winding up or being aimed. The weapon in hand cannot be used meanwhile.</summary>
        public bool IsThrowing => _throwing >= 0;

        /// <summary>The wind-up is over and the button still held: the throw waits, aimed, to be let go.</summary>
        public bool IsAiming => _throwing >= 0 && _throwTimer <= 0f;

        /// <summary>The slot whose item left the hand in the most recent tick, or -1.</summary>
        public int ReleasedSlot { get; private set; } = -1;

        /// <summary>Used charges come back over time. On in the firing range, off in matches.</summary>
        public bool Recharges { get; set; }
        public float RechargeMultiplier { get; set; } = 1f;

        /// <param name="items">One item per slot. A slot may be null if nothing is carried there.</param>
        /// <param name="charges">How many of each are carried.</param>
        public UtilityBelt(UtilityDefinition[] items, int[] charges)
        {
            _items = items;
            _maxCharges = charges;
            _slots = new UtilitySlotState[items.Length];
            for (int i = 0; i < items.Length; i++) _slots[i].Charges = charges[i];
        }

        /// <summary>The slot whose throw is winding up, or -1.</summary>
        public int ThrowingSlot => _throwing;
        public float ThrowTimer => _throwTimer;
        public InputButtons PreviousButtons => _previousButtons;

        /// <summary>Puts the belt into a saved state.</summary>
        public void SetState(UtilitySlotState[] slots, int throwingSlot, float throwTimer, InputButtons previousButtons)
        {
            for (int i = 0; i < _slots.Length && i < slots.Length; i++) _slots[i] = slots[i];
            _throwing = throwingSlot >= 0 && throwingSlot < _slots.Length ? throwingSlot : -1;
            _throwTimer = throwTimer;
            _previousButtons = previousButtons;
            ReleasedSlot = -1;
        }

        public UtilityDefinition GetItem(int slot) => _items[slot];
        public UtilitySlotState GetState(int slot) => _slots[slot];
        public int MaxCharges(int slot) => _maxCharges[slot];

        /// <summary>Advances the belt by one tick.</summary>
        /// <param name="canUse">False while the hands are busy with something else, such as a mantle.</param>
        public void Simulate(in PlayerInputCmd cmd, bool canUse, float dt)
        {
            ReleasedSlot = -1;
            InputButtons pressed = cmd.Buttons & ~_previousButtons;
            _previousButtons = cmd.Buttons;

            for (int i = 0; i < _slots.Length; i++)
            {
                UtilityDefinition item = _items[i];
                if (item == null) continue;

                _slots[i].Cooldown = Mathf.Max(0f, _slots[i].Cooldown - dt);

                if (!Recharges || item.rechargeTime <= 0f || _slots[i].Charges >= _maxCharges[i]) continue;
                _slots[i].RechargeTimer += dt * RechargeMultiplier;
                if (_slots[i].RechargeTimer >= item.rechargeTime)
                {
                    _slots[i].RechargeTimer = 0f;
                    _slots[i].Charges++;
                }
            }

            if (_throwing >= 0)
            {
                // Being interrupted (a mantle) cancels the throw without spending the charge.
                if (!canUse)
                {
                    _throwing = -1;
                    return;
                }

                _throwTimer = Mathf.Max(0f, _throwTimer - dt);
                if (_throwTimer > 0f) return;
                // Still held: aiming, until it is let go.
                if ((cmd.Buttons & InputButtons.Utility1) != 0) return;

                _slots[_throwing].Charges--;
                _slots[_throwing].Cooldown = _items[_throwing].cooldown;
                ReleasedSlot = _throwing;
                _throwing = -1;
                return;
            }

            if (!canUse) return;
            int wanted = (pressed & InputButtons.Utility1) != 0 ? 0 : -1;
            if (wanted < 0 || wanted >= _slots.Length || _items[wanted] == null) return;
            if (_slots[wanted].Charges <= 0 || _slots[wanted].Cooldown > 0f) return;

            _throwing = wanted;
            _throwTimer = _items[wanted].throwTime;
            ThrowStarted?.Invoke(wanted);
        }
    }
}
