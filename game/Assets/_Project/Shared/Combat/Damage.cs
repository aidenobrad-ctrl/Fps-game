using UnityEngine;

namespace Recoil.Shared.Combat
{
    public enum HitZone : byte
    {
        Body,
        Head,
        Limb,
        /// <summary>
        /// The weapon in their hands. It takes the bullet instead of them: no damage, but it
        /// may break (<see cref="DamageResult.WeaponBroken"/>).
        /// </summary>
        Weapon,
    }

    /// <summary>One instance of damage, as handed to whatever was hit.</summary>
    public struct DamageInfo
    {
        public float Amount;
        public HitZone Zone;
        public Vector3 Point;
        public Vector3 Direction;
        public float Distance;
        public string WeaponId;
        /// <summary>Who dealt it, when known. Lets a target refuse its own damage and the match credit a kill.</summary>
        public IDamageable Attacker;
    }

    /// <summary>What actually happened when damage was applied.</summary>
    public struct DamageResult
    {
        /// <summary>Health removed. Less than the requested amount on an overkill, 0 if already dead.</summary>
        public float Applied;
        public bool Killed;
        /// <summary>It landed on armor, which stops a share of what lands on it.</summary>
        public bool Armored;
        /// <summary>The shot was taken by the weapon in their hands, not by them.</summary>
        public bool WeaponStruck;
        /// <summary>...and it broke.</summary>
        public bool WeaponBroken;
    }

    /// <summary>A hit that dealt damage, for hit markers, damage numbers and stats.</summary>
    public struct HitReport
    {
        /// <summary>Simulation tick the damage was applied on.</summary>
        public int Tick;
        public Vector3 Point;
        public float Damage;
        public HitZone Zone;
        public bool Killed;
        /// <summary>It landed on armor.</summary>
        public bool Armored;
        /// <summary>How far the shot travelled, or for an explosion, how far from its centre.</summary>
        public float Distance;
        public IDamageable Target;
        public string WeaponId;
        /// <summary>Who dealt it, when known.</summary>
        public IDamageable Attacker;
        /// <summary>A shot on the weapon in their hands (<see cref="HitZone.Weapon"/>) broke it.</summary>
        public bool WeaponBroken;
    }

    public interface IDamageable
    {
        bool IsAlive { get; }
        DamageResult ApplyDamage(in DamageInfo info);
    }
}
