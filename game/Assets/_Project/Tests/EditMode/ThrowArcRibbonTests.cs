using NUnit.Framework;
using UnityEngine;
using Recoil.Client.Player;

namespace Recoil.Tests
{
    /// <summary>The throw arc's line: exactly as thick on screen all along, facing the eye, never twisted.</summary>
    public class ThrowArcRibbonTests
    {
        const float WidthPerMetre = 0.016f;

        /// <summary>A throw from beside the eye, up and over and down 15 m away, then back off a wall.</summary>
        static Vector3[] Arc(out int count)
        {
            var points = new Vector3[200];
            count = 0;
            for (int i = 0; i <= 150; i++)
            {
                float t = i / 150f;
                points[count++] = new Vector3(0.14f * (1f - t), -0.07f + 4f * t * (1f - t) * 2.5f, 0.35f + 15f * t);
            }
            for (int i = 1; i <= 30; i++) points[count++] = new Vector3(0.1f * i, 0.05f, 15.35f - 0.1f * i);
            return points;
        }

        [Test]
        public void TheLine_IsTheSameThicknessOnScreen_EverywhereAlongIt()
        {
            Vector3[] points = Arc(out int count);
            var vertices = new Vector3[count * 2];
            var uvs = new Vector2[count * 2];
            var alpha = new float[count * 2];
            ThrowArcRibbon.Build(points, count, Vector3.zero, WidthPerMetre, 0f, vertices, uvs, alpha);

            for (int i = 0; i < count; i++)
            {
                Vector3 across = vertices[2 * i + 1] - vertices[2 * i];
                Vector3 toPoint = points[i];
                // Its width as an angle from the eye: the same at the hand, at the top and where it lands.
                Assert.That(across.magnitude / toPoint.magnitude, Is.EqualTo(WidthPerMetre).Within(1e-5f), $"point {i}");
                // Square to the line of sight, so all of that width shows.
                Assert.That(Mathf.Abs(Vector3.Dot(across.normalized, toPoint.normalized)), Is.LessThan(1e-4f), $"point {i} faces the eye");
                Assert.That(Vector3.Distance((vertices[2 * i] + vertices[2 * i + 1]) * 0.5f, points[i]), Is.LessThan(1e-5f), "centred on the line");
                Assert.That(alpha[2 * i], Is.EqualTo(1f), "no fading asked for");
                if (i > 0)
                {
                    Vector3 before = vertices[2 * i - 1] - vertices[2 * i - 2];
                    Assert.That(Vector3.Dot(across, before), Is.GreaterThan(0f), $"not twisted at point {i}");
                    Assert.That(uvs[2 * i].x, Is.GreaterThan(uvs[2 * i - 2].x), "along it, u rises");
                }
            }
            Assert.That(uvs[0].x, Is.EqualTo(0f));
            Assert.That(uvs[2 * count - 1].x, Is.EqualTo(1f).Within(1e-5f));
        }

        [Test]
        public void SeenEndOn_ItDoesNotFlipOrVanish_AndItFadesInAtTheStart()
        {
            // Straight away from the eye, then up: the first stretch is seen exactly end on.
            var points = new[] { new Vector3(0f, 0f, 1f), new Vector3(0f, 0f, 2f), new Vector3(0f, 0f, 3f), new Vector3(0f, 1f, 4f), new Vector3(0f, 2f, 5f) };
            var vertices = new Vector3[10];
            var uvs = new Vector2[10];
            var alpha = new float[10];
            ThrowArcRibbon.Build(points, points.Length, Vector3.zero, WidthPerMetre, 2f, vertices, uvs, alpha);
            for (int i = 0; i < points.Length; i++)
            {
                float width = (vertices[2 * i + 1] - vertices[2 * i]).magnitude;
                Assert.That(width, Is.EqualTo(WidthPerMetre * points[i].magnitude).Within(1e-5f), $"point {i} keeps its width");
            }
            Assert.That(alpha[0], Is.EqualTo(0f), "fades in from nothing");
            Assert.That(alpha[2], Is.EqualTo(0.5f).Within(1e-5f), "halfway in after 1 of 2 m");
            Assert.That(alpha[8], Is.EqualTo(1f));
        }

        [Test]
        public void TheTriangles_RunTheStrip()
        {
            int[] triangles = ThrowArcRibbon.Triangles(4);
            Assert.That(triangles, Is.EqualTo(new[] { 0, 1, 2, 1, 3, 2, 2, 3, 4, 3, 5, 4, 4, 5, 6, 5, 7, 6 }));
            Assert.That(ThrowArcRibbon.Triangles(1), Is.Empty);
        }
    }
}
