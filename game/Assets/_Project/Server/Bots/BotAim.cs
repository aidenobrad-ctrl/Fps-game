using UnityEngine;
using Recoil.Shared.Simulation;
using Recoil.Shared.Weapons;

namespace Recoil.Server.Bots
{
    /// <summary>
    /// A bot's eyes, hand and trigger finger, with a person's limits.
    ///
    /// The eyes are late: it knows where a target was a fifth of a second ago and guesses the rest
    /// from how it was moving, so somebody who changes direction is missed for a moment. The hand
    /// is a hand on a mouse: it gets going, goes a little too far, comes back, and is never quite
    /// still; it is worst just after a big turn, on a fast target or when shot, and settles with
    /// time. The finger waits a moment to be sure, shoots in bursts that are shorter the further
    /// away the target is, and taps no faster than a finger can.
    ///
    /// It knows nothing of the world (no physics, no server), so that all this can be tested alone.
    /// </summary>
    public sealed class BotAim
    {
        // Per skill: easy, normal, hard.
        static readonly float[] SeeSeconds = { 0.25f, 0.18f, 0.1f };
        /// <summary>How much of a target's movement in that time it makes up for.</summary>
        static readonly float[] Anticipates = { 0.6f, 0.8f, 0.95f };
        /// <summary>How well the hand keeps up with somebody walking past, of the speed they pass at.</summary>
        static readonly float[] Follows = { 0.5f, 0.7f, 0.88f };
        /// <summary>How far off the hand strays once settled, in degrees (one standard deviation).</summary>
        static readonly float[] Unsteady = { 2.1f, 1.25f, 0.6f };
        /// <summary>How quickly the hand follows, and the fastest it can turn, in degrees a second.</summary>
        static readonly float[] Quickness = { 8f, 11.5f, 18f }, Fastest = { 230f, 360f, 620f };
        /// <summary>How far off the body, beyond its width, it is still willing to begin shooting.</summary>
        static readonly float[] Hopeful = { 2.2f, 1.5f, 0.8f };
        static readonly float[] BurstSeconds = { 0.34f, 0.46f, 0.85f }, PauseSeconds = { 0.5f, 0.32f, 0.14f };
        /// <summary>Taps a second on a gun that fires once a press.</summary>
        static readonly float[] Taps = { 2.4f, 3.5f, 5.6f };
        /// <summary>Just under one: it overshoots a little on a big turn.</summary>
        const float Damping = 0.8f;
        /// <summary>How long the hand's wandering takes to become something else.</summary>
        const float WanderSeconds = 0.32f;
        const int Remembered = 32;

        struct Glimpse
        {
            public Vector3 At, Velocity;
        }

        readonly int _skill;
        /// <summary>This bot, against others of its skill: some are steadier than others, and some more patient.</summary>
        readonly float _steadiness, _patience;
        readonly Glimpse[] _seen = new Glimpse[Remembered];
        int _glimpses;
        DeterministicRandom _random;

        float _yaw, _pitch, _yawSpeed, _pitchSpeed;
        Vector2 _wander;
        float _onTarget, _sinceNew, _flinch;
        float _burst, _pause, _sure, _tap;
        bool _shooting;

        public BotAim(int skill, uint seed)
        {
            _skill = Mathf.Clamp(skill, 0, 2);
            _random = new DeterministicRandom(seed | 1u);
            _steadiness = 0.8f + 0.45f * _random.NextFloat();
            _patience = 0.8f + 0.5f * _random.NextFloat();
        }

        public float Yaw => _yaw;
        public float Pitch => _pitch;
        /// <summary>It has begun to shoot, and has not decided to stop.</summary>
        public bool Shooting => _shooting;

        /// <summary>Placed in the world, looking this way.</summary>
        public void Face(float yaw, float pitch)
        {
            _yaw = Mathf.Repeat(yaw, 360f);
            _pitch = pitch;
            _yawSpeed = _pitchSpeed = 0f;
            _wander = Vector2.zero;
            _flinch = 0f;
            Relax();
        }

