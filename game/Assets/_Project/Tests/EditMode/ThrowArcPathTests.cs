using NUnit.Framework;
using UnityEngine;
using Recoil.Client.Player;

namespace Recoil.Tests
{
    /// <summary>How the predicted throw is laid out for drawing: from a little in front of the eye to where it ends, evenly.</summary>
    public class ThrowArcPathTests
    {
        static Vector3[] Straight(int count, float step)
        {
            var path = new Vector3[count];
            for (int i = 0; i < count; i++) path[i] = new Vector3(0f, 0f, i * step);
            return path;
        }

        [Test]
        public void ItStartsAtTheSkipDistance_EndsWhereTheThrowEnds_AndIsEvenlySpaced()
        {
            Vector3[] path = Straight(21, 0.5f);        // 0 to 10 m ahead
            var end = new Vector3(0f, 0f, 10.2f);         // takes the place of the last point
            var into = new Vector3[256];
            int n = ThrowArcPath.Even(path, path.Length, end, Vector3.zero, 0.7f, 0.25f, into, out float length);

            Assert.That(length, Is.EqualTo(9.5f).Within(1e-4f));
            Assert.That(into[0].z, Is.EqualTo(0.7f).Within(1e-4f), "starts where the path is 0.7 m from the eye");
            Assert.That(into[n - 1], Is.EqualTo(end));
            Assert.That(n, Is.EqualTo(39), "9.5 m in 0.25 m steps");
            for (int i = 1; i < n; i++)
                Assert.That(Vector3.Distance(into[i - 1], into[i]), Is.EqualTo(length / (n - 1)).Within(1e-3f), $"gap {i}");
        }

        [Test]
        public void ARoundTheCornerPath_StaysOnThePath()
        {
            // Out 4 m, then back 3 m off a wall, at a slant.
            var path = new[] { Vector3.zero, new Vector3(0f, 0f, 2f), new Vector3(0f, 0f, 4f), new Vector3(1f, 0f, 3f), new Vector3(2f, 0f, 2f) };
            var into = new Vector3[64];
            int n = ThrowArcPath.Even(path, path.Length, path[4], Vector3.zero, 0.5f, 0.3f, into, out float length);
            Assert.That(length, Is.EqualTo(3.5f + 2f * Mathf.Sqrt(2f)).Within(1e-4f));
            for (int i = 0; i < n; i++)
            {
                Vector3 p = into[i];
                bool outward = Mathf.Abs(p.x) < 1e-4f && p.z >= 0.5f - 1e-4f && p.z <= 4f + 1e-4f;
                bool back = Mathf.Abs(p.x + p.z - 4f) < 1e-3f && p.x >= -1e-4f && p.x <= 2f + 1e-4f;
                Assert.That(outward || back, Is.True, $"point {i} at {p} is on the path");
            }
        }

        [Test]
        public void FromTheHand_ItStartsOffsetAndEasesIntoTheTruePath()
        {
            Vector3[] path = Straight(21, 0.5f);
            var into = new Vector3[256];
            var hand = new Vector3(0.2f, -0.2f, 0f);
            int n = ThrowArcPath.Even(path, path.Length, path[20], Vector3.zero, 0.7f, 0.25f, into, out float length, hand, 4f);
            Assert.That(into[0], Is.EqualTo(new Vector3(0.2f, -0.2f, 0.7f)), "from the hand");
            Assert.That(into[n - 1], Is.EqualTo(path[20]), "ends exactly where the throw does");
            for (int i = 0; i < n; i++)
            {
                float along = into[i].z - 0.7f;
                if (along >= 4f) Assert.That(into[i].x, Is.EqualTo(0f).Within(1e-5f), $"on the true path after the ease, at {along:0.00} m");
                if (i > 0) Assert.That(into[i].x, Is.LessThanOrEqualTo(into[i - 1].x + 1e-6f), "easing steadily in");
            }

            // A short throw: still ends where it lands.
            int m = ThrowArcPath.Even(path, 6, path[5], Vector3.zero, 0.7f, 0.25f, into, out _, hand, 4f);
            Assert.That(into[m - 1], Is.EqualTo(path[5]));
        }

        [Test]
        public void ItCapsThePoints_AndDrawsNothingTooClose()
        {
            Vector3[] path = Straight(200, 0.5f);       // 100 m
            var few = new Vector3[16];
            int n = ThrowArcPath.Even(path, path.Length, path[199], Vector3.zero, 0.7f, 0.2f, few, out _);
            Assert.That(n, Is.EqualTo(16));
            Assert.That(few[15], Is.EqualTo(path[199]));

            Vector3[] close = Straight(3, 0.2f);         // all within 0.4 m of the eye
            Assert.That(ThrowArcPath.Even(close, close.Length, close[2], Vector3.zero, 0.7f, 0.2f, few, out float length), Is.EqualTo(0));
            Assert.That(length, Is.EqualTo(0f));
        }
    }
}
