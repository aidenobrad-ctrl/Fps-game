using System.Collections.Generic;
using NUnit.Framework;
using UnityEngine;
using Recoil.Client.Weapons;

namespace Recoil.Tests
{
    /// <summary>The handgun sights: three dots level on the eye line, the front one between the rear two.</summary>
    public class HandgunSightsTests
    {
        static readonly string[] Handguns = { "pistol_m17", "pistol_m1911", "pistol_357", "pistol_93r", "pistol_deagle", "pistol_skorpion" };

        static List<HandgunSights.Piece> Lay(HandgunSights.Seat seat, out float eyeLine)
        {
            var pieces = new List<HandgunSights.Piece>();
            eyeLine = HandgunSights.Layout(seat, pieces);
            return pieces;
        }

        [Test]
        public void EveryHandgun_HasItsSightsMeasured()
        {
            foreach (string id in Handguns) Assert.That(HandgunSights.Known(id), id);
        }

        [Test]
        public void TheDots_AreLevelOnTheEyeLine_TheFrontOneCentred_TheRearOnesEitherSide()
        {
            foreach (string id in Handguns)
            {
                HandgunSights.Seat seat = HandgunSights.SeatFor(id, Vector3.zero, Vector3.zero);
                List<HandgunSights.Piece> pieces = Lay(seat, out float eyeLine);
                var rear = pieces.FindAll(p => p.Part == HandgunSights.Part.RearDot);
                var front = pieces.Find(p => p.Part == HandgunSights.Part.FrontDot);
                Assert.That(rear.Count, Is.EqualTo(2), id);
                Assert.That(front.Centre.x, Is.EqualTo(0f), id + ": the front dot is on the bore's line");
                Assert.That(front.Centre.y, Is.EqualTo(eyeLine).Within(1e-6f), id + ": the eye looks through the front dot");
                foreach (var dot in rear) Assert.That(dot.Centre.y, Is.EqualTo(eyeLine).Within(1e-6f), id + ": level with the rear dots");
                Assert.That(rear[0].Centre.x, Is.EqualTo(-rear[1].Centre.x).Within(1e-6f), id + ": the rear dots either side, alike");
                Assert.That(front.Centre.z, Is.GreaterThan(rear[0].Centre.z), id + ": front in front");
                Assert.That(eyeLine, Is.EqualTo(seat.Top).Within(1e-6f), id + ": the eye line stays where the model's own sights put it, so the gun aims where it did");
            }
        }

        [Test]
        public void TheNotch_IsWiderThanThePost_SoLightShowsEitherSide_AndTheSightsStandOnTheGun()
        {
            Assert.That(HandgunSights.Notch, Is.GreaterThan(HandgunSights.Post));
            foreach (string id in Handguns)
            {
                HandgunSights.Seat seat = HandgunSights.SeatFor(id, Vector3.zero, Vector3.zero);
                foreach (HandgunSights.Piece piece in Lay(seat, out _))
                {
                    float bottom = piece.Centre.y - piece.Size.y * 0.5f, top = piece.Centre.y + piece.Size.y * 0.5f;
                    if (piece.Part == HandgunSights.Part.RearBlock)
                    {
                        Assert.That(bottom, Is.EqualTo(seat.RearBase).Within(1e-6f), id);
                        // The blocks leave the notch between them.
                        Assert.That(Mathf.Abs(piece.Centre.x) - piece.Size.x * 0.5f, Is.EqualTo(HandgunSights.Notch * 0.5f).Within(1e-6f), id);
                    }
                    if (piece.Part == HandgunSights.Part.FrontPost) Assert.That(bottom, Is.EqualTo(seat.FrontBase).Within(1e-6f), id);
                    if (piece.Part == HandgunSights.Part.RearBlock || piece.Part == HandgunSights.Part.FrontPost)
                        Assert.That(top, Is.EqualTo(seat.Top + HandgunSights.Rise).Within(1e-6f), id);
                }
            }
        }

        [Test]
        public void AHandgunNotMeasured_GetsSightsFromItsEyeLineAndMuzzle()
        {
            HandgunSights.Seat seat = HandgunSights.SeatFor("pistol_new", new Vector3(0f, 0.025f, -0.34f), new Vector3(0f, 0f, 0.15f));
            Assert.That(HandgunSights.Known("pistol_new"), Is.False);
            Assert.That(seat.FrontZ, Is.GreaterThan(seat.RearZ));
            Assert.That(seat.Top, Is.EqualTo(0.025f));
            Lay(seat, out float eyeLine);
            Assert.That(eyeLine, Is.EqualTo(0.025f).Within(1e-6f), "on its eye line");
        }
    }
}
