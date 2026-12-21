using System.Collections.Generic;
using NUnit.Framework;
using Recoil.Shared.Combat;
using Recoil.Shared.Loadouts;

namespace Recoil.Tests
{
    /// <summary>What armor stops, what it weighs, and when it opens.</summary>
    public class ArmorTests
    {
        static ArmorData Wear(int head = 0, int chest = 0, int arms = 0, int legs = 0) =>
            new ArmorData { head = head, chest = chest, arms = arms, legs = legs };

        static readonly ArmorData Everything = new ArmorData { head = 3, chest = 3, arms = 3, legs = 3 };

        [Test]
        public void EveryLayer_StopsMore_WeighsMore_AndOpensLater_ThanTheOneUnderIt()
        {
            for (int i = 0; i < ArmorData.Areas; i++)
            {
                var area = (ArmorArea)i;
                for (int number = 1; number <= ArmorData.MaxLayers; number++)
                {
                    ArmorLayer layer = ArmorRules.Layer(area, number);
                    Assert.That(layer.Area, Is.EqualTo(area));
                    Assert.That(layer.Number, Is.EqualTo(number), layer.Name);
                    Assert.That(layer.Protection, Is.GreaterThan(0), layer.Name);
                    Assert.That(layer.Weight, Is.GreaterThan(0f), layer.Name);
                    Assert.That(layer.UnlockLevel, Is.InRange(1, 50), layer.Name);
                    if (number > 1) Assert.That(layer.UnlockLevel, Is.GreaterThan(ArmorRules.Layer(area, number - 1).UnlockLevel), layer.Name);
                }
                Assert.That(ArmorRules.Layer(area, 0), Is.Null);
                Assert.That(ArmorRules.Layer(area, ArmorData.MaxLayers + 1), Is.Null);
            }
        }

        [Test]
        public void AFullSuit_StopsAQuarterAtMostOrSo_AndSlowsOnlyALittle()
        {
            Assert.That(ArmorRules.SpeedMultiplier(null), Is.EqualTo(1f));
            Assert.That(ArmorRules.SpeedMultiplier(new ArmorData()), Is.EqualTo(1f));
            Assert.That(ArmorRules.SpeedMultiplier(Everything), Is.InRange(0.85f, 0.92f), "slightly slower");
            Assert.That(ArmorRules.Protection(Everything, HitZone.Head), Is.InRange(20, 35));
            Assert.That(ArmorRules.Protection(Everything, HitZone.Body), Is.InRange(20, 35));
            Assert.That(ArmorRules.Protection(Everything, HitZone.Limb), Is.InRange(20, 35));
            Assert.That(ArmorRules.Protection(Everything, HitZone.Weapon), Is.EqualTo(0));
        }

        [Test]
        public void Armor_CoversOnlyItsOwnPartOfTheBody()
        {
            Assert.That(ArmorRules.Protection(Wear(chest: 3), HitZone.Head), Is.EqualTo(0));
            Assert.That(ArmorRules.Protection(Wear(chest: 3), HitZone.Limb), Is.EqualTo(0));
            Assert.That(ArmorRules.Protection(Wear(head: 3), HitZone.Body), Is.EqualTo(0));
            int arms = ArmorRules.Protection(Wear(arms: 2), HitZone.Limb), legs = ArmorRules.Protection(Wear(legs: 1), HitZone.Limb);
            Assert.That(ArmorRules.Protection(Wear(arms: 2, legs: 1), HitZone.Limb), Is.EqualTo(arms + legs), "limbs are arms and legs alike");
        }

        [Test]
        public void HitsStayMultiplesOfFive_AndTheShareStoppedComesOutRight()
        {
            foreach (float hit in new[] { 10f, 25f, 35f, 65f, 100f })
            {
                foreach (int layers in new[] { 1, 2, 3 })
                {
                    ArmorData armor = Wear(chest: layers);
                    var soak = new ArmorSoak();
                    float dealt = 0f;
                    for (int i = 0; i < 200; i++)
                    {
                        float after = soak.Apply(armor, HitZone.Body, hit, 150f);
                        Assert.That(after % 5f, Is.EqualTo(0f).Within(0.0001f), hit + " through " + layers);
                        Assert.That(after, Is.InRange(5f, hit), hit + " through " + layers);
                        dealt += after;
                    }
                    float expected = hit * 200f * (1f - ArmorRules.Protection(ArmorArea.Chest, layers) / 100f);
                    Assert.That(dealt, Is.EqualTo(expected).Within(5.01f), hit + " through " + layers);
                }
            }
        }

