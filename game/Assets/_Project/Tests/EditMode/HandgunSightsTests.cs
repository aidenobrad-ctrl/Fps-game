using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;
using Recoil.Client.Weapons;

namespace Recoil.Tests
{
    /// <summary>The dots on a handgun's sights. (That each gun has sights to put them on: ModelTests.)</summary>
    public class HandgunSightsTests
    {
        [Test]
        public void TheDots_AreLevel_TheFrontOneCentred_TheRearOnesEitherSide_ProudOfTheFacesTheyAreOn()
        {
            var rear = new List<Vector3> { Vector3.zero };
            HandgunSights.Rear(new Vector3(0f, 0.0235f, -0.0555f), rear);
            Vector3 front = HandgunSights.Front(new Vector3(0f, 0.0235f, 0.124f));
            Assert.That(rear.Count, Is.EqualTo(2));
            Assert.That(rear[0].x, Is.EqualTo(-rear[1].x).Within(1e-6f), "either side, alike");
            Assert.That(Mathf.Abs(rear[0].x), Is.GreaterThan(HandgunSights.DotSize), "clear of the notch");
            foreach (Vector3 dot in rear)
            {
                Assert.That(dot.y, Is.EqualTo(front.y).Within(1e-6f), "level");
                Assert.That(dot.z, Is.LessThan(-0.0555f), "on the face turned to the eye");
            }
            Assert.That(front.x, Is.EqualTo(0f));
            Assert.That(front.z, Is.LessThan(0.124f));
        }
    }
}
