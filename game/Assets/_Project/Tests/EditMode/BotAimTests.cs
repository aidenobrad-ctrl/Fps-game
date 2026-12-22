using NUnit.Framework;
using UnityEngine;
using Recoil.Server.Bots;
using Recoil.Shared.Simulation;
using Recoil.Shared.Weapons;

namespace Recoil.Tests
{
    /// <summary>The bots' aim, played against somebody standing still or stepping from side to side.</summary>
    public class BotAimTests
    {
        const float Dt = SimConstants.TickDelta;
        static readonly Vector3 Eye = new Vector3(0f, 1.6f, 0f);

        struct Fight
        {
            public float Hits, Seconds, FastestTurn, FirstShot;
            public int Presses;
        }

        /// <summary>Twelve seconds of shooting at somebody, many times over: how much of it is on them.</summary>
        static Fight Play(int skill, float distance, bool strafing, FireMode mode = FireMode.Automatic, float facing = 40f)
        {
            var fight = new Fight { FirstShot = float.MaxValue };
            int on = 0, fired = 0;
            for (uint n = 0; n < 60; n++)
            {
                var random = new DeterministicRandom(n * 77 + 5);
                var aim = new BotAim(skill, n * 31 + 7);
                aim.Face(facing, 0f);
                Vector3 feet = new Vector3(0f, 0f, distance);
                float way = 1f, until = 0f;
                bool was = false;
                aim.Notice(Eye, feet + Vector3.up * 1.2f);
                for (int tick = 0; tick < 12 * SimConstants.TickRate; tick++)
                {
                    float time = tick * Dt;
                    if (time >= until)
                    {
                        way = random.NextFloat() < 0.5f ? -1f : 1f;
                        until = time + 0.4f + random.NextFloat() * 0.7f;
                    }
                    if (Mathf.Abs(feet.x) > 3f && feet.x * way > 0f) way = -way;
                    Vector3 velocity = strafing ? new Vector3(way * 4.5f, 0f, 0f) : Vector3.zero;
                    feet += velocity * Dt;

                    float before = aim.Yaw;
                    bool shoot = aim.Track(Eye, feet + Vector3.up * 1.2f, velocity, distance, mode, false);
                    fight.FastestTurn = Mathf.Max(fight.FastestTurn, Mathf.Abs(Mathf.DeltaAngle(before, aim.Yaw)) / Dt);
                    if (shoot && !was) fight.Presses++;
                    was = shoot;
                    if (!shoot) continue;
                    fight.FirstShot = Mathf.Min(fight.FirstShot, time);
                    fired++;
                    Vector3 looking = AimMath.Direction(aim.Yaw, aim.Pitch), at = Eye + looking * (distance / looking.z);
                    if (Mathf.Abs(at.x - feet.x) < 0.25f && at.y > 0f && at.y < 1.8f) on++;
                }
            }
            fight.Hits = fired > 0 ? on / (float)fired : 0f;
            fight.Seconds = fired * Dt / 60f;
            return fight;
        }

        [Test]
        public void ABetterBot_IsOnTargetMoreOften_AndNoneAlways()
        {
            foreach (bool strafing in new[] { false, true })
            {
                float easy = Play(0, 15f, strafing).Hits, normal = Play(1, 15f, strafing).Hits, hard = Play(2, 15f, strafing).Hits;
                Assert.That(easy, Is.GreaterThan(0.03f), "easy ones still hit sometimes");
                Assert.That(normal, Is.GreaterThan(easy * 1.1f));
                Assert.That(hard, Is.GreaterThan(normal * 1.1f));
                Assert.That(hard, Is.LessThan(strafing ? 0.75f : 0.9f), "and hard ones miss");
            }
        }

        [Test]
        public void MovingAbout_AndBeingFurtherAway_BothHelp()
        {
            for (int skill = 0; skill < 3; skill++)
            {
                Assert.That(Play(skill, 15f, true).Hits, Is.LessThan(Play(skill, 15f, false).Hits * 0.85f), "stepping from side to side");
                Assert.That(Play(skill, 30f, false).Hits, Is.LessThan(Play(skill, 10f, false).Hits * 0.8f), "keeping away");
            }
        }

        [Test]
        public void ItTurnsLikeAHand_NotAllAtOnce()
        {
            foreach (int skill in new[] { 0, 1, 2 })
            {
                Fight fight = Play(skill, 12f, true, facing: 150f);
                Assert.That(fight.FastestTurn, Is.LessThan(700f), "degrees a second");
                Assert.That(fight.FirstShot, Is.GreaterThan(0.12f), "time to turn round, and to be sure");
            }
        }

        [Test]
        public void ItShootsInBursts_AndTapsNoFasterThanAFinger()
        {
            foreach (int skill in new[] { 0, 1, 2 })
            {
                Fight automatic = Play(skill, 15f, false);
                Assert.That(automatic.Seconds, Is.InRange(1.5f, 11f), "of twelve seconds: it lets go now and then");
                Assert.That(automatic.Presses / 60f, Is.GreaterThan(4f), "bursts");
                Assert.That(Play(skill, 15f, false, FireMode.SemiAuto).Presses / 60f / 12f, Is.InRange(0.8f, 7f), "taps a second");
            }
        }

        [Test]
        public void LosingSightOfSomeone_ItStopsAMomentLate()
        {
            var aim = new BotAim(1, 9);
            Vector3 at = new Vector3(0f, 1.2f, 6f);
            aim.Notice(Eye, at);
            for (int i = 0; i < 600 && !aim.Shooting; i++) aim.Track(Eye, at, Vector3.zero, 6f, FireMode.Automatic, false);
            Assert.That(aim.Shooting, "it shoots at somebody standing in front of it");
            int late = 0;
            while (aim.Lost(FireMode.Automatic) && late < 600) late++;
            Assert.That(late * Dt, Is.InRange(0.02f, 0.5f));
            Assert.That(aim.Shooting, Is.False);
        }
    }
}
