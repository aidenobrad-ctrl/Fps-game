using System;
using System.Collections.Generic;
using System.IO;
using NUnit.Framework;
using UnityEngine;
using Recoil.Client.Visuals;

namespace Recoil.Tests
{
    /// <summary>
    /// The chest's shape, measured from the soldier model, and what it says about where the
    /// first-person camera can be: clear of the chest standing, inside the vest in the old
    /// crouch (the bug: all you saw was armour), clear in the new one.
    /// </summary>
    public class BodyProfileTests
    {
        // Eyes 1.62 m up standing and 0.98 m crouched (MovementConfig), the body 8 cm behind the eye.
        const float Stand = 1.62f, Crouch = 0.98f, Behind = 0.08f, Clearance = 0.08f, Share = 0.62f;

        static BodyProfile Chest() => Part("Torso");

        static BodyProfile Part(string bone)
        {
            string root = Environment.GetEnvironmentVariable("RECOIL_PROJECT") ?? "";
            foreach (string candidate in new[] { Path.Combine(root, "Assets/_Project/Resources/Models/Soldier.bytes"), "Assets/_Project/Resources/Models/Soldier.bytes" })
            {
                if (!File.Exists(candidate)) continue;
                Dictionary<string, BodyProfile> profiles = BodyProfile.Measure(ModelFile.ParseSet(File.ReadAllBytes(candidate)));
                Assert.That(profiles.ContainsKey(bone), "the soldier's " + bone + " moves part of it");
                return profiles[bone];
            }
            Assert.Fail("Resources/Models/Soldier.bytes was not found.");
            return null;
        }

        [Test]
        public void TheChest_IsMeasured_FromTheBeltToTheNeck_WithTheVestInFront()
        {
            BodyProfile chest = Chest();
            TestContext.WriteLine($"torso from {chest.Bottom:0.000} to {chest.Top:0.000} m; front at 1.25 m {chest.FrontBetween(1.24f, 1.26f):0.000}");
            Assert.That(chest.Bottom, Is.InRange(0.9f, 1.1f));
            Assert.That(chest.Top, Is.InRange(1.45f, 1.6f));
            Assert.That(chest.FrontBetween(1.2f, 1.3f), Is.InRange(0.15f, 0.35f), "chest and vest");
            Assert.That(float.IsNegativeInfinity(chest.FrontBetween(3f, 4f)), Is.True, "nothing above the body");
        }

        [Test]
        public void Standing_TheCameraIsAlreadyClear_OfTheChest()
        {
            // The eye at 1.62 m, the body 8 cm behind it: above the chest, nothing to move.
            Assert.That(Chest().ShortBy(new Vector3(0f, Stand, Behind), Clearance), Is.EqualTo(0f));
        }

        [Test]
        public void Crouched_TheOldPose_PutTheCameraInsideTheVest_AndTheNewOneClearsIt()
        {
            BodyProfile chest = Chest();

            // The old pose: the hips dropped 62% of the eye's 0.64 m, so the eye sat at
            // 1.38 m in the body's rest pose, well inside the chest.
            float oldDrop = (Stand - Crouch) * Share;
            var oldEye = new Vector3(0f, Crouch + oldDrop, Behind);
            float oldShort = chest.ShortBy(oldEye, Clearance);
            TestContext.WriteLine($"old crouch: eye at {oldEye.y:0.000} m in the rest pose, {oldShort:0.000} m short of clear");
            Assert.That(chest.FrontBetween(oldEye.y, oldEye.y), Is.GreaterThan(oldEye.z), "the camera was inside the vest");

            // The new: the hips drop as far as the eye (as far as the legs let them).
            float drop = Mathf.Clamp((Stand - Crouch) / Share, 0f, 0.9f) * Share;
            var eye = new Vector3(0f, Crouch + drop, Behind);
            float back = chest.ShortBy(eye, Clearance);
            TestContext.WriteLine($"new crouch: eye at {eye.y:0.000} m, moved back {back:0.000} m");
            Assert.That(back, Is.LessThan(oldShort), "less to make up");
            Assert.That(back, Is.LessThan(0.15f), "the body stays close under you");

            // Moved back by what it is short, it is clear, in either pose.
            Assert.That(chest.ShortBy(eye + Vector3.forward * back, Clearance), Is.EqualTo(0f).Within(1e-5f));
            Assert.That(chest.ShortBy(oldEye + Vector3.forward * oldShort, Clearance), Is.EqualTo(0f).Within(1e-5f));
            Assert.That(chest.FrontBetween(eye.y - Clearance, eye.y + Clearance), Is.LessThanOrEqualTo(eye.z + back - Clearance + 1e-5f));
        }

        [Test]
        public void ALandingWhileCrouched_DipsTheCameraIntoTheChest_AndMovingBackClearsIt()
        {
            BodyProfile chest = Chest();
            // Crouched, the camera dipped by a hard landing (FirstPersonCamera: up to 0.3 m).
            float drop = Mathf.Clamp((Stand - Crouch) / Share, 0f, 0.9f) * Share;
            var camera = new Vector3(0f, Crouch - 0.3f + drop, Behind);
            float back = chest.ShortBy(camera, Clearance);
            TestContext.WriteLine($"landing while crouched: camera at {camera.y:0.000} m in the rest pose, moved back {back:0.000} m");
            Assert.That(back, Is.GreaterThan(0.1f), "the dip alone would put it in the vest");
            Assert.That(chest.ShortBy(camera + Vector3.forward * back, Clearance), Is.EqualTo(0f).Within(1e-5f));
        }

        [Test]
        public void TheHips_AreMeasuredToo_AndSitWellBelowACrouchedEye()
        {
            BodyProfile hips = Part("Pelvis");
            TestContext.WriteLine($"hips from {hips.Bottom:0.000} to {hips.Top:0.000} m");
            Assert.That(hips.Top, Is.LessThan(Chest().Top));
            float drop = Mathf.Clamp((Stand - Crouch) / Share, 0f, 0.9f) * Share;
            Assert.That(hips.ShortBy(new Vector3(0f, Crouch + drop, Behind), Clearance), Is.EqualTo(0f));
        }

        [Test]
        public void OffToTheSide_OrBelowTheChest_NothingToMove()
        {
            BodyProfile chest = Chest();
            Assert.That(chest.ShortBy(new Vector3(0.5f, 1.25f, 0f), Clearance), Is.EqualTo(0f));
            Assert.That(chest.ShortBy(new Vector3(0f, 0.5f, 0f), Clearance), Is.EqualTo(0f));
            Assert.That(chest.ShortBy(new Vector3(0f, 1.25f, 0.6f), Clearance), Is.EqualTo(0f), "well in front");
        }
    }
}