        /// <summary>Somebody new to aim at, or one it had lost: everything about them has to be taken in again.</summary>
        public void Notice(Vector3 eye, Vector3 at)
        {
            _glimpses = 0;
            _sinceNew = 0f;
            _shooting = false;
            _burst = _pause = _onTarget = 0f;
            // Sure of itself sooner when they are close.
            _sure = (0.04f + 0.14f * _random.NextFloat()) * _patience * (1.2f - 0.35f * _skill) * Mathf.Clamp((at - eye).magnitude / 14f, 0.35f, 1.4f);
            // The first turn lands a little off: further, the further it is to turn.
            float turn = Vector3.Angle(AimMath.Direction(_yaw, _pitch), at - eye), off = Unsteady[_skill] * _steadiness * (1.1f + Mathf.Min(turn, 90f) / 45f);
            _wander = new Vector2(Bell() * off, Bell() * off * 0.55f);
        }

        /// <summary>Hit: it jumps.</summary>
        public void Flinch()
        {
            _flinch = 1f;
            _wander += new Vector2(Bell(), Bell() * 0.7f) * Unsteady[_skill] * 0.9f;
        }

        /// <summary>A tick of following a target. True when it wants to shoot.</summary>
        public bool Track(Vector3 eye, Vector3 at, Vector3 velocity, float distance, FireMode mode, bool charged)
        {
            const float dt = SimConstants.TickDelta;
            _seen[_glimpses++ % Remembered] = new Glimpse { At = at, Velocity = velocity };
            int late = Mathf.Min(Mathf.RoundToInt(SeeSeconds[_skill] / dt), Mathf.Min(_glimpses, Remembered) - 1);
            Glimpse seen = _seen[(_glimpses - 1 - late) % Remembered];
            Vector3 thought = seen.At + seen.Velocity * (late * dt * Anticipates[_skill]);

            _sinceNew += dt;
            _flinch = Mathf.MoveTowards(_flinch, 0f, dt / 0.5f);
            Vector3 line = (at - eye).normalized;
            float across = (seen.Velocity - line * Vector3.Dot(seen.Velocity, line)).magnitude / Mathf.Max(distance, 2f) * Mathf.Rad2Deg;
            float unsteady = Unsteady[_skill] * _steadiness * (1f + 1.1f * Mathf.Exp(-_sinceNew / 0.7f) + Mathf.Min(across / 45f, 1f) * 0.4f + _flinch * 0.9f);
            Wander(unsteady, dt);
            // (It goes along with whoever it follows, rather than always pulling after them.)
            Vector3 there = thought - eye;
            float swing = (seen.Velocity.x * there.z - seen.Velocity.z * there.x) / Mathf.Max(there.x * there.x + there.z * there.z, 1f) * Mathf.Rad2Deg;
            Turn(eye, thought, _wander, swing * Follows[_skill], 1f, dt);

            // Off the body as it sees it, which is not quite where the body is.
            float off = Vector3.Angle(AimMath.Direction(_yaw, _pitch), thought - eye);
            float width = Mathf.Atan2(0.3f, Mathf.Max(distance, 0.5f)) * Mathf.Rad2Deg;
            return Finger(off - width, distance, mode, charged, dt);
        }

