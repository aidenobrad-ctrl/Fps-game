using NUnit.Framework;
using UnityEngine;
using Recoil.Client.Settings;
using Recoil.Client.Visuals;

namespace Recoil.Tests
{
    /// <summary>The scope's lens and reticles: clear where you look, black outside, centred on the aim.</summary>
    public class ScopePainterTests
    {
        const int Size = 256;
        static readonly Color Ink = SightLook.Ink(ReticleInk.Black), Glow = SightLook.Glow(GlowColour.Red);

        static Color32 At(Color32[] pixels, int x, int y) => pixels[y * Size + x];

        [Test]
        public void TheLens_IsClearInTheMiddle_AndBlackAtTheRimAndOutside()
        {
            Color32[] lens = ScopePainter.PaintLens(Size);
            Assert.That(At(lens, Size / 2, Size / 2).a, Is.LessThan(20), "clear to look through");
            Assert.That(At(lens, Size / 2 + Size / 4, Size / 2).a, Is.LessThan(40), "and halfway out");
            Assert.That(At(lens, 0, 0).a, Is.EqualTo(255), "black in the corners");
            Assert.That(At(lens, Size / 2, 1).a, Is.EqualTo(255), "and at the rim");
            Color32 corner = At(lens, 0, 0);
            Assert.That(corner.r + corner.g + corner.b, Is.EqualTo(0));
        }

        [TestCase(ScopeReticle.Duplex)]
        [TestCase(ScopeReticle.MilDot)]
        [TestCase(ScopeReticle.FineCross)]
        [TestCase(ScopeReticle.Chevron)]
        [TestCase(ScopeReticle.Ring)]
        public void EachReticle_MarksTheCentre_IsSymmetric_AndLeavesTheViewClear(ScopeReticle style)
        {
            Color32[] reticle = ScopePainter.PaintReticle(Size, style, Ink, Glow);
            int c = Size / 2;
            // Something is drawn at the aim: the lit dot, the lines' crossing, or the chevron's tip just under it.
            int marked = 0;
            for (int y = c - 3; y <= c + 2; y++)
                for (int x = c - 2; x <= c + 1; x++)
                    if (At(reticle, x, y).a > 128) marked++;
            Assert.That(marked, Is.GreaterThan(0), "the centre is marked");

            // Mirror images left to right, so the centre really is the middle.
            for (int y = 0; y < Size; y += 3)
                for (int x = 0; x < Size / 2; x += 3)
                    Assert.That(At(reticle, x, y).a, Is.EqualTo(At(reticle, Size - 1 - x, y).a).Within(2), $"{style} at ({x}, {y})");

            // A diagonal look across the view is clear: nothing drawn there to get in the way.
            for (float r = 0.3f; r < 0.85f; r += 0.05f)
            {
                int d = Mathf.RoundToInt(r * c / 1.4142f);
                Assert.That(At(reticle, c + d, c + d).a, Is.EqualTo(0), $"{style} clear at {r:0.00} of the way out");
            }
            // Nothing at all beyond the rim.
            Assert.That(At(reticle, 0, 0).a, Is.EqualTo(0));
        }

        [Test]
        public void TheLitPart_IsTheGlowColour_AndThePosts_TheInk()
        {
            Color green = SightLook.Glow(GlowColour.Green), white = SightLook.Ink(ReticleInk.White);
            Color32[] reticle = ScopePainter.PaintReticle(Size, ScopeReticle.Duplex, white, green);
            Color32 centre = At(reticle, Size / 2, Size / 2);
            Assert.That(centre.g, Is.GreaterThan(200)); Assert.That(centre.r, Is.LessThan(120));
            Color32 post = At(reticle, Size / 2, Size / 2 + (int)(0.6f * Size / 2));
            Assert.That(post.a, Is.EqualTo(255), "a post, solid");
            Assert.That(post.r, Is.GreaterThan(220)); Assert.That(post.b, Is.GreaterThan(220));
        }
    }
}
