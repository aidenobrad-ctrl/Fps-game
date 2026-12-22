using System.Collections.Generic;
using UnityEngine;
using Recoil.Shared.Loadouts;
using Recoil.Shared.Match;
using Recoil.Shared.Movement;
using Recoil.Shared.Simulation;
using Recoil.Shared.Weapons;

namespace Recoil.Server.Bots
{
    /// <summary>
    /// Decides what a bot presses each tick. A bot plays by the same rules as a person: it
    /// produces an input command, and the server simulates that exactly as it would one sent
    /// over the network. It cannot move faster, see through walls or aim perfectly; how well
    /// it plays comes from how long it takes to notice things and how good its hand is
    /// (<see cref="BotAim"/>).
    ///
    /// What it does, roughly:
    ///   sees an enemy       walks on until it has taken them in, turns to them, shoots when it
    ///                       thinks it is on them; stands, strafes, crouches or closes in, and
    ///                       changes its mind now and then
    ///   loses them          keeps its gun on where they were, and goes to look
    ///   gets shot           flinches, and turns roughly towards where it came from
    ///   sees nobody         heads for the objective (a zone that is not its team's, or the
    ///                       hardpoint), or else for where it guesses an enemy is, running for a
    ///                       while and walking for a while, and glancing about as it goes
    ///   out of ammunition   reloads, or switches to something that still has some
    ///
    /// No two are quite alike: each has its own nerve and its own steadiness.
    /// </summary>
    public sealed class BotBrain
    {
        // Per skill: easy, normal, hard.
        /// <summary>From somebody coming into view to doing something about it.</summary>
        static readonly float[] ReactionSeconds = { 0.75f, 0.48f, 0.24f };
        static readonly float[] ViewDegrees = { 48f, 55f, 64f };
        /// <summary>How much of the weapon's kick it pulls back against.</summary>
        static readonly float[] RecoilControl = { 0.3f, 0.55f, 0.85f };
        /// <summary>How far out its idea of where an enemy is can be, when it goes looking for one.</summary>
        static readonly float[] GuessMetres = { 13f, 9f, 6f };
        /// <summary>How much of a fight it spends moving from side to side.</summary>
        static readonly float[] Strafes = { 0.25f, 0.5f, 0.75f };

        enum Footwork
        {
            Stand,
            Strafe,
            Crouch,
            Push,
        }

        const float SightRange = 70f;
        const float MemorySeconds = 4f;
        const int LongAgo = -1000000;

        readonly int _skill;
        readonly BotAim _aim;
        /// <summary>0 hangs back and hides, 1 runs in.</summary>
        readonly float _nerve;
        DeterministicRandom _random;

        readonly List<Vector3> _path = new List<Vector3>(32);
        int _pathIndex;
        Vector3 _goal;
        bool _hasGoal;
        int _repathTick;

        int _targetId = -1;
        bool _targetVisible;
        int _targetSeenTick = LongAgo;
        Vector3 _lastSeen;
        int _reactionTick;
        int _emptyTick = int.MinValue;
        bool _engaged;
        int _engagedId = -1, _engagedTick;

        Footwork _footwork;
        int _footworkUntil, _hopUntil;
        int _strafeSign = 1;
        int _strafeStart, _strafeUntil;

        // Between fights: where its eyes are, whether it is in a hurry, and what it is making for.
        float _glance, _glanceTilt;
        bool _glancing, _hurrying = true;
        int _glanceTick, _hurryTick, _wakeTick;
        Vector3 _heading = Vector3.forward;
        Vector3 _guess;
        int _guessOf = -1, _guessTick;
        readonly List<Vector3> _probe = new List<Vector3>(32);
        float _postAngle, _postReach = 0.5f;
        int _postTick;

        int _nextUtilityTick;

        int _hurtBy = -1;
        bool _hurtFresh;
        int _hurtTick = LongAgo;
        Vector3 _hurtFrom;

        // Cover: a spot the current threat cannot see, looked for when hurt or reloading.
        Vector3 _cover;
        bool _hasCover;
        int _coverCheckTick, _coverUntil, _coverSince, _boldUntil;
        // Callouts: when this bot last told its team anything, and whom it last reported.
        int _lastCalloutTick = -1000000;
        int _calledTarget = -1;

        Vector3 _stuckFrom;
        int _stuckCheckTick;
        int _stuckCount;
        int _unstickUntil;

        public BotBrain(int skill, uint seed)
        {
            _skill = Mathf.Clamp(skill, 0, 2);
            _random = new DeterministicRandom(seed | 1u);
            _aim = new BotAim(_skill, DeterministicRandom.Combine(seed, 0xA13u));
            _nerve = _random.NextFloat();
        }