        bool Finger(float beyond, float distance, FireMode mode, bool charged, float dt)
        {
            _pause -= dt;
            _tap -= dt;
            _onTarget = beyond < Hopeful[_skill] ? _onTarget + dt : 0f;
            if (!_shooting)
            {
                if (_pause > 0f || _onTarget <= 0f || _onTarget < _sure) return false;
                _shooting = true;
                _sure = 0f;
                // Up close it holds on; further off, a few at a time.
                _burst = BurstSeconds[_skill] * (0.6f + 0.9f * _random.NextFloat()) * Mathf.Clamp(11f / Mathf.Max(distance, 1f), 0.6f, 2f);
                if (mode != FireMode.Automatic) _burst += 0.5f;
            }
            _burst -= dt;
            // It sees that it is missing, or thinks that is enough.
            if (_burst <= 0f || beyond > Hopeful[_skill] * 3f + 2f)
            {
                _shooting = false;
                _pause = PauseSeconds[_skill] * _patience * (0.6f + 0.9f * _random.NextFloat());
                // (Letting go is what fires a charged shot.)
                return false;
            }
            if (mode == FireMode.Automatic) return true;
            if (mode == FireMode.Charge) return !charged;
            if (_tap > 0f) return false;
            _tap = (0.75f + 0.6f * _random.NextFloat()) / Taps[_skill];
            return true;
        }

        /// <summary>The target is out of sight. It takes a finger a moment to know: true while it is still shooting.</summary>
        public bool Lost(FireMode mode)
        {
            if (!_shooting) return false;
            _burst = Mathf.Min(_burst, 0.12f + 0.14f * _patience) - SimConstants.TickDelta;
            if (_burst <= 0f) Relax();
            return _shooting && mode == FireMode.Automatic;
        }

        /// <summary>Nobody to shoot at.</summary>
        public void Relax()
        {
            _shooting = false;
            _burst = _pause = _onTarget = _tap = _sure = 0f;
        }

        /// <summary>A tick of looking at a place, in no more of a hurry than <paramref name="urgency"/> (0 to 1).</summary>
        public void LookAt(Vector3 eye, Vector3 point, float urgency)
        {
            const float dt = SimConstants.TickDelta;
            Wander(0.7f, dt);
            Turn(eye, point, _wander, 0f, Mathf.Lerp(0.3f, 0.85f, urgency), dt);
        }

        /// <summary>The hand strays from where it means to be, a little differently every moment.</summary>
        void Wander(float size, float dt)
        {
            float keep = Mathf.Exp(-dt / WanderSeconds), kick = Mathf.Sqrt(1f - keep * keep);
            _wander = _wander * keep + new Vector2(Bell(), Bell() * 0.6f) * (size * kick);
        }

        void Turn(Vector3 eye, Vector3 point, Vector2 error, float swing, float effort, float dt)
        {
            Vector3 toward = point - eye;
            float flat = new Vector2(toward.x, toward.z).magnitude;
            if (flat < 0.01f && Mathf.Abs(toward.y) < 0.01f) return;
            float wantYaw = Mathf.Atan2(toward.x, toward.z) * Mathf.Rad2Deg + error.x;
            float wantPitch = Mathf.Clamp(-Mathf.Atan2(toward.y, Mathf.Max(flat, 0.01f)) * Mathf.Rad2Deg + error.y, -85f, 85f);

            float quick = Quickness[_skill] * effort, fastest = Fastest[_skill] * effort;
            _yawSpeed += (quick * quick * Mathf.DeltaAngle(_yaw, wantYaw) - 2f * Damping * quick * (_yawSpeed - swing)) * dt;
            _pitchSpeed += (quick * quick * (wantPitch - _pitch) - 2f * Damping * quick * _pitchSpeed) * dt;
            _yawSpeed = Mathf.Clamp(_yawSpeed, -fastest, fastest);
            _pitchSpeed = Mathf.Clamp(_pitchSpeed, -fastest * 0.6f, fastest * 0.6f);
            _yaw = Mathf.Repeat(_yaw + _yawSpeed * dt, 360f);
            _pitch = Mathf.Clamp(_pitch + _pitchSpeed * dt, -88f, 88f);
        }

        /// <summary>Usually near nought, seldom beyond two: a bell curve, near enough.</summary>
        float Bell() => (_random.NextSigned() + _random.NextSigned() + _random.NextSigned());
    }
}
