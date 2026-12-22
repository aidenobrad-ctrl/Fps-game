using System.Collections.Generic;
using UnityEngine;

namespace Recoil.Client.Weapons
{
    /// <summary>How something goes from one key to the next.</summary>
    public enum Ease
    {
        /// <summary>Starting and stopping gently.</summary>
        Smooth,
        Straight,
        /// <summary>Faster and faster: what falls, or is let go by a spring.</summary>
        Falling,
        /// <summary>Quick at first, then easing to a stop.</summary>
        Settling,
    }

    /// <summary>What can be heard in a reload.</summary>
    public enum HandlingCue
    {
        MagazineOut,
        MagazineIn,
        BoltBack,
        BoltForward,
        RoundIn,
        Open,
        Close,
    }

    /// <summary>One number over time.</summary>
    public sealed class Curve
    {
        readonly List<(float Time, float Value, Ease Ease)> _keys = new List<(float, float, Ease)>();

        public bool Any => _keys.Count > 0;

        public void Key(float time, float value, Ease ease) => _keys.Add((time, value, ease));

        public float At(float time)
        {
            if (_keys.Count == 0) return 0f;
            if (time <= _keys[0].Time) return _keys[0].Value;
            for (int i = 1; i < _keys.Count; i++)
            {
                if (time >= _keys[i].Time) continue;
                float span = _keys[i].Time - _keys[i - 1].Time;
                return Mathf.Lerp(_keys[i - 1].Value, _keys[i].Value, Eased(span > 0f ? (time - _keys[i - 1].Time) / span : 1f, _keys[i].Ease));
            }
            return _keys[_keys.Count - 1].Value;
        }

        public static float Eased(float t, Ease ease)
        {
            t = Mathf.Clamp01(t);
            switch (ease)
            {
                case Ease.Straight: return t;
                case Ease.Falling: return t * t;
                case Ease.Settling: return 1f - (1f - t) * (1f - t);
                default: return t * t * (3f - 2f * t);
            }
        }
    }

    /// <summary>A place and a turn (degrees, about x, y and z) over time.</summary>
    public sealed class Route
    {
        readonly Curve[] _curves = { new Curve(), new Curve(), new Curve(), new Curve(), new Curve(), new Curve() };

        public bool Any => _curves[0].Any;

        public void Key(float time, Vector3 at, Vector3 turn, Ease ease)
        {
            _curves[0].Key(time, at.x, ease);
            _curves[1].Key(time, at.y, ease);
            _curves[2].Key(time, at.z, ease);
            _curves[3].Key(time, turn.x, ease);
            _curves[4].Key(time, turn.y, ease);
            _curves[5].Key(time, turn.z, ease);
        }

        public Vector3 At(float time) => new Vector3(_curves[0].At(time), _curves[1].At(time), _curves[2].At(time));

        public Vector3 Turn(float time) => new Vector3(_curves[3].At(time), _curves[4].At(time), _curves[5].At(time));
    }

    /// <summary>What one part of the gun does: worked the way it is made to move, or carried off by a hand.</summary>
    public sealed class PartTrack
    {
        /// <summary>How far it is turned and slid, of the way its <see cref="PartMotion"/> allows.</summary>
        public readonly Curve Turned = new Curve(), Slid = new Curve();
        /// <summary>Where it is carried to off the gun, turning about <see cref="Pivot"/>.</summary>
        public readonly Route Carried = new Route();
        public Vector3 Pivot;
        readonly List<(float Time, bool Shown)> _shown = new List<(float, bool)>();

        public void Show(float time, bool shown) => _shown.Add((time, shown));

        /// <summary>Whether it can be seen, or null if this has nothing to say about it.</summary>
        public bool? Shown(float time)
        {
            bool? shown = null;
            foreach ((float at, bool value) in _shown)
            {
                if (time >= at || shown == null) shown = time >= at ? value : !value;
                if (time < at) break;
            }
            return shown;
        }

        public Placed Off(float time)
        {
            if (!Carried.Any) return Placed.Still;
            Vector3 turn = Carried.Turn(time);
            Quaternion rotation = Quaternion.Euler(turn.x, turn.y, turn.z);
            return new Placed(Pivot - rotation * Pivot + Carried.At(time), rotation);
        }
    }

    /// <summary>
    /// A stretch of handling a gun, a reload or the working of a bolt, as a script: which hold each
    /// hand is in when, what the gun's parts do, how the gun is tipped to get at them, and what is
    /// heard. Times are in seconds of the script's own <see cref="Length"/>, which the game stretches
    /// to however long that weapon takes. No Unity objects, so it can be run and drawn outside it.
    /// </summary>
    public sealed class HandlingMotion
    {
        public struct HandKey
        {
            public float Time;
            /// <summary>The hold, by its name among the weapon's own.</summary>
            public string Hold;
            /// <summary>Where the wrist is from there (in the gun's frame), and how far it is turned about itself.</summary>
            public Vector3 Off, Turn;
            /// <summary>Stays where the part is when at rest, instead of moving with it: a hand that has let go.</summary>
            public bool Free;
            /// <summary>0 for the hold's own fingers, 1 for a loose open hand.</summary>
            public float Open;
        }

        public readonly float Length;
        public readonly List<HandKey> LeftKeys = new List<HandKey>(), RightKeys = new List<HandKey>();
        public readonly Dictionary<string, PartTrack> Parts = new Dictionary<string, PartTrack>();
        /// <summary>The whole gun, from where it is carried: tipped up and across to reach the magazine.</summary>
        public readonly Route Tipped = new Route();
        public readonly List<(float Time, HandlingCue Cue)> Cues = new List<(float, HandlingCue)>();

        public HandlingMotion(float length)
        {
            Length = length;
        }

        public HandlingMotion Left(float time, string hold, Vector3 off = default, Vector3 turn = default, bool free = false, float open = 0f)
        {
            LeftKeys.Add(new HandKey { Time = time, Hold = hold, Off = off, Turn = turn, Free = free, Open = open });
            return this;
        }

        public HandlingMotion Right(float time, string hold, Vector3 off = default, Vector3 turn = default, bool free = false, float open = 0f)
        {
            RightKeys.Add(new HandKey { Time = time, Hold = hold, Off = off, Turn = turn, Free = free, Open = open });
            return this;
        }

        public PartTrack Part(string name)
        {
            if (!Parts.TryGetValue(name, out PartTrack track)) Parts[name] = track = new PartTrack();
            return track;
        }

        public HandlingMotion Turn(string part, float time, float amount, Ease ease = Ease.Smooth)
        {
            Part(part).Turned.Key(time, amount, ease);
            return this;
        }

        public HandlingMotion Slide(string part, float time, float amount, Ease ease = Ease.Smooth)
        {
            Part(part).Slid.Key(time, amount, ease);
            return this;
        }

        public HandlingMotion Carry(string part, float time, Vector3 at, Vector3 turn = default, Ease ease = Ease.Smooth)
        {
            Part(part).Carried.Key(time, at, turn, ease);
            return this;
        }

        public HandlingMotion Show(string part, float time, bool shown)
        {
            Part(part).Show(time, shown);
            return this;
        }

        public HandlingMotion Tip(float time, float x, float y, float z, float pitch, float yaw, float roll, Ease ease = Ease.Smooth)
        {
            Tipped.Key(time, new Vector3(x, y, z), new Vector3(pitch, yaw, roll), ease);
            return this;
        }

        public HandlingMotion Hear(float time, HandlingCue cue)
        {
            Cues.Add((time, cue));
            return this;
        }
    }
}