        public int Skill => _skill;
        /// <summary>The enemy it is fighting, or -1.</summary>
        public int TargetId => _targetVisible ? _targetId : -1;
        /// <summary>The points it is walking through.</summary>
        public IReadOnlyList<Vector3> Path => _path;

        static int Ticks(float seconds) => Mathf.CeilToInt(seconds * SimConstants.TickRate);

        /// <summary>Placed in the world: forget the last life.</summary>
        public void Spawned(GameServer server, ServerPlayer self)
        {
            _aim.Face(self.State.Motor.Yaw, 0f);
            _heading = AimMath.YawForward(self.State.Motor.Yaw);
            _engaged = false;
            _engagedId = -1;
            _guessOf = -1;
            _glancing = false;
            // A moment to get its bearings, a different one for each.
            _wakeTick = server.Tick + Ticks(0.2f + 0.8f * _random.NextFloat());
            _glanceTick = _wakeTick + Ticks(1f + 2f * _random.NextFloat());
            _path.Clear();
            _hasGoal = false;
            _targetId = -1;
            _targetVisible = false;
            _hurtBy = -1;
            _hasCover = false;
            _coverUntil = _boldUntil = 0;
            _stuckCount = 0;
            _stuckFrom = self.State.Motor.Position;
            _stuckCheckTick = server.Tick + 45;
            _repathTick = server.Tick;
        }

        /// <summary>Someone hurt it. It will look their way.</summary>
        public void HurtBy(int attackerId)
        {
            _hurtBy = attackerId;
            _hurtFresh = true;
        }

        // ------------------------------------------------------------------ each tick

