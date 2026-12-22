using System;
using System.Collections.Generic;
using UnityEngine;

namespace Recoil.Client.Weapons
{
    /// <summary>What a gun's hands need to know for one frame.</summary>
    public struct HandlingInput
    {
        public bool Reloading;
        /// <summary>How long the reload has gone on and how long all of it takes, in seconds.</summary>
        public float Elapsed, Total;
        /// <summary>For a gun loaded a round at a time: opening it, and each round. RoundTime is 0 for one that changes magazines.</summary>
        public float IntroTime, RoundTime;
        /// <summary>Rounds in the gun now, and when full.</summary>
        public int Rounds, Capacity;
        /// <summary>The finger is off the trigger: running.</summary>
        public bool FingerOff;
        /// <summary>The trigger is being held back.</summary>
        public bool Trigger;
        /// <summary>It is up to be aimed, or going away: no time to look it over.</summary>
        public bool Aiming;
    }

    /// <summary>One hand, ready to be drawn: its wrist in the gun's frame, and its fingers.</summary>
    public sealed class HandState
    {
        /// <summary>False for a hand that is not on this weapon.</summary>
        public bool Present;
        public Placed Wrist = Placed.Still;
        public readonly Quaternion[] Joints = new Quaternion[HandHolds.JointNames.Length];

        public void Set(HandState other)
        {
            Present = other.Present;
            Wrist = other.Wrist;
            Array.Copy(other.Joints, Joints, Joints.Length);
        }

        public void Set(Placed wrist, Quaternion[] joints)
        {
            Present = true;
            Wrist = wrist;
            Array.Copy(joints, Joints, Joints.Length);
        }
    }

    /// <summary>
    /// The hands on one gun and the gun's own parts, frame by frame: at rest in the holds worked out
    /// for it, or following its routine (<see cref="Reloads"/>) through a reload or the working of a
    /// bolt. It takes its time from the simulation, so what is seen is done exactly when the gun is
    /// loaded; cut short, everything eases back from wherever it was. No Unity objects, apart from
    /// the parts' transforms it hands on.
    /// </summary>
    public sealed class GunHandling
    {
        /// <summary>How the weapon was built, as far as the hands are concerned.</summary>
        public struct Fit
        {
            /// <summary>The left hand's resting hold ("Support", or on a fitted grip "Support+Vertical", "Support+Angled").</summary>
            public string Support;
            /// <summary>The hold on the magazine: "Mag", or "Mag+Drum".</summary>
            public string Magazine;
            /// <summary>How much longer an extended magazine is (1 for the gun's own), from its well.</summary>
            public float Stretch;
            /// <summary>The mouth of the well, and the way in.</summary>
            public Vector3 Well, Inward;
            /// <summary>What it fires sits in the open, as a launcher's rocket does, and is gone once fired.</summary>
            public bool LoadShows;
        }

        const float EaseTime = 0.16f;
        /// <summary>
        /// Every grip is worked out with the trigger all the way back, so between shots the finger is
        /// a little straighter: by this much at its middle joint, and most of it again at the last (degrees).
        /// </summary>
        const float TriggerSlack = 8f;
        static readonly Vector3 FingerCurl = new Vector3(0.992f, 0.04f, 0.12f);
        static readonly int Index2 = Array.IndexOf(HandHolds.JointNames, "Index2"), Index3 = Array.IndexOf(HandHolds.JointNames, "Index3");

        readonly Dictionary<string, GunPart> _parts;
        readonly List<string> _names = new List<string>();
        readonly Dictionary<string, HandHold> _holds;
        readonly HandHold _looseR, _looseL;
        readonly GunRoutine _routine;
        readonly Fit _fit;
        readonly HandState _fromRight = new HandState(), _fromLeft = new HandState();

        HandlingMotion _motion;
        float _time, _heardTo, _easing = 1f, _finger;
        Vector3 _fromTip, _fromTipTurn;
        bool _wasReloading, _fromEmpty, _empty, _putBack;
        int _roundsAtStart, _capacity, _round;

