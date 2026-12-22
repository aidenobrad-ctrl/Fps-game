using System;
using System.Collections.Generic;
using Recoil.Shared.Combat;

namespace Recoil.Shared.Loadouts
{
    /// <summary>One layer of armor on one part of the body.</summary>
    public sealed class ArmorLayer
    {
        public readonly ArmorArea Area;
        /// <summary>1 goes on over the uniform, 2 over 1, 3 over 2.</summary>
        public readonly int Number;
        public readonly string Name;
        public readonly string Description;
        /// <summary>The player level that opens it.</summary>
        public readonly int UnlockLevel;
        /// <summary>Percent of the damage to its part of the body that this layer adds to what the layers under it stop.</summary>
        public readonly int Protection;
        /// <summary>Percent this layer takes off how fast its wearer moves.</summary>
        public readonly float Weight;

        /// <summary>"Shoulder plates unlock", "Blast visor unlocks".</summary>
        public bool Plural => Name.EndsWith("s", StringComparison.Ordinal);

        public ArmorLayer(ArmorArea area, int number, string name, string description, int unlockLevel, int protection, float weight)
        {
            Area = area;
            Number = number;
            Name = name;
            Description = description;
            UnlockLevel = unlockLevel;
            Protection = protection;
            Weight = weight;
        }
    }

    /// <summary>
    /// What armor does. Each part of the body (head, chest, arms, legs) takes up to three
    /// layers, worn one over the other. Every layer stops a share of the damage to that part
    /// and slows the wearer a little, and the heavier ones open later in the game.
    ///
    /// The server decides what armor stops (<see cref="ArmorSoak"/>). How fast someone moves
    /// is part of the movement both sides simulate, so it comes from the loadout everyone has.
    /// </summary>
    public static class ArmorRules
    {
        static readonly ArmorLayer[] All =
        {
            new ArmorLayer(ArmorArea.Head, 1, "Combat helmet", "A hard shell over foam pads, strapped under the chin.", 7, 10, 0.5f),
            new ArmorLayer(ArmorArea.Head, 2, "Ear and jaw guards", "Padded cups over the ears, and a hard guard round the jaw.", 20, 8, 0.5f),
            new ArmorLayer(ArmorArea.Head, 3, "Blast visor", "A thick visor over the eyes, and a second plate on the brow.", 40, 7, 0.5f),

            new ArmorLayer(ArmorArea.Chest, 1, "Padded vest", "Soft nylon armor round the ribs, the shoulders and the neck.", 1, 8, 1.5f),
            new ArmorLayer(ArmorArea.Chest, 2, "Strike plates", "Hard plates over the padding, front and back.", 10, 7, 1.5f),
            new ArmorLayer(ArmorArea.Chest, 3, "Heavy plates", "A second plate on the chest, a ridge down the spine, and plates for the collar and waist.", 25, 7, 2f),

            new ArmorLayer(ArmorArea.Arms, 1, "Arm padding", "Soft pads strapped on the shoulders, upper arms and forearms.", 5, 6, 0.5f),
            new ArmorLayer(ArmorArea.Arms, 2, "Shoulder plates", "Hard plates, one over the other, on both shoulders.", 16, 5, 0.5f),
            new ArmorLayer(ArmorArea.Arms, 3, "Arm guards", "Plates along the forearms and upper arms, and cups on the elbows.", 32, 5, 1f),

            new ArmorLayer(ArmorArea.Legs, 1, "Leg padding", "Soft pads strapped on the thighs and shins.", 3, 6, 1f),
            new ArmorLayer(ArmorArea.Legs, 2, "Shin guards", "Hard plates from the knee to the boot, and caps on the knees.", 13, 5, 1f),
            new ArmorLayer(ArmorArea.Legs, 3, "Thigh plates", "Plates down the thighs and over the hips.", 28, 5, 1.5f),
        };

        /// <summary>A layer by its number, from 1. Null when there is no such layer.</summary>
        public static ArmorLayer Layer(ArmorArea area, int number)
        {
            int i = (int)area * ArmorData.MaxLayers + number - 1;
            return number >= 1 && number <= ArmorData.MaxLayers && i < All.Length ? All[i] : null;
        }

        public static string Title(ArmorArea area) => area.ToString();

        /// <summary>How many layers a level has opened on a part of the body.</summary>
        public static int OpenLayers(ArmorArea area, int level)
        {
            int open = 0;
            while (open < ArmorData.MaxLayers && Layer(area, open + 1).UnlockLevel <= level) open++;
            return open;
        }