        public PlayerInputCmd Think(GameServer server, ServerPlayer self)
        {
            int tick = server.Tick;
            if (_hurtFresh)
            {
                _hurtFresh = false;
                if (tick - _hurtTick > Ticks(0.25f)) _aim.Flinch();
                // It hears roughly where that came from.
                if (Attacker(server) is ServerPlayer shooter && (tick - _hurtTick > Ticks(1f)))
                    _hurtFrom = shooter.State.Motor.Position + new Vector3(_random.NextSigned(), 0f, _random.NextSigned()) * 2.5f;
                _hurtTick = tick;
            }

            MotorState motor = self.Sim.Motor.State;
            Vector3 feet = motor.Position;
            Vector3 eye = motor.EyePosition;
            var cmd = new PlayerInputCmd();

            ServerPlayer target = Perceive(server, self, eye, tick);
            float distance = target != null ? Vector3.Distance(feet, target.State.Motor.Position) : 0f;

            WeaponSimulator weapon = self.Sim.ActiveWeapon;
            WeaponClass weaponClass = self.Sim.ActiveBuild.Weapon.weaponClass;
            FireMode mode = weapon.Stats.fireMode;

            // In sight, and taken in: until then it carries on with what it was doing.
            bool engaged = target != null && _targetVisible && tick >= _reactionTick;
            ManageWeapons(self, ref cmd, weapon, engaged, tick);
            if (engaged && (!_engaged || _engagedId != target.Id))
            {
                _aim.Notice(eye, AimPoint(target, weapon.Stats, eye, distance));
                _engagedId = target.Id;
                _engagedTick = tick;
                _footworkUntil = tick;
            }
            _engaged = engaged;

            // ---- where to go
            bool climbing = false;
            Vector3 moveDirection = Vector3.zero;
            float moveSpeed = 1f;

            bool covering = WantsCover(self, weapon, engaged, tick);
            if (covering && target != null && tick >= _coverCheckTick)
            {
                _coverCheckTick = tick + Ticks(0.75f);
                _hasCover = FindCover(server, target.State.Motor.EyePosition, feet, out _cover);
                if (_hasCover) _coverUntil = Mathf.Max(_coverUntil, tick + Ticks(2.5f));
            }
            covering &= _hasCover;

            if (tick < _wakeTick && !engaged)
            {
                moveSpeed = 0f;
            }
            else if (covering)
            {
                // Back off to cover, still shooting if there is a shot; once there, crouch and wait it out.
                moveDirection = FollowPath(server, feet, _cover, tick, 0.4f, out climbing);
                if (Flat(_cover - feet).magnitude < 0.7f)
                {
                    moveDirection = Vector3.zero;
                    if (!engaged) cmd.Buttons |= InputButtons.Crouch;
                }
            }
            else if (engaged)
            {
                float preferred = PreferredRange(weaponClass);
                Decide(weaponClass, distance, preferred, tick);
                if (_footwork == Footwork.Push || distance > preferred + 14f) moveDirection = FollowPath(server, feet, target.State.Motor.Position, tick, 0.5f, out climbing);
                else if (_footwork == Footwork.Strafe) moveDirection = Strafe(feet, target.State.Motor.Position, distance, preferred, tick, self);
                else if (_footwork == Footwork.Crouch) cmd.Buttons |= InputButtons.Crouch;
                if (tick < _hopUntil) cmd.Buttons |= InputButtons.Jump;
            }
            else
            {
                Vector3 goal = PickGoal(server, self, feet, tick);
                moveDirection = FollowPath(server, feet, goal, tick, 1.5f, out climbing);
                if (moveDirection.sqrMagnitude < 0.01f && _hasGoal && Flat(goal - feet).magnitude < 1.2f) moveSpeed = 0f;
            }

            Unstick(self, feet, moveDirection, tick, ref cmd);

            // ---- where to look, and whether to shoot
            bool careful = false;
            if (engaged && !climbing)
            {
                Vector3 velocity = target.State.Motor.Velocity;
                velocity.y *= 0.5f;
                bool shoot = _aim.Track(eye, AimPoint(target, weapon.Stats, eye, distance), velocity, distance, mode, weapon.State.ChargeAmount >= 0.95f);
                if (shoot && InRange(weapon.Stats, weaponClass, distance)) cmd.Buttons |= InputButtons.Fire;

                // Up to the eye once it has turned to them, unless they are right there.
                if (distance > 8f + 5f * _nerve && tick > _engagedTick + Ticks(0.18f) && weaponClass != WeaponClass.Shotgun &&
                    weaponClass != WeaponClass.Melee && weaponClass != WeaponClass.Launcher)
                    cmd.Buttons |= InputButtons.Ads;

                MaybeThrow(self, ref cmd, distance, tick);
            }
            else if (climbing)
            {
                _aim.LookAt(eye, eye + moveDirection * 10f, 1f);
            }
            else if (_hurtBy >= 0 && !engaged && tick - _hurtTick < Ticks(1.6f) && Attacker(server) != null)
            {
                // (It takes a moment to turn round.)
                if (tick - _hurtTick > Ticks(ReactionSeconds[_skill] * 0.45f)) _aim.LookAt(eye, _hurtFrom + Vector3.up * 1.4f, 1f);
            }
            else if (target != null && tick - _targetSeenTick < Ticks(2.6f) && !_targetVisible)
            {
                // Gone behind something: the gun stays on the place, and the finger is a little late to stop.
                careful = true;
                if (_aim.Lost(mode) && tick - _targetSeenTick < Ticks(0.45f) && weapon.State.Phase != WeaponPhase.Reloading) cmd.Buttons |= InputButtons.Fire;
                _aim.LookAt(eye, _lastSeen + Vector3.up * 1.35f, 0.8f);
            }
            else
            {
                _aim.Relax();
                LookAbout(eye, feet, moveDirection, moveSpeed > 0f, tick);
            }

            // ---- move, relative to where it is looking
            cmd.Yaw = _aim.Yaw;
            cmd.Pitch = _aim.Pitch;
            if (engaged)
            {
                // Pull against the kick, as a player does with the mouse.
                Vector2 recoil = weapon.State.RecoilCurrent * RecoilControl[_skill];
                cmd.Yaw -= recoil.x;
                cmd.Pitch = Mathf.Clamp(cmd.Pitch + recoil.y, -89f, 89f);
            }
            if (moveDirection.sqrMagnitude > 0.01f && moveSpeed > 0f)
            {
                _heading = moveDirection;
                float yaw = _aim.Yaw * Mathf.Deg2Rad;
                var forward = new Vector3(Mathf.Sin(yaw), 0f, Mathf.Cos(yaw));
                var right = new Vector3(forward.z, 0f, -forward.x);
                cmd.Move = new Vector2(Vector3.Dot(moveDirection, right), Vector3.Dot(moveDirection, forward)) * moveSpeed;

                if (climbing)
                {
                    cmd.Buttons |= InputButtons.Jump;
                    if (cmd.Move.y > 0.5f) cmd.Move = new Vector2(0f, 1f);
                }
                else if (!engaged && !careful && Hurrying(tick) && cmd.Move.y > 0.8f && RemainingPath(feet) > 6f)
                {
                    cmd.Buttons |= InputButtons.Sprint;
                }
            }
            return cmd;
        }