        public readonly GunAction Action;
        public readonly HandState Right = new HandState(), Left = new HandState();
        /// <summary>How the whole gun is tipped from where it is carried: added to its place, and its turn in degrees.</summary>
        public Vector3 Tip { get; private set; }
        public Vector3 TipTurn { get; private set; }
        /// <summary>The hands are busy with the gun: it cannot be aimed or carried at a run just now.</summary>
        public bool Busy => _motion != null;
        /// <summary>It is being looked over, which anything else puts a stop to.</summary>
        public bool Inspecting => _motion != null && _motion == _routine?.Look;

        /// <summary>Something that makes a sound has just happened.</summary>
        public event Action<HandlingCue> Heard;

        public GunHandling(Dictionary<string, GunPart> parts, Dictionary<string, HandHold> holds, GunRoutine routine, Fit fit)
        {
            _parts = parts ?? new Dictionary<string, GunPart>();
            _holds = holds;
            _routine = routine;
            _fit = fit;
            HandHolds.Of(HandHolds.Empty).TryGetValue("Loose", out _looseR);
            HandHolds.Of(HandHolds.Empty).TryGetValue("Loose L", out _looseL);
            Action = new GunAction(_parts);
            // What a part rides on comes before it.
            foreach (string name in _parts.Keys) Order(name);
            Settle();
            Rest(Right, right: true);
            Rest(Left, right: false);
        }

        void Order(string name)
        {
            if (_names.Contains(name) || !_parts.TryGetValue(name, out GunPart part)) return;
            if (part.Motion.On != null && part.Motion.On != name) Order(part.Motion.On);
            if (!_names.Contains(name)) _names.Add(name);
        }

        /// <summary>Call once for every shot.</summary>
        public void Fired()
        {
            Action.Fired();
            if (Inspecting) Stop();
            if (_routine?.Work != null) Play(_routine.Work, 0f);
            else if (!_wasReloading && _motion != null) Play(null, 0f);
        }

        /// <summary>
        /// Turns the weapon over in the hands to look at it. Only for show: shooting, aiming, running,
        /// loading or putting it away stops it at once. Asked for again, it is put back.
        /// </summary>
        public void Inspect()
        {
            if (_routine?.Look == null || _wasReloading) return;
            if (Inspecting) Stop();
            else if (_motion == null) Play(_routine.Look, 0f);
        }

        /// <summary>Whatever part was off the gun or open goes back as the hands do.</summary>
        void Stop()
        {
            foreach (string name in _names) _parts[name].Was = _parts[name].Now;
            Play(null, 0f);
            _putBack = true;
        }

        public void Tick(in HandlingInput input, float dt)
        {
            float before = Action.SinceShot;
            if (Inspecting && (input.FingerOff || input.Trigger || input.Aiming || input.Reloading)) Stop();
            Action.Tick(dt, input.Trigger && !input.FingerOff && _motion == null);
            if (_parts.ContainsKey("Pump")) HearPump(before, Action.SinceShot);
            if (_easing < 1f) _easing = Mathf.Min(1f, _easing + dt / EaseTime);
            if (_easing >= 1f) _putBack = false;
            Advance(input, dt);
            _wasReloading = input.Reloading;
            _empty = input.Capacity > 0 && input.Rounds <= 0;
            _finger = Mathf.MoveTowards(_finger, input.FingerOff ? 1f : 0f, dt / 0.12f);
            _capacity = input.Capacity;
            Settle();

            float ease = _easing * _easing * (3f - 2f * _easing);
            Vector3 tip = _motion != null ? _motion.Tipped.At(_time) : Vector3.zero, tipTurn = _motion != null ? _motion.Tipped.Turn(_time) : Vector3.zero;
            Tip = Vector3.Lerp(_fromTip, tip, ease);
            TipTurn = Vector3.Lerp(_fromTipTurn, tipTurn, ease);
            Pose(Right, _fromRight, _motion?.RightKeys, right: true, ease);
            Pose(Left, _fromLeft, _motion?.LeftKeys, right: false, ease);
        }

