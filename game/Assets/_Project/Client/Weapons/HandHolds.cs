using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityEngine;

namespace Recoil.Client.Weapons
{
    /// <summary>Where something is and how it is turned, in the frame of what it is on.</summary>
    public struct Placed
    {
        public Vector3 At;
        public Quaternion Turn;

        public Placed(Vector3 at, Quaternion turn)
        {
            At = at;
            Turn = turn;
        }

        public static Placed Still => new Placed(Vector3.zero, Quaternion.identity);

        /// <summary>The same thing in the frame that <paramref name="parent"/> is given in.</summary>
        public Placed On(Placed parent) => new Placed(parent.At + parent.Turn * At, parent.Turn * Turn);

        public static Placed Between(Placed a, Placed b, float t) => new Placed(Vector3.Lerp(a.At, b.At, t), Quaternion.Slerp(a.Turn, b.Turn, t));
    }

    /// <summary>
    /// One way a hand holds one weapon: where its wrist is and how each finger is bent, worked out
    /// against that weapon's own surface (art/blender/grips.py), so the glove lies on it.
    /// </summary>
    public sealed class HandHold
    {
        public string Name;
        public bool Left;
        /// <summary>The part of the gun it is on, and moves with; null for the gun itself.</summary>
        public string Part;
        /// <summary>The wrist, in the gun's frame with every part at rest.</summary>
        public Placed Wrist;
        /// <summary>Three joints for each finger, the thumb first (<see cref="HandHolds.JointNames"/>).</summary>
        public Quaternion[] Joints;
    }

    /// <summary>Every hold on every weapon, from Resources/Models/Handling.bytes.</summary>
    public static class HandHolds
    {
        /// <summary>The joints a hold bends, in the order it gives them: the glove's bones after its wrist and forearm.</summary>
        public static readonly string[] JointNames =
        {
            "Thumb1", "Thumb2", "Thumb3", "Index1", "Index2", "Index3", "Middle1", "Middle2", "Middle3",
            "Ring1", "Ring2", "Ring3", "Little1", "Little2", "Little3",
        };

        /// <summary>Hands with nothing in them, kept under no weapon's name: "Loose" and "Fist" (a right hand's; a left one is its mirror image: "Loose L", "Fist L").</summary>
        public const string Empty = "";
        /// <summary>The hand round a grenade, or anything else that is thrown: over its grip's frame, not a weapon's.</summary>
        public const string Thrown = "thrown";

        static readonly Dictionary<string, HandHold> None = new Dictionary<string, HandHold>();
        static Dictionary<string, Dictionary<string, HandHold>> _all;

        /// <summary>A weapon's holds by name ("Grip", "Support", "Mag"...); none if it has not been worked out.</summary>
        public static Dictionary<string, HandHold> Of(string weaponId)
        {
            if (_all == null)
            {
                var file = Resources.Load<TextAsset>("Models/Handling");
                _all = file != null ? Parse(file.bytes) : new Dictionary<string, Dictionary<string, HandHold>>();
            }
            return _all.TryGetValue(weaponId, out Dictionary<string, HandHold> holds) ? holds : None;
        }

        /// <summary>
        /// Reads "RCH2": uint8 joint count and their names; uint16 weapon count, and per weapon its id
        /// and a uint8 hold count; per hold its name, uint8 hand (0 right, 1 left), the part it is on,
        /// the wrist's place (3 floats) and turn (4, x y z w), and a turn for each joint as four
        /// int16s. Strings are a uint8 length and UTF-8.
        /// </summary>
        public static Dictionary<string, Dictionary<string, HandHold>> Parse(byte[] bytes)
        {
            var all = new Dictionary<string, Dictionary<string, HandHold>>();
            using (var reader = new BinaryReader(new MemoryStream(bytes), Encoding.UTF8))
            {
                string Text() => Encoding.UTF8.GetString(reader.ReadBytes(reader.ReadByte()));
                if (Encoding.ASCII.GetString(reader.ReadBytes(4)) != "RCH2") throw new InvalidDataException("Not a file of hand holds.");
                int joints = reader.ReadByte();
                if (joints != JointNames.Length) throw new InvalidDataException("These hand holds are for another hand.");
                for (int i = 0; i < joints; i++)
                {
                    if (Text() != JointNames[i]) throw new InvalidDataException("These hand holds are for another hand.");
                }
                int weapons = reader.ReadUInt16();
                for (int w = 0; w < weapons; w++)
                {
                    var holds = new Dictionary<string, HandHold>();
                    all[Text()] = holds;
                    int count = reader.ReadByte();
                    for (int h = 0; h < count; h++)
                    {
                        var hold = new HandHold { Name = Text(), Left = reader.ReadByte() == 1 };
                        string part = Text();
                        hold.Part = part.Length > 0 ? part : null;
                        var at = new Vector3(reader.ReadSingle(), reader.ReadSingle(), reader.ReadSingle());
                        hold.Wrist = new Placed(at, new Quaternion(reader.ReadSingle(), reader.ReadSingle(), reader.ReadSingle(), reader.ReadSingle()));
                        hold.Joints = new Quaternion[joints];
                        for (int j = 0; j < joints; j++) hold.Joints[j] = new Quaternion(reader.ReadInt16() / 32767f, reader.ReadInt16() / 32767f, reader.ReadInt16() / 32767f, reader.ReadInt16() / 32767f);
                        holds[hold.Name] = hold;
                    }
                }
            }
            return all;
        }
    }
}