        /// <summary>A copy of the armor a level may wear: on each part, the layers up to the first still locked.</summary>
        /// <param name="notes">If given, receives a line for every part something was taken off.</param>
        public static ArmorData Limit(ArmorData armor, int level, List<string> notes = null)
        {
            ArmorData worn = ArmorData.Clean(armor);
            for (int i = 0; i < ArmorData.Areas; i++)
            {
                var area = (ArmorArea)i;
                int open = OpenLayers(area, level);
                if (worn.Get(area) <= open) continue;
                ArmorLayer locked = Layer(area, open + 1);
                notes?.Add(locked.Name + (locked.Plural ? " unlock" : " unlocks") + " at level " + locked.UnlockLevel + ".");
                worn.Set(area, open);
            }
            return worn;
        }

        /// <summary>Percent of the damage to a part of the body that its layers stop together.</summary>
        public static int Protection(ArmorArea area, int layers)
        {
            int percent = 0;
            for (int i = 1; i <= layers && i <= ArmorData.MaxLayers; i++) percent += Layer(area, i).Protection;
            return percent;
        }

        /// <summary>
        /// Percent of a hit that armor stops, by where it lands. Shots at arms and legs are one
        /// kind of hit, so the armor on both counts towards it. Explosions and blades strike the body.
        /// </summary>
        public static int Protection(ArmorData armor, HitZone zone)
        {
            if (armor == null) return 0;
            switch (zone)
            {
                case HitZone.Head: return Protection(ArmorArea.Head, armor.head);
                case HitZone.Body: return Protection(ArmorArea.Chest, armor.chest);
                case HitZone.Limb: return Protection(ArmorArea.Arms, armor.arms) + Protection(ArmorArea.Legs, armor.legs);
                default: return 0;
            }
        }

        /// <summary>Percent the armor takes off how fast its wearer moves.</summary>
        public static float Weight(ArmorData armor)
        {
            if (armor == null) return 0f;
            float percent = 0f;
            for (int area = 0; area < ArmorData.Areas; area++)
            {
                int layers = armor.Get((ArmorArea)area);
                for (int i = 1; i <= layers && i <= ArmorData.MaxLayers; i++) percent += Layer((ArmorArea)area, i).Weight;
            }
            return percent;
        }

        /// <summary>What the armor's weight does to movement speed: 1 with none on, a little less with each layer.</summary>
        public static float SpeedMultiplier(ArmorData armor) => 1f - Weight(armor) / 100f;

        /// <summary>
        /// Armor for a bot or a practice target: the same every time for the same seed, and
        /// heavier the further on in the game it plays as.
        /// </summary>
        /// <param name="level">The player level it plays as; it wears nothing that level has not opened.</param>
        public static ArmorData ForField(uint seed, int level)
        {
            var armor = new ArmorData();
            for (int i = 0; i < ArmorData.Areas; i++)
            {
                // Bits of the seed, spread so neighbouring seeds do not dress alike.
                uint roll = (seed * 2654435761u + (uint)i * 40503u) >> 13;
                int open = OpenLayers((ArmorArea)i, level);
                armor.Set((ArmorArea)i, (int)(roll % (uint)(open + 1)));
            }
            // Everyone has at least the vest, if it is open to them.
            if (armor.chest == 0) armor.Set(ArmorArea.Chest, Math.Min(1, OpenLayers(ArmorArea.Chest, level)));
            return armor;
        }
    }

    /// <summary>
    /// Works out what armor takes off each hit someone receives. Every hit in the game is a
    /// multiple of five, so what armor stops is saved up and taken off in fives: with armor
    /// that stops 8%, hits of 25 arrive as 25, 25, 20, 25, 20... Two rules keep it fair:
    /// a hit is never stopped altogether, and one that would kill someone unhurt (a sniper's
    /// head shot, and nothing else) goes straight through.
    /// </summary>
    public struct ArmorSoak
    {
        const float Step = Recoil.Shared.Weapons.DamageCalculator.Step;

        /// <summary>Stopped, but not yet taken off a hit.</summary>
        float _saved;

        /// <summary>What a hit does after armor.</summary>
        public float Apply(ArmorData armor, HitZone zone, float amount, float fullHealth)
        {
            int percent = ArmorRules.Protection(armor, zone);
            if (percent <= 0 || amount <= Step || amount >= fullHealth) return amount;

            _saved += amount * percent / 100f;
            // The small addition keeps sums such as 1.6 + 1.7 + 1.7 from falling just short of five.
            float off = Step * (float)Math.Floor(_saved / Step + 0.001f);
            off = Math.Min(off, amount - Step);
            _saved = Math.Max(0f, _saved - off);
            return amount - off;
        }

        /// <summary>Starts afresh, as for someone who has just been placed.</summary>
        public void Reset() => _saved = 0f;
    }
}