        /// <summary>A pump works by itself after a shot, not from a script, but it is heard as one would be.</summary>
        void HearPump(float from, float to)
        {
            const float back = GunAction.PumpWait + GunAction.PumpBack * 0.8f, home = GunAction.PumpWait + GunAction.PumpBack + GunAction.PumpForward * 0.85f;
            if (from < back && to >= back) Heard?.Invoke(HandlingCue.BoltBack);
            if (from < home && to >= home) Heard?.Invoke(HandlingCue.BoltForward);
        }

        // ---------------------------------------------------------------- which script, and where in it

        void Advance(in HandlingInput input, float dt)
        {
            if (input.Reloading && _routine != null)
            {
                if (!_wasReloading)
                {
                    _roundsAtStart = input.Rounds;
                    _fromEmpty = input.Rounds <= 0;
                    _round = -1;
                    // (Its chambers are all alike, so it can start from the first.)
                    Action.ResetCylinder();
                }
                if (_routine.Round != null && input.RoundTime > 0f)
                {
                    float into = input.Elapsed - input.IntroTime;
                    if (into < 0f)
                    {
                        Follow(_routine.Open, input.IntroTime > 0f ? input.Elapsed / input.IntroTime : 1f);
                        return;
                    }
                    int round = (int)(into / input.RoundTime);
                    int most = Mathf.Max(0, input.Capacity - _roundsAtStart - 1);
                    if (round > most) round = most;
                    if (round != _round)
                    {
                        // On to the next: the same script from its start, which is where the last one ended.
                        Finish(_motion);
                        _round = round;
                        _motion = _routine.Round;
                        _time = _heardTo = 0f;
                    }
                    Follow(_routine.Round, Mathf.Clamp01(into / input.RoundTime - round));
                    return;
                }
                HandlingMotion swap = _fromEmpty ? _routine.SwapEmpty : _routine.Swap;
                if (swap != null) Follow(swap, input.Total > 0f ? Mathf.Clamp01(input.Elapsed / input.Total) : 1f);
                return;
            }
            if (_wasReloading)
            {
                // Done, or broken off. A gun loaded round by round has still to be closed.
                Finish(_motion);
                if (_motion != null && _routine?.Close != null && (_motion == _routine.Round || _motion == _routine.Open))
                {
                    bool smooth = _motion == _routine.Round;
                    HandlingMotion close = _fromEmpty ? _routine.CloseEmpty : _routine.Close;
                    if (smooth)
                    {
                        _motion = close;
                        _time = _heardTo = 0f;
                    }
                    else Play(close, 0f);
                }
                else Play(null, 0f);
                _round = -1;
                return;
            }
            if (_motion == null) return;
            // Running by its own clock.
            Hear(_time, _time + dt);
            _time += dt;
            if (_time >= _motion.Length) Play(null, 0f);
        }

        /// <summary>To this share of the way through a script the simulation is keeping the time of.</summary>
        void Follow(HandlingMotion motion, float share)
        {
            if (motion == null) return;
            if (_motion != motion) Play(motion, 0f);
            float time = share * motion.Length;
            if (time > _time) Hear(_time, time);
            _time = time;
        }

        void Play(HandlingMotion motion, float time)
        {
            if (_motion == motion && motion == null) return;
            _fromRight.Set(Right);
            _fromLeft.Set(Left);
            _fromTip = Tip;
            _fromTipTurn = TipTurn;
            _easing = 0f;
            _motion = motion;
            _time = _heardTo = time;
        }

        void Finish(HandlingMotion motion)
        {
            // (Heard only if it was nearly over: a reload broken off is quiet.)
            if (motion != null && motion.Length - _time < 0.1f) Hear(_time, motion.Length + 0.001f);
        }

