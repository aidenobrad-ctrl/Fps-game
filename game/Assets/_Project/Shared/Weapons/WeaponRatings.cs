using System.Collections.Generic;
using UnityEngine;
using Recoil.Shared.Combat;

namespace Recoil.Shared.Weapons
{
    /// <summary>One line of a weapon's card: what it is called, the number, and how it is written.</summary>
    public struct WeaponFigure
    {
        /// <summary>Null for a line this kind of weapon has nothing to put on.</summary>
        public string Title;
        public string Text;
        public float Value;
        /// <summary>For recoil and reloading, where less is better.</summary>
        public bool LessIsBetter;

        public bool Better(float than) => LessIsBetter ? Value < than : Value > than;
    }

    /// <summary>
    /// A weapon's stats boiled down to the few a player compares, each the plain number the game
    /// itself uses: nothing is scored, squeezed or weighed against anything. The armory writes them
    /// out with a bar beside each; the simulation reads none of them.
    /// </summary>
    public struct WeaponRatings
    {
        const float TargetHealth = HealthRules.Standard;
        /// <summary>Recoil is the average over a burst this long, or the whole magazine if that is shorter.</summary>
        const int KickShots = 10;
        /// <summary>Further than one can see on any map: full damage this far out is full damage everywhere.</summary>
        const float AnyDistance = 100f;

        /// <summary>Damage of one trigger pull landing fully on the body at close range.</summary>
        public float DamagePerShot;
        /// <summary>The same to the head.</summary>
        public float DamageToHead;
        /// <summary>Shots per minute actually achievable, counting burst pauses and charge time.</summary>
        public float EffectiveRpm;
        /// <summary>Body shots to drop somebody at full health without armor, at close range.</summary>
        public int ShotsToKill;
        public int HeadshotsToKill;
        /// <summary>Seconds from the first shot to the kill, every shot landing on the body.</summary>
        public float TimeToKill;
        /// <summary>How far each shot kicks the view when aiming, in degrees.</summary>
        public float Kick;
        /// <summary>From empty to full, however it is loaded.</summary>
        public float FullReload;

        public const int Lines = 6;
        /// <summary>The lines of its card, always as many. Some may be blank.</summary>
        public WeaponFigure[] Figures;

        public static WeaponRatings From(WeaponStats s)
        {
            var r = new WeaponRatings();
            float interval = s.SecondsPerShot;
            int pellets = Mathf.Max(1, s.pellets);
            bool melee = s.ballistics == BallisticsType.Melee, blast = s.explosionRadius > 0f;

            r.DamagePerShot = s.damage * pellets;
            r.DamageToHead = melee || blast ? r.DamagePerShot : r.DamagePerShot * s.headMultiplier;
            r.ShotsToKill = ShotsFor(r.DamagePerShot);
            r.HeadshotsToKill = ShotsFor(r.DamageToHead);

            float leadIn = 0f;
            switch (s.fireMode)
            {
                case FireMode.Burst:
                {
                    int burst = Mathf.Max(1, s.burstCount);
                    r.EffectiveRpm = 60f * burst / (burst * interval + s.burstCooldown);
                    break;
                }
                case FireMode.Charge:
                    r.EffectiveRpm = 60f / (s.chargeTime + interval);
                    leadIn = s.chargeTime;
                    break;
                default:
                    r.EffectiveRpm = s.roundsPerMinute;
                    break;
            }
            if (melee) leadIn = s.meleeHitDelay;

            if (r.ShotsToKill > 0)
            {
                int gaps = r.ShotsToKill - 1;
                float time = leadIn;
                if (s.fireMode == FireMode.Burst)
                    time += gaps * interval + (gaps / Mathf.Max(1, s.burstCount)) * s.burstCooldown;
                else if (s.fireMode == FireMode.Charge)
                    time += gaps * (interval + s.chargeTime);
                else
                    time += gaps * interval;
                r.TimeToKill = time;
            }

            int shots = s.magazineSize > 0 ? Mathf.Min(KickShots, s.magazineSize) : KickShots;
            for (int i = 0; i < shots; i++) r.Kick += s.GetRecoilKick(i).magnitude * s.adsRecoilMultiplier / shots;

            if (s.UsesAmmo)
                r.FullReload = s.reloadStyle == ReloadStyle.PerRound ? s.reloadIntroTime + s.reloadTime * s.magazineSize : s.emptyReloadTime;

            r.Figures = new WeaponFigure[Lines];
            string damage = pellets > 1 ? Number(s.damage) + " x " + pellets : Number(s.damage);
            r.Figures[0] = Line("Damage", damage, r.DamagePerShot);
            if (melee)
            {
                r.Figures[1] = Line("Speed", Number(r.EffectiveRpm) + " swings/min", r.EffectiveRpm);
                r.Figures[2] = Line("Reach", Number(s.meleeRange) + " m", s.meleeRange);
                return r;
            }
            r.Figures[1] = Line("Fire rate", Number(r.EffectiveRpm) + " shots/min", r.EffectiveRpm);
            r.Figures[2] = blast ? Line("Blast", Number(s.explosionRadius) + " m around", s.explosionRadius)
                : s.ballistics == BallisticsType.Projectile ? Line("Speed", Number(s.projectileSpeed) + " m/s", s.projectileSpeed)
                : Line("Range", s.falloffStart >= AnyDistance ? "any distance" : Number(s.falloffStart) + " m", Mathf.Min(s.falloffStart, AnyDistance));
            r.Figures[3] = Line("Recoil", r.Kick.ToString("0.00") + "\u00b0 a shot", r.Kick, true);
            if (!s.UsesAmmo) return r;
            r.Figures[4] = Line("Magazine", s.magazineSize + (s.magazineSize == 1 ? " round" : " rounds"), s.magazineSize);
            r.Figures[5] = Line("Reload", r.FullReload.ToString("0.0") + " s", r.FullReload, true);
            return r;
        }

        static WeaponFigure Line(string title, string text, float value, bool less = false) =>
            new WeaponFigure { Title = title, Text = text, Value = value, LessIsBetter = less };

        static int ShotsFor(float damage) => damage > 0f ? Mathf.CeilToInt(TargetHealth / damage - 0.0001f) : 0;

        static string Number(float value) => value.ToString(value >= 10f ? "0" : "0.#");
    }

    /// <summary>
    /// How long a bar to draw beside a figure. A full bar is the most any weapon in the group
    /// has (every primary weapon, for example), and a bar half as long is a number half as big.
    /// </summary>
    public sealed class WeaponRatingScale
    {
        readonly Dictionary<string, float> _most = new Dictionary<string, float>();

        public static WeaponRatingScale From(IEnumerable<WeaponStats> weapons)
        {
            var scale = new WeaponRatingScale();
            foreach (WeaponStats stats in weapons)
            {
                if (stats == null) continue;
                foreach (WeaponFigure figure in WeaponRatings.From(stats).Figures)
                {
                    if (figure.Title == null) continue;
                    scale._most.TryGetValue(figure.Title, out float most);
                    scale._most[figure.Title] = Mathf.Max(most, figure.Value);
                }
            }
            return scale;
        }

        /// <summary>0..1 for a bar.</summary>
        public float Bar(in WeaponFigure figure) =>
            figure.Title != null && _most.TryGetValue(figure.Title, out float most) && most > 0f ? Mathf.Clamp01(figure.Value / most) : 0f;
    }
}
