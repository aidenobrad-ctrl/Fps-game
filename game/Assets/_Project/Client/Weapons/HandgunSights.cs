using System.Collections.Generic;
using UnityEngine;

namespace Recoil.Client.Weapons
{
    /// <summary>
    /// A handgun's iron sights, made to be seen: a rear notch between two blocks and a front
    /// post, each with a glowing dot (<see cref="Recoil.Client.Settings.SightDots"/>), all a
    /// little taller than the model's own small sights and standing on them. The eye line runs
    /// through the three dots, so with the front dot between the rear two, level with them,
    /// the shot goes where the front dot is. Each handgun's sights are where its model has
    /// them (measured from Guns.bytes); one not listed gets them where its eye line and
    /// muzzle say. Plain geometry, so it can be checked outside Unity.
    /// </summary>
    public static class HandgunSights
    {
        /// <summary>Where a handgun's sights stand, in its model's frame (metres; +z to the muzzle).</summary>
        public struct Seat
        {
            public float RearZ, RearBase, FrontZ, FrontBase;
            /// <summary>The top of the model's own sights.</summary>
            public float Top;

            public Seat(float rearZ, float rearBase, float frontZ, float frontBase, float top)
            {
                RearZ = rearZ; RearBase = rearBase; FrontZ = frontZ; FrontBase = frontBase; Top = top;
            }
        }

        public enum Part : byte { RearBlock, RearDot, FrontPost, FrontDot }

        /// <summary>One box of the sights, in the model's frame.</summary>
        public struct Piece
        {
            public Part Part;
            public Vector3 Centre, Size;
        }

        // The model's sights, measured from its mesh: the rear sight's middle and the slide under it, the same for the front, and their top.
        static readonly Dictionary<string, Seat> Seats = new Dictionary<string, Seat>
        {
            { "pistol_m17", new Seat(-0.052f, 0.0175f, 0.130f, 0.0175f, 0.0235f) },
            { "pistol_m1911", new Seat(-0.058f, 0.0151f, 0.137f, 0.0148f, 0.0208f) },
            { "pistol_357", new Seat(-0.031f, 0.0260f, 0.1536f, 0.0165f, 0.0310f) },
            { "pistol_93r", new Seat(-0.060f, 0.0167f, 0.142f, 0.0140f, 0.0200f) },
            { "pistol_deagle", new Seat(-0.060f, 0.0347f, 0.1638f, 0.0340f, 0.0390f) },
            { "pistol_skorpion", new Seat(-0.052f, 0.0250f, 0.120f, 0.0307f, 0.0320f) },
        };

        /// <summary>How far the new sights stand above the model's own.</summary>
        public const float Rise = 0.0025f;
        public const float Notch = 0.0046f, Block = 0.0055f, RearDepth = 0.007f;
        public const float Post = 0.004f, FrontDepth = 0.006f;
        /// <summary>The dots: this wide, their middles this far under the sights' top, standing proud of the faces turned to the eye.</summary>
        public const float DotSize = 0.0032f, DotDrop = 0.0025f, DotProud = 0.0003f, DotDepth = 0.0008f;

        /// <summary>Where this handgun's sights are: measured for the ones known, worked out from its eye line and muzzle for any other.</summary>
        public static Seat SeatFor(string weaponId, Vector3 eye, Vector3 muzzle)
        {
            if (weaponId != null && Seats.TryGetValue(weaponId, out Seat seat)) return seat;
            float slide = eye.y - 0.006f;
            return new Seat(eye.z + 0.29f, slide, muzzle.z - 0.015f, slide, eye.y);
        }

        /// <summary>Whether this handgun's sights were measured from its model.</summary>
        public static bool Known(string weaponId) => weaponId != null && Seats.ContainsKey(weaponId);

        /// <summary>
        /// Lays the sights out for <paramref name="seat"/> into <paramref name="into"/>, and
        /// returns the height of the eye line through their dots.
        /// </summary>
        public static float Layout(in Seat seat, List<Piece> into)
        {
            float top = seat.Top + Rise;
            float dot = top - DotDrop;
            into.Clear();
            for (int side = -1; side <= 1; side += 2)
            {
                float x = side * (Notch + Block) * 0.5f;
                into.Add(new Piece { Part = Part.RearBlock, Centre = new Vector3(x, (seat.RearBase + top) * 0.5f, seat.RearZ), Size = new Vector3(Block, top - seat.RearBase, RearDepth) });
                into.Add(new Piece { Part = Part.RearDot, Centre = new Vector3(x, dot, seat.RearZ - RearDepth * 0.5f - DotProud), Size = new Vector3(DotSize, DotSize, DotDepth) });
            }
            into.Add(new Piece { Part = Part.FrontPost, Centre = new Vector3(0f, (seat.FrontBase + top) * 0.5f, seat.FrontZ), Size = new Vector3(Post, top - seat.FrontBase, FrontDepth) });
            into.Add(new Piece { Part = Part.FrontDot, Centre = new Vector3(0f, dot, seat.FrontZ - FrontDepth * 0.5f - DotProud), Size = new Vector3(DotSize, DotSize, DotDepth) });
            return dot;
        }
    }
}