        void Hear(float from, float to)
        {
            // (Each cue once, though the simulation's clock may be put back a little.)
            from = Mathf.Max(from, _heardTo);
            _heardTo = Mathf.Max(_heardTo, to);
            if (Heard == null || _motion == null) return;
            foreach ((float time, HandlingCue cue) in _motion.Cues)
            {
                if (time > from && time <= to) Heard(cue);
            }
        }

        // ---------------------------------------------------------------- the gun's parts

        void Settle()
        {
            int inserted = _motion != null && _motion == _routine?.Round ? Mathf.Max(0, _round) : 0;
            foreach (string name in _names)
            {
                GunPart part = _parts[name];
                PartTrack track = null;
                _motion?.Parts.TryGetValue(name, out track);
                float turned = track != null && track.Turned.Any ? track.Turned.At(_time) : Action.Turned(name);
                float slid = track != null && track.Slid.Any ? track.Slid.At(_time) : Action.Slid(name, _empty);
                // A drum goes on from the chamber the last round left it at.
                if (name == "Cylinder" && inserted > 0) turned += inserted;
                part.Motion.At(turned, slid, out Vector3 position, out Quaternion rotation);
                var now = new Placed(position, rotation);
                if (part.Motion.On != null && _parts.TryGetValue(part.Motion.On, out GunPart on)) now = now.On(on.Now);
                if (track != null) now = now.On(track.Off(_time));
                if (_putBack && name != "Trigger" && _easing < 1f) now = Placed.Between(part.Was, now, _easing * _easing * (3f - 2f * _easing));
                part.Now = now;
                part.Shown = Showing(name, track, inserted);
            }
        }

        bool Showing(string name, PartTrack track, int inserted)
        {
            bool? said = track?.Shown(_time);
            if (said.HasValue) return said.Value;
            // A round only shows in the hand that loads it.
            if (name == "Round") return false;
            if (name == "Mag" && _fit.LoadShows && _empty) return false;
            if (name.StartsWith("Loaded", StringComparison.Ordinal) && _motion != null && (_motion == _routine.Open || _motion == _routine.Round))
            {
                // The chambers still loaded when it was opened, and those filled since, in the order the drum turns.
                int chamber = name[name.Length - 1] - '0';
                bool opened = _motion == _routine.Round || _time > 0.55f;
                if (!opened) return true;
                int filled = inserted + (_motion == _routine.Round && !Shown("Round") ? 1 : 0);
                return chamber <= filled || chamber > _capacity - _roundsAtStart;
            }
            return true;
        }

        bool Shown(string name) => _motion.Parts.TryGetValue(name, out PartTrack track) && track.Shown(_time) == true;

        // ---------------------------------------------------------------- the hands

        void Pose(HandState hand, HandState from, List<HandlingMotion.HandKey> keys, bool right, float ease)
        {
            if (keys != null && keys.Count > 0) Follow(hand, keys, right);
            else Rest(hand, right);
            if (ease >= 1f || !hand.Present || !from.Present) return;
            hand.Wrist = Placed.Between(from.Wrist, hand.Wrist, ease);
            for (int i = 0; i < hand.Joints.Length; i++) hand.Joints[i] = Quaternion.Slerp(from.Joints[i], hand.Joints[i], ease);
        }

        /// <summary>A hand where it belongs when nothing is being done: on the grip, or under the handguard.</summary>
        void Rest(HandState hand, bool right)
        {
            HandHold hold = Find(right ? "Grip" : "Support");
            if (hold == null || hold.Left == right)
            {
                hand.Present = false;
                return;
            }
            hand.Set(Place(hold, default), hold.Joints);
            if (!right) return;
            if (_parts.ContainsKey("Trigger"))
            {
                float slack = TriggerSlack * (Action.Pull - 1f);
                hand.Joints[Index2] = hold.Joints[Index2] * Quaternion.AngleAxis(slack, FingerCurl);
                hand.Joints[Index3] = hold.Joints[Index3] * Quaternion.AngleAxis(slack * 0.8f, FingerCurl);
            }
            if (_finger <= 0f) return;
            HandHold ready = Find("Ready");
            for (int i = 0; ready != null && i < hand.Joints.Length; i++) hand.Joints[i] = Quaternion.Slerp(hand.Joints[i], ready.Joints[i], _finger);
        }