        [Test]
        public void MoreArmor_TakesMoreShotsToGetThrough()
        {
            int Shots(ArmorData armor, float hit)
            {
                var soak = new ArmorSoak();
                float health = 150f;
                int shots = 0;
                while (health > 0f)
                {
                    health -= soak.Apply(armor, HitZone.Body, hit, 150f);
                    shots++;
                }
                return shots;
            }
            Assert.That(Shots(null, 25f), Is.EqualTo(6));
            Assert.That(Shots(Wear(chest: 1), 25f), Is.EqualTo(7));
            Assert.That(Shots(Wear(chest: 3), 25f), Is.EqualTo(8));
            Assert.That(Shots(null, 35f), Is.EqualTo(5));
            Assert.That(Shots(Wear(chest: 3), 35f), Is.EqualTo(6));
        }

        [Test]
        public void ASnipersHeadShot_GoesStraightThrough_AndASmallHitStillHurts()
        {
            var soak = new ArmorSoak();
            Assert.That(soak.Apply(Everything, HitZone.Head, 150f, 150f), Is.EqualTo(150f), "enough to kill someone unhurt");
            Assert.That(soak.Apply(Everything, HitZone.Head, 145f, 150f), Is.LessThan(145f));
            for (int i = 0; i < 50; i++) Assert.That(soak.Apply(Everything, HitZone.Body, 5f, 150f), Is.EqualTo(5f));
        }

        [Test]
        public void StartingAfresh_ForgetsWhatWasSavedUp()
        {
            ArmorData armor = Wear(chest: 1);       // 8%: two off every 25
            var soak = new ArmorSoak();
            Assert.That(soak.Apply(armor, HitZone.Body, 25f, 150f), Is.EqualTo(25f));
            Assert.That(soak.Apply(armor, HitZone.Body, 25f, 150f), Is.EqualTo(25f));
            soak.Reset();
            Assert.That(soak.Apply(armor, HitZone.Body, 25f, 150f), Is.EqualTo(25f));
            Assert.That(soak.Apply(armor, HitZone.Body, 25f, 150f), Is.EqualTo(25f));
            Assert.That(soak.Apply(armor, HitZone.Body, 25f, 150f), Is.EqualTo(20f));
        }

        [Test]
        public void ALevel_WearsOnlyWhatItHasOpened()
        {
            var notes = new List<string>();
            ArmorData starter = ArmorRules.Limit(Everything, 1, notes);
            Assert.That(starter.Same(Wear(chest: 1)), "a new player starts with the vest alone");
            Assert.That(notes.Count, Is.EqualTo(4));
            Assert.That(ArmorRules.Limit(Everything, 50).Same(Everything));
            Assert.That(Everything.head, Is.EqualTo(3), "the armor given is left alone");

            int before = -1;
            for (int level = 1; level <= 50; level++)
            {
                ArmorData open = ArmorRules.Limit(Everything, level);
                int layers = open.head + open.chest + open.arms + open.legs;
                Assert.That(layers, Is.GreaterThanOrEqualTo(before));
                Assert.That(ArmorRules.Limit(open, level).Same(open));
                before = layers;
            }
            Assert.That(before, Is.EqualTo(ArmorData.Areas * ArmorData.MaxLayers));
        }

        [Test]
        public void NumbersOutOfRange_ComeBackIn()
        {
            ArmorData clean = ArmorData.Clean(new ArmorData { head = -4, chest = 9, arms = 2, legs = int.MaxValue });
            Assert.That(clean.Same(Wear(head: 0, chest: 3, arms: 2, legs: 3)));
            Assert.That(ArmorData.Clean(null).Same(new ArmorData()));
        }

        [Test]
        public void BotsAndTargets_WearOnlyWhatTheirLevelHasOpen_TheSameEachTime()
        {
            bool heavy = false;
            for (uint seed = 0; seed < 400; seed++)
            {
                foreach (int level in new[] { 0, 5, 16, 32, 50 })
                {
                    ArmorData armor = ArmorRules.ForField(seed, level);
                    Assert.That(ArmorRules.Limit(armor, level).Same(armor), "seed " + seed + " at level " + level);
                    Assert.That(ArmorRules.ForField(seed, level).Same(armor));
                    if (level == 0) Assert.That(armor.Same(new ArmorData()));
                    else Assert.That(armor.chest, Is.GreaterThan(0));
                    heavy |= armor.chest == 3 && armor.head == 3;
                }
            }
            Assert.That(heavy, "some wear the heaviest there is");
        }
    }
}
