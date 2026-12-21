using System;
using UnityEngine;
using Recoil.Shared.Loadouts;

namespace Recoil.Shared.Combat
{
    /// <summary>Hit points for anything that can be shot.</summary>
    [DisallowMultipleComponent]
    public sealed class Health : MonoBehaviour, IDamageable
    {
        [Min(1f)] public float maxHealth = HealthRules.Standard;

        /// <summary>What it wears, which takes a share off every hit that lands on it. Null: none.</summary>
        public ArmorData Armor { get; set; }
        ArmorSoak _soak;

        public float Current { get; private set; }
        public bool IsAlive => Current > 0f;
        public float Fraction => maxHealth > 0f ? Current / maxHealth : 0f;

        public event Action<DamageInfo, DamageResult> Damaged;
        public event Action<DamageInfo> Died;
        public event Action Revived;

        void Awake()
        {
            Current = maxHealth;
        }

        public DamageResult ApplyDamage(in DamageInfo info)
        {
            if (!IsAlive || info.Amount <= 0f) return default;

            float amount = _soak.Apply(Armor, info.Zone, info.Amount, maxHealth);
            float applied = Mathf.Min(amount, Current);
            Current -= applied;

            var result = new DamageResult
            {
                Applied = applied,
                Killed = Current <= 0f,
                Armored = ArmorRules.Protection(Armor, info.Zone) > 0,
            };
            Damaged?.Invoke(info, result);
            if (result.Killed) Died?.Invoke(info);
            return result;
        }

        public void Revive()
        {
            Current = maxHealth;
            _soak.Reset();
            Revived?.Invoke();
        }
    }
}
