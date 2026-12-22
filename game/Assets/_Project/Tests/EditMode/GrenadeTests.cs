using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;
using Recoil.Shared.Simulation;
using Recoil.Shared.Weapons;

namespace Recoil.Tests
{
    /// <summary>How a hand grenade behaves once it has left the hand: hops that get lower, a short roll, and rest.</summary>
    public class GrenadeTests
    {
        // Well away from anything else that may be loaded.
        static readonly Vector3 Place = new Vector3(600f, 300f, 600f);
        readonly List<GameObject> _blocks = new List<GameObject>();

        static WeaponStats Frag() => new WeaponStats
        {
            ballistics = BallisticsType.Projectile, damage = 110, projectileSpeed = 17f, projectileGravity = 14f, projectileRadius = 0.1f,
            projectileLifetime = 6f, bounces = 12, bounceSpeedKept = 0.4f, explosionRadius = 5f, fuseTime = 3.5f, falloffStart = 1000f, falloffEnd = 1000f,
        };

        void Block(Vector3 centre, Vector3 size, float tilt = 0f)
        {
            var block = new GameObject("Block");
            block.transform.position = Place + centre;
            block.transform.localScale = size;
            block.transform.rotation = Quaternion.Euler(0f, 0f, tilt);
            block.AddComponent<BoxCollider>();
            _blocks.Add(block);
            Physics.SyncTransforms();
        }

        [TearDown]
        public void TearDown()
        {
            foreach (GameObject block in _blocks) Object.DestroyImmediate(block);
            _blocks.Clear();
        }

        /// <summary>Throws one and follows it for a while, or until it lies still.</summary>
        static List<Projectile> Throw(Vector3 from, Vector3 along, WeaponStats stats, float seconds, List<ProjectileEvent> events = null)
        {
            var system = new ProjectileSystem { VisualOnly = true };
            if (events != null) system.Happened += events.Add;
            system.Spawn(Place + from, along.normalized, stats, "frag", 1f);
            var path = new List<Projectile>();
            for (int tick = 1; tick < seconds / SimConstants.TickDelta && system.Live.Count > 0; tick++)
            {
                system.Step(tick, SimConstants.TickDelta);
                if (system.Live.Count > 0) path.Add(system.Live[0]);
            }
            return path;
        }

        [Test]
        public void Thrown_ItHopsLowerEachTime_RollsALittle_AndLiesStill()
        {
            Block(new Vector3(20f, -0.5f, 0f), new Vector3(80f, 1f, 20f));
            var events = new List<ProjectileEvent>();
            List<Projectile> path = Throw(new Vector3(0f, 1.6f, 0f), new Vector3(1f, 0.35f, 0f), Frag(), 3.4f, events);

            Projectile last = path[path.Count - 1];
            Assert.That(last.Resting, Is.True, "at rest before its fuse runs out");
            Assert.That(last.Position.y - Place.y, Is.EqualTo(0.1f).Within(0.02f), "on the floor");
            Assert.That(events.Count, Is.InRange(2, 5), "bounces that can be heard");
            for (int i = 1; i < events.Count; i++) Assert.That(events[i].Knock, Is.LessThan(events[i - 1].Knock), "each softer than the one before");

            float landed = 0f, stopped = last.Position.x - Place.x;
            foreach (Projectile p in path)
            {
                Assert.That(p.Position.y - Place.y, Is.GreaterThan(0.095f), "never through the floor");
                if (landed <= 0f && p.SinceTouch <= 0f) landed = p.Position.x - Place.x;
            }
            Assert.That(stopped - landed, Is.InRange(2f, 9f), "it carries on past where it lands, but not far");
        }

        [Test]
        public void ItComesBackOffAWall_AndTheDrawnLineSaysWhere()
        {
            Block(new Vector3(20f, -0.5f, 0f), new Vector3(80f, 1f, 20f));
            Block(new Vector3(9f, 2f, 0f), new Vector3(1f, 6f, 20f));
            WeaponStats stats = Frag();
            Vector3 from = new Vector3(0f, 1.6f, 0f), along = new Vector3(1f, 0.15f, 0.1f).normalized;
            List<Projectile> path = Throw(from, along, stats, 3.45f);
            Projectile last = path[path.Count - 1];
            Assert.That(last.Resting, Is.True);
            Assert.That(last.Position.x - Place.x, Is.InRange(3f, 8f), "on the near side of the wall");

            var drawn = new Vector3[512];
            int count = ProjectileSystem.Predict(Place + from, along, stats, drawn, out Vector3 end, out Vector3 normal, out int landed);
            Assert.That(Vector3.Distance(end, last.Position), Is.LessThan(0.01f));
            Assert.That(normal.y, Is.GreaterThan(0.99f));
            Assert.That(landed, Is.InRange(1, count - 1));
            Assert.That(drawn[landed].y - Place.y, Is.LessThan(0.4f), "the landing is on the floor, not where it met the wall");
        }

        [Test]
        public void OnASlope_ItRollsDown()
        {
            Block(Vector3.zero, new Vector3(40f, 1f, 20f), -20f);
            List<Projectile> path = Throw(new Vector3(0f, 1.2f, 0f), Vector3.right, new WeaponStats
            {
                ballistics = BallisticsType.Projectile, projectileSpeed = 0.5f, projectileGravity = 14f, projectileRadius = 0.1f, projectileLifetime = 6f,
                bounces = 12, bounceSpeedKept = 0.4f, explosionRadius = 5f, fuseTime = 3.5f,
            }, 2f);
            Projectile last = path[path.Count - 1];
            Assert.That(last.Resting, Is.False);
            Assert.That(last.Position.x - Place.x, Is.GreaterThan(0.8f));
            Assert.That(last.Velocity.magnitude, Is.LessThan(8f));
        }
    }
}