        /// <summary>What its feet do in a fight, thought over every second or two.</summary>
        void Decide(WeaponClass weaponClass, float distance, float preferred, int tick)
        {
            if (weaponClass == WeaponClass.Melee)
            {
                _footwork = Footwork.Push;
                return;
            }
            if (tick < _footworkUntil) return;
            _footworkUntil = tick + Ticks(0.8f + 1.5f * _random.NextFloat());
            float roll = _random.NextFloat();
            float push = distance > preferred + 4f ? 0.25f + 0.45f * _nerve : 0f;
            float crouch = distance > 12f ? 0.16f : 0.04f;
            float strafe = Strafes[_skill] * (weaponClass == WeaponClass.Sniper ? 0.4f : 1f);
            _footwork = roll < push ? Footwork.Push : roll < push + crouch ? Footwork.Crouch : roll < push + crouch + strafe ? Footwork.Strafe : Footwork.Stand;
            // Up close, some jump about.
            if (_footwork == Footwork.Strafe && distance < 9f && _random.NextFloat() < 0.12f * _skill) _hopUntil = tick + 4;
        }

        /// <summary>It runs for a while and walks for a while.</summary>
        bool Hurrying(int tick)
        {
            if (tick >= _hurryTick)
            {
                _hurrying = !_hurrying;
                _hurryTick = tick + Ticks(_hurrying ? 2.5f + 4f * _random.NextFloat() : (0.7f + 1.8f * _random.NextFloat()) * (1.3f - 0.6f * _nerve));
            }
            return _hurrying;
        }

        /// <summary>
        /// Its eyes as it goes: on the way a few steps ahead, not on its next step, with a look to
        /// one side now and then. Standing somewhere, it looks round.
        /// </summary>
        void LookAbout(Vector3 eye, Vector3 feet, Vector3 moveDirection, bool moving, int tick)
        {
            moving &= moveDirection.sqrMagnitude > 0.01f;
            if (tick >= _glanceTick)
            {
                _glancing = !_glancing;
                float side = _random.NextFloat() < 0.5f ? -1f : 1f;
                if (!_glancing)
                {
                    _glance = side * 6f * _random.NextFloat();
                    _glanceTilt = 0f;
                    _glanceTick = tick + Ticks((moving ? 1.4f : 0.5f) + 2.6f * _random.NextFloat());
                }
                else
                {
                    _glance = side * (moving ? 25f + 45f * _random.NextFloat() : 40f + 110f * _random.NextFloat());
                    _glanceTilt = 0.12f * _random.NextSigned();
                    _glanceTick = tick + Ticks((moving ? 0.4f : 0.9f) + 0.7f * _random.NextFloat());
                }
            }

            Vector3 ahead = moving ? Flat(PointAhead(feet, 5f) - feet) : _heading;
            if (ahead.sqrMagnitude < 0.04f) ahead = moving ? moveDirection : _heading;
            LookAlong(eye, ahead, _glance);
        }

        void LookAlong(Vector3 eye, Vector3 way, float aside)
        {
            if (way.sqrMagnitude < 1e-4f) return;
            way = way.normalized;
            float radians = aside * Mathf.Deg2Rad, cos = Mathf.Cos(radians), sin = Mathf.Sin(radians);
            var turned = new Vector3(way.x * cos + way.z * sin, _glancing ? _glanceTilt : -0.02f, way.z * cos - way.x * sin);
            _aim.LookAt(eye, eye + turned * 10f, _glancing ? 0.6f : 0.4f);
        }

        /// <summary>Where its path will have taken it this many metres on.</summary>
        Vector3 PointAhead(Vector3 feet, float metres)
        {
            Vector3 at = feet;
            for (int i = _pathIndex; i < _path.Count; i++)
            {
                Vector3 step = _path[i] - at;
                float length = Flat(step).magnitude;
                if (length >= metres) return at + step * (metres / Mathf.Max(length, 0.01f));
                metres -= length;
                at = _path[i];
            }
            return at;
        }

        // ------------------------------------------------------------------ seeing

