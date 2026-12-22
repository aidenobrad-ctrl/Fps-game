using System.Collections.Generic;
using UnityEngine;
using Recoil.Client.Visuals;

namespace Recoil.Client.Weapons
{
    /// <summary>
    /// How one part of a gun moves over it: turned about a line through a pivot, then carried
    /// along. Read from the part's own named points (art/blender/firearms.py): "Travel" holds
    /// how far it is carried and the axis it turns about, "Pivot" where that line is and, as its
    /// direction's x, how many degrees; "On X" says it rides on part X. Plain geometry, so it
    /// can be checked outside Unity.
    /// </summary>
    public struct PartMotion
    {
        public Vector3 Travel, Axis, Pivot;
        public float Degrees;
        /// <summary>The part it rides on, or null for the gun itself.</summary>
        public string On;

        public static PartMotion Of(IReadOnlyList<ModelPoint> points)
        {
            var motion = new PartMotion { Axis = Vector3.forward };
            foreach (ModelPoint point in points)
            {
                if (point.Name == "Travel")
                {
                    motion.Travel = point.Position;
                    if (point.Direction.sqrMagnitude > 0.5f) motion.Axis = point.Direction;
                }
                else if (point.Name == "Pivot")
                {
                    motion.Pivot = point.Position;
                    motion.Degrees = point.Direction.x;
                }
                else if (point.Name.StartsWith("On ", System.StringComparison.Ordinal))
                {
                    motion.On = point.Name.Substring(3);
                }
            }
            return motion;
        }

        /// <summary>Where the part is when turned and carried so much of the way (0 at rest, 1 all the way), in the frame of what it rides on.</summary>
        public void At(float turned, float carried, out Vector3 position, out Quaternion rotation)
        {
            rotation = Degrees != 0f && turned != 0f ? Quaternion.AngleAxis(Degrees * turned, Axis) : Quaternion.identity;
            position = Pivot - rotation * Pivot + Travel * carried;
        }
    }

    /// <summary>A part of a built gun that moves: its slide, its bolt, its magazine, the barrels it breaks open.</summary>
    public sealed class GunPart
    {
        /// <summary>What moves. The model hangs on it (perhaps stretched, or swapped for another).</summary>
        public readonly Transform Transform;
        public Transform Model;
        public readonly PartMotion Motion;
        /// <summary>Where it is now, over the gun: still, at rest.</summary>
        public Placed Now = Placed.Still;
        /// <summary>Where it was when something it was doing was broken off.</summary>
        public Placed Was = Placed.Still;
        public bool Shown = true;

        public GunPart(Transform transform, PartMotion motion)
        {
            Transform = transform;
            Motion = motion;
        }

        /// <summary>Puts the model where the part is. (Every part hangs on the gun itself, whatever it rides on.)</summary>
        public void Apply()
        {
            if (Transform == null) return;
            Transform.localPosition = Now.At;
            Transform.localRotation = Now.Turn;
            if (Transform.gameObject.activeSelf != Shown) Transform.gameObject.SetActive(Shown);
        }
    }

    /// <summary>
    /// How a gun's parts work by themselves as it is fired: a self-loading gun's slide or bolt is
    /// thrown back and springs forward, a pump is worked after the shot, a revolving cylinder turns
    /// to its next chamber, and a pistol's slide stays back when the last round has gone. The trigger
    /// goes back with every shot, and stays back for as long as it is held.
    /// </summary>
    public sealed class GunAction
    {
        readonly string _thrown;
        readonly bool _locksOpen;
        float _sinceShot = 100f;
        float _turned, _turnedTo;
        float _pull;

        /// <summary>How long a slide or bolt takes to go back and to come forward: the whole of it in less than the fastest gun's time between shots.</summary>
        public const float Back = 0.018f, Forward = 0.034f;
        /// <summary>A pump: when it starts after the shot, and how long each way.</summary>
        public const float PumpWait = 0.16f, PumpBack = 0.13f, PumpForward = 0.16f;
        /// <summary>A cylinder's turn to the next chamber.</summary>
        public const float Turn = 0.09f;
        /// <summary>A trigger: how long it takes to be pulled and to come forward again, and how long a tap holds it back.</summary>
        public const float PullTime = 0.03f, LetGoTime = 0.11f, Tapped = 0.05f;

        public GunAction(IReadOnlyDictionary<string, GunPart> parts)
        {
            _locksOpen = parts.ContainsKey("Slide");
            // A bolt that turns is worked by hand, and one with its handle on a separate carrier stays still.
            bool bolt = parts.TryGetValue("Bolt", out GunPart part) && part.Motion.Degrees == 0f && !parts.ContainsKey("Cover");
            _thrown = _locksOpen ? "Slide" : bolt ? "Bolt" : null;
        }

        /// <summary>Whether the pump has been brought back, and home again, since the last shot: for what is heard of it.</summary>
        public float SinceShot => _sinceShot;

        /// <summary>How far the trigger is pulled: 0 let go, 1 all the way.</summary>
        public float Pull => _pull;

        public void Fired()
        {
            _sinceShot = 0f;
            _turnedTo += 1f;
            // (It has gone off, so most of the pull is behind it.)
            _pull = Mathf.Max(_pull, 0.6f);
        }

        /// <param name="pulling">The trigger is being held back. A shot pulls it by itself.</param>
        public void Tick(float dt, bool pulling = false)
        {
            _sinceShot += dt;
            bool back = pulling || _sinceShot < Tapped;
            _pull = Mathf.MoveTowards(_pull, back ? 1f : 0f, dt / (back ? PullTime : LetGoTime));
            _turned = Mathf.MoveTowards(_turned, _turnedTo, dt / Turn);
            // (Every sixth turn is the first chamber again.)
            if (_turned >= 6f && _turned == _turnedTo) _turned = _turnedTo = _turnedTo - 6f;
        }

        /// <summary>The first chamber up again: a cylinder that has been opened.</summary>
        public void ResetCylinder() => _turned = _turnedTo = 0f;

        /// <summary>How far a part has slid, of the way it goes.</summary>
        /// <param name="empty">The magazine is empty: a pistol's slide stays back.</param>
        public float Slid(string part, bool empty)
        {
            if (part == _thrown) return Mathf.Max(Thrown(_sinceShot), _locksOpen && empty ? LockedBack(_sinceShot) : 0f);
            return part == "Pump" ? Pumped(_sinceShot) : 0f;
        }

        public float Turned(string part) => part == "Cylinder" ? _turned : part == "Trigger" ? _pull : 0f;

        /// <summary>How far back a slide or bolt is, this long after the shot.</summary>
        public static float Thrown(float time)
        {
            if (time < 0f || time >= Back + Forward) return 0f;
            return time < Back ? Mathf.Sin(time / Back * Mathf.PI * 0.5f) : 1f - Mathf.SmoothStep(0f, 1f, (time - Back) / Forward);
        }

        /// <summary>The last round's shot leaves the slide back, against its stop: a little short of all the way.</summary>
        public static float LockedBack(float time) => time < Back ? 0f : 0.9f;

        public static float Pumped(float time)
        {
            time -= PumpWait;
            if (time <= 0f || time >= PumpBack + PumpForward) return 0f;
            return time < PumpBack ? Mathf.SmoothStep(0f, 1f, time / PumpBack) : 1f - Mathf.SmoothStep(0f, 1f, (time - PumpBack) / PumpForward);
        }
    }
}