        void Follow(HandState hand, List<HandlingMotion.HandKey> keys, bool right)
        {
            int next = 0;
            while (next < keys.Count && keys[next].Time <= _time) next++;
            HandlingMotion.HandKey a = keys[Mathf.Max(0, next - 1)], b = keys[Mathf.Min(next, keys.Count - 1)];
            HandHold from = Find(a.Hold), to = Find(b.Hold);
            if (from == null || to == null)
            {
                Rest(hand, right);
                return;
            }
            float span = b.Time - a.Time, u = span > 0f ? Mathf.Clamp01((_time - a.Time) / span) : 1f;
            Placed start = Place(from, a), end = Place(to, b);
            bool same = from == to;
            // It is there a moment before its fingers have closed.
            float moved = Curve.Eased(same ? u : u / 0.88f, Ease.Smooth), closed = same ? moved : Curve.Eased((u - 0.35f) / 0.65f, Ease.Smooth);
            Placed wrist = Placed.Between(start, end, moved);
            float open = Mathf.Lerp(a.Open, b.Open, closed);
            if (!same)
            {
                // Round the gun rather than through it, with the fingers opened on the way.
                float far = (end.At - start.At).magnitude, bow = Mathf.Sin(moved * Mathf.PI);
                Vector3 outward = right ? new Vector3(0.9f, 0f, -0.3f) : new Vector3(-0.9f, -0.35f, 0f);
                wrist.At += outward * (Mathf.Min(0.045f, far * 0.2f) * bow);
                open = Mathf.Max(open, 0.75f * Mathf.Sin(u * Mathf.PI));
            }
            hand.Present = true;
            hand.Wrist = wrist;
            HandHold loose = right ? _looseR : _looseL;
            for (int i = 0; i < hand.Joints.Length; i++)
            {
                Quaternion joint = same ? from.Joints[i] : Quaternion.Slerp(from.Joints[i], to.Joints[i], closed);
                hand.Joints[i] = open > 0f && loose != null ? Quaternion.Slerp(joint, loose.Joints[i], open) : joint;
            }
        }

        /// <summary>A hold by its name in the scripts; whatever is fitted takes the place of the plain one.</summary>
        HandHold Find(string name)
        {
            if (name == "Support" && _fit.Support != null) name = _fit.Support;
            else if (name == "Mag" && _fit.Magazine != null) name = _fit.Magazine;
            return _holds.TryGetValue(name, out HandHold hold) ? hold : null;
        }

        // The middle of the palm, from the wrist, in the hand's own frame.
        static readonly Vector3 Palm = new Vector3(0f, -0.022f, 0.085f);

        Placed Place(HandHold hold, HandlingMotion.HandKey key)
        {
            Placed wrist = hold.Wrist;
            if (hold.Part == "Mag" && _fit.Stretch > 1f && key.Hold == "Mag")
            {
                // Further down a longer magazine.
                float down = Vector3.Dot(_fit.Well - (wrist.At + wrist.Turn * Palm), _fit.Inward);
                if (down > 0f) wrist.At -= _fit.Inward * (down * (_fit.Stretch - 1f));
            }
            if (key.Turn.sqrMagnitude > 0f) wrist.Turn = Quaternion.Euler(key.Turn.x, key.Turn.y, key.Turn.z) * wrist.Turn;
            wrist.At += key.Off;
            if (hold.Part == null || key.Free) return wrist;
            return _parts.TryGetValue(hold.Part, out GunPart part) ? wrist.On(part.Now) : wrist;
        }
    }
}