        ServerPlayer Perceive(GameServer server, ServerPlayer self, Vector3 eye, int tick)
        {
            ServerPlayer current = _targetId >= 0 ? server.Players[_targetId] : null;
            if (current != null && !IsEnemy(server, self, current)) current = null;

            // Looking properly takes a few line-of-sight checks, so it happens every few ticks.
            if ((tick + self.Id) % 3 != 0)
            {
                if (current == null) _targetVisible = false;
                return current;
            }

            ServerPlayer best = null;
            float bestScore = float.MaxValue, bestAside = 0f, bestDistance = 0f;
            Vector3 forward = AimMath.Direction(_aim.Yaw, _aim.Pitch);
            foreach (ServerPlayer other in server.Players)
            {
                if (other == null || !IsEnemy(server, self, other)) continue;
                Vector3 chest = other.State.Motor.Position + Vector3.up * 1.3f;
                Vector3 toward = chest - eye;
                float distance = toward.magnitude;
                if (distance > SightRange) continue;

                float aside = Vector3.Angle(forward, toward);
                bool noticed = distance < 3f || (other.Id == _hurtBy && tick - _hurtTick < Ticks(1.5f)) ||
                               (other.Id == _targetId && tick - _targetSeenTick < Ticks(1f)) ||
                               aside < ViewDegrees[_skill];
                if (!noticed) continue;
                if (Physics.Linecast(eye, chest, GameLayers.WorldMask, QueryTriggerInteraction.Ignore)) continue;

                float score = distance - (other.Id == _targetId ? 8f : 0f) - (other.Id == _hurtBy ? 5f : 0f);
                if (score >= bestScore) continue;
                bestScore = score;
                bestAside = aside;
                bestDistance = distance;
                best = other;
            }

            if (best != null)
            {
                if (best.Id != _targetId || !_targetVisible)
                {
                    // Longer for somebody off to the side or far away; hardly any for who has just ducked out of sight.
                    bool expected = best.Id == _targetId && tick - _targetSeenTick < Ticks(2f);
                    float seconds = ReactionSeconds[_skill] * (0.8f + _random.NextFloat() * 0.5f) * (expected ? 0.4f : 1f + 0.5f * Mathf.Clamp01(bestAside / 60f) + 0.4f * Mathf.Clamp01(bestDistance / 50f));
                    _reactionTick = tick + Ticks(seconds);
                    if (!expected) CallOut(server, self, best, tick);
                }
                _targetId = best.Id;
                _targetVisible = true;
                _targetSeenTick = tick;
                _lastSeen = best.State.Motor.Position;
                return best;
            }

            _targetVisible = false;
            if (current != null && tick - _targetSeenTick < Ticks(MemorySeconds)) return current;
            _targetId = -1;
            return null;
        }

        static bool IsEnemy(GameServer server, ServerPlayer self, ServerPlayer other) =>
            other != self && other.Alive && (!server.Settings.TeamBased || other.Team != self.Team);

        ServerPlayer Attacker(GameServer server) => _hurtBy >= 0 && _hurtBy < server.Players.Count ? server.Players[_hurtBy] : null;

        // ------------------------------------------------------------------ aiming and shooting

        Vector3 AimPoint(ServerPlayer target, WeaponStats stats, Vector3 eye, float distance)
        {
            MotorState motor = target.State.Motor;
            // Hard bots go for the upper chest, the others centre mass.
            Vector3 point = motor.Position + Vector3.up * (_skill == 2 ? motor.EyeHeight * 0.85f : motor.EyeHeight * 0.75f);

            if (stats.ballistics != BallisticsType.Hitscan && stats.projectileSpeed > 0f)
            {
                float time = Mathf.Min(distance / stats.projectileSpeed, 1.5f);
                Vector3 velocity = motor.Velocity;
                velocity.y = 0f;
                point += velocity * time * (0.5f + 0.25f * _skill);
                point.y += 0.5f * stats.projectileGravity * time * time;
            }
            return point;
        }

        static bool InRange(WeaponStats stats, WeaponClass weaponClass, float distance)
        {
            if (weaponClass == WeaponClass.Melee) return distance <= stats.meleeRange + 0.4f;
            if (weaponClass == WeaponClass.Shotgun) return distance <= Mathf.Max(stats.falloffEnd * 1.3f, 10f);
            return distance <= stats.maxRange;
        }

        static float PreferredRange(WeaponClass weaponClass)
        {
            switch (weaponClass)
            {
                case WeaponClass.Melee: return 1.4f;
                case WeaponClass.Shotgun: return 6f;
                case WeaponClass.Smg: return 11f;
                case WeaponClass.Pistol: return 13f;
                case WeaponClass.Special: return 13f;
                case WeaponClass.Launcher: return 16f;
                case WeaponClass.Marksman: return 24f;
                case WeaponClass.Sniper: return 30f;
                default: return 18f;
            }
        }

