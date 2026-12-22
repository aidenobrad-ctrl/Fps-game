using System.Collections.Generic;
using UnityEngine;

namespace Recoil.Client.Weapons
{
    /// <summary>
    /// The glowing dots on a handgun's sights (<see cref="Recoil.Client.Settings.SightDots"/>).
    /// The guns' own sights are modelled to be seen past: a wide notch and a post, both tall,
    /// with plain upright faces turned to the eye (clear_sights in art/blender/sidearms.py).
    /// The points "Rear Sight" and "Front Sight" on a gun's parts say where its dots go: in the
    /// middle of each face, at the height of the eye line. With the front dot between the rear
    /// two, level with them, the shot goes where the front dot is. Plain geometry, so it can be
    /// checked outside Unity.
    /// </summary>
    public static class HandgunSights
    {
        public const string RearPoint = "Rear Sight", FrontPoint = "Front Sight";

        /// <summary>The dots: this wide, standing this proud of the faces they are on, and how thick.</summary>
        public const float DotSize = 0.0032f, DotProud = 0.0003f, DotDepth = 0.0008f;
        /// <summary>How far each rear dot is from the middle of the notch.</summary>
        public const float RearSpread = 0.0051f;

        /// <summary>The middles of the rear sight's two dots, for its "Rear Sight" point.</summary>
        public static void Rear(Vector3 point, List<Vector3> into)
        {
            into.Clear();
            into.Add(new Vector3(point.x - RearSpread, point.y, point.z - DotProud));
            into.Add(new Vector3(point.x + RearSpread, point.y, point.z - DotProud));
        }

        /// <summary>The middle of the front sight's dot, for its "Front Sight" point.</summary>
        public static Vector3 Front(Vector3 point) => new Vector3(point.x, point.y, point.z - DotProud);
    }
}
