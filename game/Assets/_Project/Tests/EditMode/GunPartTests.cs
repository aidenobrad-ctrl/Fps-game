using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;
using Recoil.Client.Visuals;
using Recoil.Client.Weapons;

namespace Recoil.Tests
{
    /// <summary>How the parts of a gun move over it.</summary>
    public class GunPartTests
    {
        static ModelPoint Point(string name, Vector3 position, Vector3 direction) => new ModelPoint { Name = name, Position = position, Direction = direction };

        [Test]
        public void APart_SaysHowItMoves_InItsNamedPoints()
        {
            PartMotion motion = PartMotion.Of(new List<ModelPoint>
            {
                Point("Travel", new Vector3(0f, 0f, -0.045f), new Vector3(0f, 0f, 1f)),
                Point("Pivot", new Vector3(0f, -0.0057f, 0f), new Vector3(60f, 0f, 0f)),
                Point("On Crane", Vector3.zero, Vector3.zero),
            });
            Assert.That(motion.Travel.z, Is.EqualTo(-0.045f));
            Assert.That(motion.Pivot.y, Is.EqualTo(-0.0057f));
            Assert.That(motion.Degrees, Is.EqualTo(60f));
            Assert.That(motion.On, Is.EqualTo("Crane"));

            PartMotion still = PartMotion.Of(new List<ModelPoint>());
            still.At(1f, 1f, out Vector3 position, out _);
            Assert.That(position.magnitude, Is.EqualTo(0f), "a part that says nothing stays where it is");
            Assert.That(still.On, Is.Null);
        }

        [Test]
        public void ItTurnsAboutItsPivot_AndIsAtRestAtZero()
        {
            // The barrels of a double, hinged under their back end: broken open, the muzzles drop.
            var motion = new PartMotion { Axis = new Vector3(1f, 0f, 0f), Pivot = new Vector3(0f, -0.024f, 0.076f), Degrees = 44f };
            motion.At(0f, 0f, out Vector3 position, out Quaternion rotation);
            Assert.That(position.magnitude, Is.EqualTo(0f).Within(1e-6f));
            Assert.That(Quaternion.Angle(rotation, Quaternion.identity), Is.EqualTo(0f).Within(1e-3f));

            motion.At(1f, 0f, out position, out rotation);
            Vector3 hinge = rotation * motion.Pivot + position, muzzle = rotation * new Vector3(0f, 0f, 0.3f) + position, breech = rotation * new Vector3(0f, 0f, 0.0f) + position;
            Assert.That((hinge - motion.Pivot).magnitude, Is.LessThan(1e-5f), "the hinge stays put");
            Assert.That(muzzle.y, Is.LessThan(-0.1f), "the muzzles drop");
            Assert.That(breech.y, Is.GreaterThan(0.03f), "and the breech comes up");
        }

        [Test]
        public void ASlide_IsAllTheWayBack_AndHomeAgain_BeforeTheNextShot()
        {
            Assert.That(GunAction.Thrown(0f), Is.EqualTo(0f).Within(1e-4f));
            Assert.That(GunAction.Thrown(GunAction.Back), Is.EqualTo(1f).Within(0.01f));
            Assert.That(GunAction.Thrown(GunAction.Back + GunAction.Forward), Is.EqualTo(0f));
            Assert.That(GunAction.Back + GunAction.Forward, Is.LessThan(60f / 1100f), "the 93R fires 1100 rounds a minute");
            Assert.That(GunAction.LockedBack(1f), Is.InRange(0.7f, 1f), "it stays back on an empty magazine");
        }

        [Test]
        public void APump_IsWorkedAfterTheShot_AndHomeBeforeTheNext()
        {
            Assert.That(GunAction.Pumped(0.1f), Is.EqualTo(0f), "not while the gun is still kicking");
            Assert.That(GunAction.Pumped(GunAction.PumpWait + GunAction.PumpBack), Is.EqualTo(1f).Within(0.01f));
            Assert.That(GunAction.Pumped(60f / 75f), Is.EqualTo(0f), "75 shots a minute");
        }
    }
}