        void ManageWeapons(ServerPlayer self, ref PlayerInputCmd cmd, WeaponSimulator weapon, bool engaged, int tick)
        {
            PlayerSimulation sim = self.Sim;
            int active = sim.Inventory.ActiveIndex;
            bool melee = sim.ActiveBuild.Weapon.weaponClass == WeaponClass.Melee;
            WeaponState state = weapon.State;

            if (!melee && state.AmmoInMagazine == 0)
            {
                // It clicks before it knows.
                if (_emptyTick == int.MinValue) _emptyTick = tick;
                if (tick - _emptyTick < Ticks(0.3f)) return;
                bool reserve = state.AmmoReserve > 0 || weapon.InfiniteReserve;
                if (reserve && !engaged)
                {
                    cmd.Buttons |= InputButtons.Reload;
                    return;
                }
                // Empty in a fight, or nothing left at all: draw something else.
                int other = BestOtherSlot(sim, active);
                if (other >= 0) cmd.SelectSlot = (byte)(other + 1);
                else if (reserve) cmd.Buttons |= InputButtons.Reload;
                return;
            }

            _emptyTick = int.MinValue;
            if (engaged || tick - _targetSeenTick < Ticks(0.8f)) return;

            // Between fights: top up, and go back to the main weapon.
            if (!melee && state.AmmoInMagazine < weapon.Stats.magazineSize * 0.5f && (state.AmmoReserve > 0 || weapon.InfiniteReserve))
            {
                cmd.Buttons |= InputButtons.Reload;
                return;
            }
            if (active != 0 && sim.GetWeapon(0) != null && HasAmmo(sim.GetWeapon(0)) && state.Phase != WeaponPhase.Reloading)
                cmd.SelectSlot = 1;
        }

        static int BestOtherSlot(PlayerSimulation sim, int active)
        {
            for (int slot = 0; slot < sim.SlotCount; slot++)
            {
                if (slot == active) continue;
                WeaponSimulator candidate = sim.GetWeapon(slot);
                if (candidate != null && HasAmmo(candidate)) return slot;
            }
            return -1;
        }

        static bool HasAmmo(WeaponSimulator weapon) =>
            weapon.Stats.magazineSize == 0 || weapon.State.AmmoInMagazine > 0 || weapon.State.AmmoReserve > 0 || weapon.InfiniteReserve;

        void MaybeThrow(ServerPlayer self, ref PlayerInputCmd cmd, float distance, int tick)
        {
            if (_skill == 0 || tick < _nextUtilityTick || distance < 8f || distance > 24f) return;
            UtilityBelt belt = self.Sim.Belt;
            if (belt.SlotCount == 0 || belt.GetItem(0) == null || belt.GetState(0).Charges <= 0) return;
            if (_random.NextFloat() > 0.005f) return;
            cmd.Buttons |= InputButtons.Utility1;
            _nextUtilityTick = tick + Ticks(8f);
        }

        // ------------------------------------------------------------------ moving

        /// <summary>The way to go this tick to follow a path to <paramref name="goal"/>, finding a new one when it is due.</summary>
        Vector3 FollowPath(GameServer server, Vector3 feet, Vector3 goal, int tick, float repathSeconds, out bool climbing)
        {
            climbing = false;
            if (!_hasGoal || tick >= _repathTick || Flat(goal - _goal).sqrMagnitude > 9f)
            {
                _goal = goal;
                _hasGoal = true;
                _repathTick = tick + Ticks(repathSeconds * (0.8f + _random.NextFloat() * 0.4f));
                _pathIndex = 0;
                if (!server.Nav.FindPath(feet, goal, _path)) _path.Clear();
            }

            while (_pathIndex < _path.Count && Flat(_path[_pathIndex] - feet).magnitude < 0.45f) _pathIndex++;
            if (_pathIndex >= _path.Count) return Vector3.zero;

            Vector3 next = _path[_pathIndex];
            Vector3 toward = Flat(next - feet);
            float rise = next.y - feet.y;
            climbing = rise > NavGrid.StepHeight && toward.magnitude < 1.6f;
            return toward.normalized;
        }

        float RemainingPath(Vector3 feet) => Length(feet, _path, _pathIndex);

        static float Length(Vector3 from, List<Vector3> path, int first = 0)
        {
            float total = 0f;
            for (int i = first; i < path.Count; i++)
            {
                total += Flat(path[i] - from).magnitude;
                from = path[i];
            }
            return total;
        }

        /// <summary>Side to side while fighting, closing in or backing off to stay at a comfortable range.</summary>
        Vector3 Strafe(Vector3 feet, Vector3 enemy, float distance, float preferred, int tick, ServerPlayer self)
        {
            // A new direction now and then, and straight away on running into something.
            bool blocked = self.State.Motor.HorizontalSpeed < 0.3f && tick - _strafeStart > Ticks(0.3f);
            if (tick >= _strafeUntil || blocked)
            {
                _strafeSign = blocked ? -_strafeSign : _random.NextFloat() < 0.5f ? -1 : 1;
                _strafeStart = tick;
                _strafeUntil = tick + Ticks(0.5f + _random.NextFloat() * 0.9f);
            }
            Vector3 toward = Flat(enemy - feet).normalized;
            var side = new Vector3(toward.z, 0f, -toward.x) * _strafeSign;
            float approach = distance > preferred + 1f ? 0.5f : distance < preferred - 3f ? -0.6f : 0f;
            return (side + toward * approach).normalized;
        }

        /// <summary>What to head for when there is nobody to shoot.</summary>
        Vector3 PickGoal(GameServer server, ServerPlayer self, Vector3 feet, int tick)
        {
            // Somewhere an enemy was just seen.
            if (_targetId >= 0 && tick - _targetSeenTick < Ticks(MemorySeconds)) return _lastSeen;

            MatchSettings settings = server.Settings;
            ArenaLayout arena = server.Arena;
            if (settings.mode == GameModeKind.Hardpoint && server.Match.ActiveZone >= 0 && server.Match.ActiveZone < arena.Hardpoints.Length)
                return Post(arena.Hardpoints[server.Match.ActiveZone], tick);

            if (settings.mode == GameModeKind.Domination && arena.Zones.Length > 0)
            {
                // The nearest zone that is not ours yet, or that is being taken from us.
                int best = -1;
                float bestDistance = float.MaxValue;
                for (int z = 0; z < arena.Zones.Length && z < server.Mode.ZoneCount; z++)
                {
                    ZoneState zone = server.Mode.Zones[z];
                    bool wanted = zone.Owner != self.Team || (zone.Capturer != Teams.None && zone.Capturer != self.Team) || zone.Contested;
                    if (!wanted) continue;
                    // Spread out: each bot leans towards a different zone.
                    float distance = Flat(arena.Zones[z].Center - feet).magnitude + ((z + self.Id) % 3) * 6f;
                    if (distance >= bestDistance) continue;
                    bestDistance = distance;
                    best = z;
                }
                if (best >= 0) return Post(arena.Zones[best], tick);
            }

            // Where a teammate last saw someone.
            if (server.Sightings.Latest(self.Team, tick, Ticks(5f), feet, out Vector3 reported)) return reported;

            // Otherwise go looking for the nearest enemy, with only a rough idea of where that is.
            ServerPlayer nearest = null;
            float nearestDistance = float.MaxValue;
            foreach (ServerPlayer other in server.Players)
            {
                if (other == null || !IsEnemy(server, self, other)) continue;
                float distance = Flat(other.State.Motor.Position - feet).sqrMagnitude;
                if (distance >= nearestDistance) continue;
                nearestDistance = distance;
                nearest = other;
            }
            if (nearest != null) return Guess(server, nearest, feet, tick);

            // Nobody about: wander.
            if (_hasGoal && Flat(_goal - feet).magnitude > 2f) return _goal;
            ArenaSpawn[] spots = arena.FreeSpawns;
            return spots.Length > 0 ? spots[(int)(_random.NextUInt() % (uint)spots.Length)].Position : feet;
        }

        /// <summary>Somewhere about where an enemy is. It sticks to that until it has been there, or some time has gone by.</summary>
        Vector3 Guess(GameServer server, ServerPlayer enemy, Vector3 feet, int tick)
        {
            if (_guessOf == enemy.Id && tick < _guessTick && Flat(_guess - feet).magnitude > 2f) return _guess;
            Vector3 there = enemy.State.Motor.Position;
            float reach = GuessMetres[_skill] * Mathf.Clamp(Flat(there - feet).magnitude / 25f, 0.35f, 1.2f);
            _guessOf = enemy.Id;
            _guessTick = tick + Ticks(4f + 3f * _random.NextFloat());
            for (int i = 0; i < 3; i++)
            {
                Vector3 spot = there + new Vector3(_random.NextSigned(), 0f, _random.NextSigned()) * reach;
                if (!server.Nav.TryGetHeight(spot, out float height) || Mathf.Abs(height - there.y) > 4f) continue;
                spot.y = height;
                if (!server.Nav.FindPath(feet, spot, _probe)) continue;
                return _guess = spot;
            }
            return _guess = there;
        }

        // ------------------------------------------------------------------ cover and callouts

        /// <summary>Hurt badly, or caught reloading, with someone to hide from: time to find cover. It stays a while once there.</summary>
        bool WantsCover(ServerPlayer self, WeaponSimulator weapon, bool engaged, int tick)
        {
            if (_skill == 0 || _nerve > 0.75f) return false;      // easy bots, and the brave, stand and fight
            // Nobody hides for ever.
            if (tick < _boldUntil) return false;
            if (tick < _coverUntil)
            {
                if (tick - _coverSince < Ticks(4f + 4f * (1f - _nerve))) return true;
                _boldUntil = tick + Ticks(5f);
                _coverUntil = 0;
                return false;
            }
            _coverSince = tick;
            bool recentlyHurt = tick - _hurtTick <= Ticks(1.5f);
            if (!engaged && !recentlyHurt) return false;
            bool hurt = self.Vitals.Max > 0f && self.Vitals.Current / self.Vitals.Max < 0.4f;
            bool reloading = weapon.State.Phase == WeaponPhase.Reloading || weapon.State.AmmoInMagazine == 0;
            return hurt || reloading;
        }

        /// <summary>
        /// The nearest walkable spot, a few metres away, that the threat cannot see a standing
        /// body at. Rings of candidates round the bot, nearest first; the first hidden one wins.
        /// </summary>
        bool FindCover(GameServer server, Vector3 threatEye, Vector3 feet, out Vector3 cover)
        {
            Vector3 away = Flat(feet - threatEye).normalized;
            foreach (float radius in CoverRadii)
            {
                for (int i = 0; i < 12; i++)
                {
                    // Start with the directions away from the threat.
                    float angle = (i % 2 == 0 ? 1 : -1) * ((i + 1) / 2) * 30f;
                    Vector3 basis = away.sqrMagnitude > 0.01f ? away : Vector3.forward;
                    float radians = angle * Mathf.Deg2Rad, cos = Mathf.Cos(radians), sin = Mathf.Sin(radians);
                    var direction = new Vector3(basis.x * cos + basis.z * sin, 0f, basis.z * cos - basis.x * sin);
                    Vector3 spot = feet + direction * radius;
                    if (!server.Nav.TryGetHeight(spot, out float height) || Mathf.Abs(height - feet.y) > 1.5f) continue;
                    spot.y = height;
                    if (!Physics.Linecast(threatEye, spot + Vector3.up * 1.2f, GameLayers.WorldMask, QueryTriggerInteraction.Ignore)) continue;
                    // Somewhere it can get to, without going the long way round: there are hidden places over the outer wall too.
                    if (!server.Nav.FindPath(feet, spot, _probe) || Length(feet, _probe) > radius * 1.8f + 1.5f) continue;
                    cover = spot;
                    return true;
                }
            }
            cover = feet;
            return false;
        }

        static readonly float[] CoverRadii = { 2.5f, 4f, 6f, 8f };

        /// <summary>
        /// Tells the team about an enemy just spotted: teammate bots head that way, and people on
        /// the team get a short line in team chat, at most every so often.
        /// </summary>
        void CallOut(GameServer server, ServerPlayer self, ServerPlayer enemy, int tick)
        {
            if (!server.Settings.TeamBased) return;
            Vector3 where = enemy.State.Motor.Position;
            server.Sightings.Report(self.Team, where, tick);
            if (enemy.Id == _calledTarget && tick - _lastCalloutTick < Ticks(20f)) return;
            if (tick - _lastCalloutTick < Ticks(12f)) return;
            _lastCalloutTick = tick;
            _calledTarget = enemy.Id;
            server.SayToTeam(self, "Enemy " + server.Arena.PlaceName(where));
        }

        /// <summary>A place to stand in a zone, a new one every so often.</summary>
        Vector3 Post(in ArenaZone zone, int tick)
        {
            if (tick >= _postTick)
            {
                _postTick = tick + Ticks(3f + 5f * _random.NextFloat());
                _postAngle = _random.NextFloat() * 2f * Mathf.PI;
                _postReach = 0.15f + 0.5f * _random.NextFloat();
            }
            return zone.Center + new Vector3(Mathf.Cos(_postAngle), 0f, Mathf.Sin(_postAngle)) * zone.Radius * _postReach;
        }

        /// <summary>Notices when it has been trying to move without getting anywhere, and tries something else.</summary>
        void Unstick(ServerPlayer self, Vector3 feet, Vector3 moveDirection, int tick, ref PlayerInputCmd cmd)
        {
            if (tick < _unstickUntil) cmd.Buttons |= InputButtons.Jump;
            if (tick < _stuckCheckTick) return;
            _stuckCheckTick = tick + 45;

            bool trying = moveDirection.sqrMagnitude > 0.01f;
            if (trying && Flat(feet - _stuckFrom).magnitude < 0.4f)
            {
                _stuckCount++;
                _unstickUntil = tick + 8;
                _repathTick = tick;
                _strafeSign = -_strafeSign;
                if (_stuckCount >= 3)
                {
                    _hasGoal = false;
                    _stuckCount = 0;
                }
            }
            else
            {
                _stuckCount = 0;
            }
            _stuckFrom = feet;
        }

        static Vector3 Flat(Vector3 v) => new Vector3(v.x, 0f, v.z);
    }
}
