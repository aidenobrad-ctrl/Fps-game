using System;
using System.Collections.Generic;
using UnityEngine;
using Recoil.Client.Controls;
using Recoil.Client.Net;
using Recoil.Client.Settings;
using Recoil.Client.Weapons;
using Recoil.Shared.Combat;
using Recoil.Shared.Loadouts;
using Recoil.Shared.Match;
using Recoil.Shared.Movement;
using Recoil.Shared.Net;
using Recoil.Shared.Simulation;
using Recoil.Shared.Weapons;

namespace Recoil.Client.Player
{
    /// <summary>
    /// Drives the local player. Each rendered frame it:
    ///   1. samples input,
    ///   2. runs as many fixed simulation ticks as have come due (movement, utility, the weapon
    ///      in hand, its shots, then projectiles in flight),
    ///   3. presents the result, blending between the last two ticks so motion is smooth at any frame rate.
    ///
    /// It runs in one of two ways.
    ///
    /// Offline (the firing range) this object is the authority: it applies damage itself.
    ///
    /// Online it predicts. The same simulation runs here immediately, so the player never
    /// waits for the server to see themselves move or fire, but nothing it works out counts:
    /// each command also goes to the server, shots are drawn but deal no damage, and hits,
    /// projectiles and health all come back from the server through the <see cref="ClientSession"/>.
    /// </summary>
    [DisallowMultipleComponent]
    [RequireComponent(typeof(CharacterController))]
    public sealed class LocalPlayerController : MonoBehaviour
    {
        const float KillPlaneY = -30f;
        /// <summary>A correction bigger than this is shown at once; smaller ones are eased in.</summary>
        const float SnapDistance = 1.5f;
        /// <summary>How quickly an eased correction is absorbed. Higher is quicker.</summary>
        const float CorrectionEase = 14f;

        PlayerInputReader _input;
        PlayerSimulation _sim;
        ProjectileSystem _projectiles;
        FirstPersonCamera _camera;
        WeaponViewModel _viewModel;
        Loadout _modelsReadyFor;
        ClientSession _session;

        readonly List<HitReport> _reports = new List<HitReport>(8);

        int _tick;
        float _accumulator;
        Vector3 _spawnPosition;
        float _spawnYaw;

        // The last two simulated states, blended for presentation.
        MotorState _previousMotor, _currentMotor;
        Vector2 _previousRecoil, _currentRecoil;
        readonly List<HitClaim> _claims = new List<HitClaim>(8);
        // Where the player is drawn, minus where the simulation has them. Not zero just after
        // the server corrects a prediction: the view then slides to the truth instead of jumping.
        Vector3 _viewError;
        int _faults;
        bool _warnedSecondOpinion;

        /// <summary>The last thing that went wrong in something listening to this player (effects, sound, HUD); empty if nothing has.</summary>
        public string LastFault { get; private set; } = "";

        public PlayerSimulation Simulation => _sim;
        public PlayerMotor Motor => _sim.Motor;
        public MotorState MotorState => _currentMotor;
        public WeaponInventory Inventory => _sim != null ? _sim.Inventory : null;
        public ProjectileSystem Projectiles => _projectiles;
        public Loadout Loadout => _sim.Loadout;
        public UtilityBelt Utilities => _sim.Belt;
        public ClientSession Session => _session;

        /// <summary>The weapon in hand.</summary>
        public WeaponSimulator ActiveWeapon => _sim.ActiveWeapon;
        public WeaponBuild ActiveBuild => _sim.ActiveBuild;
        public int SlotCount => _sim.SlotCount;

        /// <summary>Playing on a server, as opposed to the firing range.</summary>
        public bool Online => _session != null;

        /// <summary>In the world and able to act. Always true offline.</summary>
        public bool Alive => _session == null || _session.LocalAlive;

        /// <summary>How far the current frame sits between the last two ticks, 0..1.</summary>
        public float TickAlpha { get; private set; }

        /// <summary>Where the player's feet are drawn this frame: blended between ticks, like the camera.</summary>
        public Vector3 ViewFeet { get; private set; }

        /// <summary>The eye's height above the feet as drawn this frame (lower while crouched or sliding).</summary>
        public float ViewEyeHeight { get; private set; }

        /// <summary>Where the player is looking this frame, in degrees; positive pitch is down.</summary>
        public float ViewYaw { get; private set; }
        public float ViewPitch { get; private set; }

        /// <summary>False while a menu is open: the player keeps simulating but receives no input.</summary>
        public bool InputEnabled { get; set; } = true;

        /// <summary>Reloads never drain the reserve. Used by the firing range.</summary>
        public bool InfiniteReserve
        {
            get => _sim.InfiniteReserve;
            set => _sim.InfiniteReserve = value;
        }

        /// <summary>Used utility items come back over time. On in the firing range.</summary>
        public bool RechargeUtilities
        {
            get => _sim.RechargeUtilities;
            set => _sim.RechargeUtilities = value;
        }

        // Presentation events. They keep working when the loadout changes, so listeners
        // subscribe once to the player rather than to individual weapons.
        /// <summary>The trigger produced a shot (once per shot, however many pellets).</summary>
        public event Action<WeaponBuild> WeaponFired;
        /// <summary>The path of one bullet or pellet.</summary>
        public event Action<ShotPresentation> ShotFired;
        /// <summary>A projectile was launched: its id, the stats it flies with, and its body and accent colours.</summary>
        public event Action<int, WeaponStats, Color, Color> ProjectileLaunched;
        /// <summary>The wind-up of a utility throw began.</summary>
        public event Action<UtilityDefinition> UtilityThrowStarted;
        /// <summary>A utility item left the hand.</summary>
        public event Action<UtilityDefinition> UtilityThrown;
        /// <summary>A shot (bullet, blast, projectile or swing) damaged at least one target.</summary>
        public event Action ShotLanded;
        public event Action<HitReport> HitConfirmed;
        public event Action<WeaponBuild> ActiveWeaponChanged;
        public event Action LoadoutChanged;
        public event Action ReloadStarted;
        public event Action RoundInserted;
        public event Action ReloadFinished;
        public event Action DryFired;
        public event Action Jumped;
        /// <summary>Argument: how fast the player was falling.</summary>
        public event Action<float> Landed;
        public event Action SlideStarted;
        public event Action MantleStarted;

        /// <param name="session">The connection to play through, or null to play offline.</param>
        public void Initialize(MovementConfig movement, Loadout loadout, ProjectileSystem projectiles,
            FirstPersonCamera playerCamera, WeaponViewModel viewModel, float yaw, ClientSession session = null)
        {
            _camera = playerCamera;
            _viewModel = viewModel;
            _projectiles = projectiles;
            _session = session;
            _spawnPosition = transform.position;
            _spawnYaw = yaw;

            _input = new PlayerInputReader();
            _sim = new PlayerSimulation(GetComponent<CharacterController>(), movement, seed: 0x5EED0000u);

            // The simulation's events carry slot numbers; listeners want the things in those slots.
            _sim.WeaponFired += slot => Raise(WeaponFired, _sim.Loadout.Weapons[slot], "WeaponFired");
            _sim.ReloadStarted += () => Raise(ReloadStarted, "ReloadStarted");
            _sim.RoundInserted += () => Raise(RoundInserted, "RoundInserted");
            _sim.ReloadFinished += () => Raise(ReloadFinished, "ReloadFinished");
            _sim.DryFired += () => Raise(DryFired, "DryFired");
            _sim.ThrowStarted += slot => Raise(UtilityThrowStarted, _sim.Loadout.Utilities[slot], "UtilityThrowStarted");
            _sim.ActiveChanged += _ => OnActiveWeaponChanged();
            _sim.Jumped += () => Raise(Jumped, "Jumped");
            _sim.Landed += impact => Raise(Landed, impact, "Landed");
            _sim.SlideStarted += () => Raise(SlideStarted, "SlideStarted");
            _sim.MantleStarted += () => Raise(MantleStarted, "MantleStarted");
            _sim.LoadoutApplied += () =>
            {
                _previousRecoil = _currentRecoil = Vector2.zero;
                Raise(LoadoutChanged, "LoadoutChanged");
                OnActiveWeaponChanged();
            };

            if (_session == null)
            {
                _projectiles.HitConfirmed += report => Raise(HitConfirmed, report, "HitConfirmed");
                _projectiles.Happened += OnProjectileEvent;
            }
            else
            {
                // Online, projectiles here are pictures of the ones the server is flying.
                _projectiles.VisualOnly = true;
                _session.Attach(_sim);
                _session.PlayerSpawned += OnPlayerSpawned;
                _session.Corrected += OnCorrected;
                _session.HitConfirmed += OnServerHit;
            }

            SetLoadout(loadout, 0);
            Respawn();
        }

        // ------------------------------------------------------------------ loadout

        public WeaponBuild GetBuild(int slot) => _sim.Loadout.Weapons[slot];

        /// <summary>
        /// Replaces everything the player carries. Weapons and utility start full.
        /// Online the server does this when it places the player; do not call it directly.
        /// </summary>
        public void SetLoadout(Loadout loadout, int activeSlot) => _sim.SetLoadout(loadout, activeSlot);

        void OnActiveWeaponChanged()
        {
            if (!ReferenceEquals(_modelsReadyFor, _sim.Loadout))
            {
                // Everything they carry, read now rather than in the middle of a fight.
                _modelsReadyFor = _sim.Loadout;
                foreach (WeaponBuild build in _sim.Loadout.Weapons) ViewModelBuilder.Preload(build);
            }
            _viewModel.Armor = _sim.Loadout.Armor;
            _viewModel.Show(ActiveBuild);
            Raise(ActiveWeaponChanged, ActiveBuild, "ActiveWeaponChanged");
        }

        public void Respawn()
        {
            _input.SetView(_spawnYaw, 0f);
            _sim.Motor.Teleport(_spawnPosition, _spawnYaw, 0f);
            _previousMotor = _currentMotor = _sim.Motor.State;
            _viewError = Vector3.zero;
            _accumulator = 0f;
        }

        void OnDestroy()
        {
            _input?.Dispose();
            if (_session == null) return;
            _session.PlayerSpawned -= OnPlayerSpawned;
            _session.Corrected -= OnCorrected;
            _session.HitConfirmed -= OnServerHit;
        }

        // ------------------------------------------------------------------ online

        /// <summary>The server placed someone. If it was us, start looking the way it faced us.</summary>
        void OnPlayerSpawned(ClientPlayer player, SpawnMessage spawn)
        {
            if (player.Id != _session.PlayerId) return;
            _input.SetView(spawn.Yaw, 0f);
            _previousMotor = _currentMotor = _sim.Motor.State;
            _previousRecoil = _currentRecoil = Vector2.zero;
            _viewError = Vector3.zero;
        }

        /// <summary>The server disagreed with the prediction and the simulation has been put right.</summary>
        void OnCorrected(Vector3 moved)
        {
            _currentMotor = _sim.Motor.State;
            _currentRecoil = _sim.ActiveWeapon.State.RecoilCurrent;
            _previousMotor.Position -= moved;

            // Keep drawing the player where they were and let the difference drain away, unless
            // it is so large that sliding there would look worse than arriving.
            _viewError += moved;
            if (_viewError.sqrMagnitude > SnapDistance * SnapDistance)
            {
                _viewError = Vector3.zero;
                _previousMotor = _currentMotor;
            }
        }

        void OnServerHit(HitMessage hit)
        {
            Raise(HitConfirmed, new HitReport
            {
                Tick = _tick,
                Point = hit.Point,
                Damage = hit.Damage,
                Zone = hit.Zone,
                Killed = hit.Killed,
                Armored = hit.Armored,
                Distance = Vector3.Distance(_currentMotor.EyePosition, hit.Point),
            }, "HitConfirmed");
            Raise(ShotLanded, "ShotLanded");
        }

        // ------------------------------------------------------------------ simulation

        void Update()
        {
            if (_sim == null) return;

            // Everything the server sent since last frame: corrections, spawns, hits.
            double now = Time.realtimeSinceStartupAsDouble;
            if (_session != null) _session.Update(now);

            if (InputEnabled && Alive) _input.SampleFrame(LookScale());

            // Online the clock must not stop for anything: the server is not waiting for us.
            float frame = _session != null ? Time.unscaledDeltaTime : Time.deltaTime;
            _accumulator += Mathf.Min(frame, 0.25f);
            int steps = 0;
            while (_accumulator >= SimConstants.TickDelta)
            {
                if (steps == SimConstants.MaxTicksPerFrame)
                {
                    // Too far behind to catch up; drop the backlog rather than spiral.
                    _accumulator = 0f;
                    break;
                }
                int tick = _tick;
                try
                {
                    Step();
                }
                catch (Exception e)
                {
                    // Whatever went wrong, the clock moves on: the same tick is never run twice.
                    Fault("a simulation tick", e);
                    if (_tick == tick) _tick++;
                }
                _accumulator -= SimConstants.TickDelta;
                steps++;
            }

            if (_session != null) _session.Flush(now);
            else if (_currentMotor.Position.y < KillPlaneY) Respawn();

            _viewError *= Mathf.Exp(-CorrectionEase * frame);
            TickAlpha = Mathf.Clamp01(_accumulator / SimConstants.TickDelta);
            try
            {
                Present(TickAlpha);
            }
            catch (Exception e)
            {
                Fault("drawing the view", e);
            }
        }

        // ------------------------------------------------------------------ keeping going

        // Everything that listens to this player is presentation: effects, sound, the HUD,
        // statistics. None of it may stop the simulation. An event raised through here hands
        // a listener's error to Fault and carries on, so a broken effect costs that effect
        // and nothing else: the shot still lands and the view still turns.

        void Raise(Action listeners, string what)
        {
            if (listeners == null) return;
            try { listeners(); }
            catch (Exception e) { Fault(what, e); }
        }

        void Raise<T>(Action<T> listeners, T value, string what)
        {
            if (listeners == null) return;
            try { listeners(value); }
            catch (Exception e) { Fault(what, e); }
        }

        void Raise<T1, T2, T3, T4>(Action<T1, T2, T3, T4> listeners, T1 a, T2 b, T3 c, T4 d, string what)
        {
            if (listeners == null) return;
            try { listeners(a, b, c, d); }
            catch (Exception e) { Fault(what, e); }
        }

        void Fault(string during, Exception e)
        {
            _faults++;
            LastFault = during + ": " + e.GetType().Name + ": " + e.Message;
            // The first few in full, then one in a hundred: a fault on every shot must not flood the log.
            // A warning, not an error, so the Editor's Error Pause does not stop the game over an effect.
            if (_faults <= 5 || _faults % 100 == 0)
                Debug.LogWarning("Recoil: something failed during " + during + " (" + _faults + " so far). The game carries on without it.\n" + e, this);
        }

        /// <summary>One bit per weapon slot with something in it.</summary>
        int UsableSlots()
        {
            int mask = 0;
            for (int i = 0; i < _sim.SlotCount; i++)
            {
                if (_sim.GetWeapon(i) != null) mask |= 1 << i;
            }
            return mask;
        }

        /// <summary>One fixed simulation tick.</summary>
        void Step()
        {
            const float dt = SimConstants.TickDelta;
            WeaponInventory inventory = _sim.Inventory;
            PlayerInputCmd cmd = InputEnabled && Alive
                ? _input.BuildCmd(_tick, inventory.TargetIndex, inventory.SlotCount, UsableSlots())
                : _input.BuildIdleCmd(_tick);

            if (_session != null)
            {
                if (!_session.LocalAlive)
                {
                    // Out of the round. Nothing of ours to simulate, but the world carries on.
                    _projectiles.Step(_tick++, dt);
                    return;
                }
                cmd = _session.Prepare(cmd);
            }

            _previousMotor = _currentMotor;
            _previousRecoil = _currentRecoil;

            _sim.Step(cmd, dt);
            _currentMotor = _sim.Motor.State;
            _currentRecoil = _sim.ActiveWeapon.State.RecoilCurrent;

            // Shots belong to the weapon that was simulated, which is not necessarily the one
            // now in hand if a switch completed this tick.
            WeaponSimulator fired = _sim.SteppedWeapon;
            int thrown = _sim.Belt.ReleasedSlot;

            if (_session != null)
            {
                if (fired.Shots.Count > 0) DrawPredictedShots(cmd, fired, _sim.SteppedBuild);
                if (thrown >= 0) Raise(UtilityThrown, _sim.Loadout.Utilities[thrown], "UtilityThrown");
                _session.Commit(cmd);
            }
            else
            {
                // Targets move in Update; make sure the physics scene has their latest poses.
                if (fired.Shots.Count > 0 || _projectiles.Live.Count > 0 || thrown >= 0) Physics.SyncTransforms();
                if (fired.Shots.Count > 0) ResolveShots(cmd, fired, _sim.SteppedBuild);
                if (thrown >= 0) ThrowUtility(cmd, _sim.Loadout.Utilities[thrown]);
            }

            _projectiles.Step(_tick, dt);
            _tick++;
        }

        /// <summary>
        /// Online: draws where our bullets went, straight away, and tells the server whom they
        /// were seen to hit. Whether they hurt anyone is for the server to say; projectiles
        /// appear when the server launches them.
        /// </summary>
        void DrawPredictedShots(in PlayerInputCmd cmd, WeaponSimulator weapon, WeaponBuild build)
        {
            Vector3 origin = _currentMotor.EyePosition;
            bool synced = false;
            _claims.Clear();

            for (int i = 0; i < weapon.Shots.Count; i++)
            {
                ShotEvent shot = weapon.Shots[i];
                if (shot.Kind != ShotKind.Bullet) continue;

                if (!synced)
                {
                    Physics.SyncTransforms();
                    synced = true;
                }
                Vector3 direction = AimMath.Direction(cmd.Yaw + shot.AimOffset.x, cmd.Pitch - shot.AimOffset.y);
                HitscanHit end = TraceSeen(origin, direction, weapon.Stats.maxRange);
                bool struckBody = end.Hitbox != null;
                if (end.Hitbox != null && end.Hitbox.Owner is RemoteTarget target)
                {
                    if (_claims.Count < NetMessages.MaxHitClaims)
                        _claims.Add(new HitClaim { Shot = (byte)i, Target = (byte)target.PlayerId, Zone = end.Hitbox.zone });
                    Note(true, end.Hitbox.zone, 0f, end.Distance, false, null);
                }
                else if (!struckBody && ShapeTargets.Trace(origin, direction, end.HasHit ? end.Distance : weapon.Stats.maxRange, null,
                             out IShapeTarget seen, out float at, out HitZone zone) && seen.Owner is RemoteTarget other)
                {
                    // The physics engine saw nobody on this bullet's path; plain geometry says it crossed a player.
                    WarnSecondOpinion(end);
                    if (_claims.Count < NetMessages.MaxHitClaims)
                        _claims.Add(new HitClaim { Shot = (byte)i, Target = (byte)other.PlayerId, Zone = zone });
                    end.HasHit = true;
                    end.Distance = at;
                    end.Point = origin + direction * at;
                    end.Normal = -direction;
                    struckBody = true;
                    Note(true, zone, 0f, at, true, null);
                }
                else
                {
                    Note(false, HitZone.Body, 0f, end.Distance, false, end.HasHit ? end.Collider : null);
                }

                Raise(ShotFired, new ShotPresentation
                {
                    Origin = origin,
                    End = end.Point,
                    Normal = end.Normal,
                    HitWorld = end.HasHit && !struckBody,
                    HitTarget = false,
                    Build = build,
                }, "ShotFired");
            }

            if (_claims.Count > 0) _session.ClaimHits(cmd.Tick, _claims);
        }

        /// <summary>A bullet against the world as drawn here. Like the server's, it passes through teammates.</summary>
        static HitscanHit TraceSeen(Vector3 origin, Vector3 direction, float range)
        {
            float travelled = 0f;
            HitscanHit hit = default;
            for (int step = 0; step < 6; step++)
            {
                hit = Hitscan.Trace(origin + direction * travelled, direction, range - travelled);
                hit.Distance += travelled;
                if (!hit.HasHit || hit.Hitbox == null || !(hit.Hitbox.Owner is RemoteTarget target) || !target.Friendly) return hit;
                travelled = hit.Distance + 0.02f;
                if (travelled >= range) break;
            }
            hit.Hitbox = null;
            return hit;
        }

        void ResolveShots(in PlayerInputCmd cmd, WeaponSimulator weapon, WeaponBuild build)
        {
            WeaponStats stats = weapon.Stats;
            string weaponId = build.Weapon.weaponId;
            Vector3 origin = _currentMotor.EyePosition;
            bool bulletLanded = false;

            for (int i = 0; i < weapon.Shots.Count; i++)
            {
                ShotEvent shot = weapon.Shots[i];
                Vector3 direction = AimMath.Direction(cmd.Yaw + shot.AimOffset.x, cmd.Pitch - shot.AimOffset.y);

                switch (shot.Kind)
                {
                    case ShotKind.Bullet:
                    {
                        _reports.Clear();
                        HitscanHit end = CombatResolver.FireBullet(origin, direction, stats, weaponId, shot.DamageScale, cmd.Tick, _reports);
                        bool struckBody = end.Hitbox != null;
                        bool byGeometry = _reports.Count == 0 && SecondOpinion(origin, direction, stats, weaponId, shot.DamageScale, cmd.Tick, ref end);
                        struckBody |= byGeometry;
                        foreach (HitReport report in _reports) Raise(HitConfirmed, report, "HitConfirmed");
                        bulletLanded |= _reports.Count > 0;

                        if (_reports.Count > 0) Note(true, _reports[0].Zone, _reports[0].Damage, _reports[0].Distance, byGeometry, null);
                        else Note(false, HitZone.Body, 0f, end.Distance, false, end.HasHit ? end.Collider : null);

                        Raise(ShotFired, new ShotPresentation
                        {
                            Origin = origin,
                            End = end.Point,
                            Normal = end.Normal,
                            HitWorld = end.HasHit && !struckBody,
                            HitTarget = _reports.Count > 0,
                            Build = build,
                        }, "ShotFired");
                        break;
                    }

                    case ShotKind.Projectile:
                    {
                        int id = _projectiles.Spawn(origin, direction, stats, weaponId, shot.DamageScale);
                        Raise(ProjectileLaunched, id, stats, build.Weapon.view.bodyColor, build.Weapon.view.accentColor, "ProjectileLaunched");
                        break;
                    }

                    case ShotKind.Melee:
                    {
                        if (CombatResolver.MeleeStrike(origin, direction, stats, weaponId, cmd.Tick, out HitReport report))
                        {
                            Raise(HitConfirmed, report, "HitConfirmed");
                            Raise(ShotLanded, "ShotLanded");
                        }
                        break;
                    }
                }
            }

            // A shotgun blast counts as one shot landing, however many pellets connected.
            if (bulletLanded) Raise(ShotLanded, "ShotLanded");
        }

        /// <summary>
        /// Offline. The physics engine found nobody on a bullet's path; before calling it a
        /// miss, ask plain geometry (<see cref="ShapeTargets"/>). It looks only as far as the
        /// bullet got, so a wall still shields whoever is behind it. If the bullet did cross a
        /// body it is counted here, and <paramref name="end"/> moved to where it struck.
        /// </summary>
        bool SecondOpinion(Vector3 origin, Vector3 direction, WeaponStats stats, string weaponId, float damageScale, int tick, ref HitscanHit end)
        {
            float reach = end.HasHit ? end.Distance : stats.maxRange;
            if (!ShapeTargets.Trace(origin, direction, reach, null, out IShapeTarget target, out float distance, out HitZone zone)) return false;

            Vector3 point = origin + direction * distance;
            if (!CombatResolver.ApplyDirectHit(stats, weaponId, target.Owner, zone, point, direction, distance, damageScale, tick, out HitReport report))
                return false;

            WarnSecondOpinion(end);
            _reports.Add(report);
            end.HasHit = true;
            end.Distance = distance;
            end.Point = point;
            end.Normal = -direction;
            return true;
        }

        /// <summary>Says once, in the log, that the physics engine and plain geometry disagreed about a bullet.</summary>
        void WarnSecondOpinion(in HitscanHit physics)
        {
            if (_warnedSecondOpinion) return;
            _warnedSecondOpinion = true;
            string met = !physics.HasHit ? "nothing"
                : physics.Collider == null ? "something" : "'" + physics.Collider.name + "' on layer " + physics.Collider.gameObject.layer;
            Debug.LogWarning("Recoil: a bullet crossed a body that the physics engine did not report (its trace met " + met +
                             "). The hit was counted by geometry instead, and will be from now on. Shot mask " + GameLayers.ShotMask + ".", this);
        }

        // What the last bullet did, kept as plain values and put into words only when asked for.
        bool _noteHit, _noteGeometry;
        HitZone _noteZone;
        float _noteDamage, _noteDistance;
        Collider _noteStop;
        int _noteCount;

        void Note(bool hit, HitZone zone, float damage, float distance, bool geometry, Collider stop)
        {
            _noteHit = hit;
            _noteZone = zone;
            _noteDamage = damage;
            _noteDistance = distance;
            _noteGeometry = geometry;
            _noteStop = stop;
            _noteCount++;
        }

        /// <summary>What our last bullet did, in a few words. For the debug line on the HUD.</summary>
        public string DescribeLastShot()
        {
            if (_noteCount == 0) return "no bullets fired yet";
            string text = "bullet " + _noteCount + ": ";
            if (_noteHit)
            {
                text += "hit " + _noteZone.ToString().ToLowerInvariant() + " at " + _noteDistance.ToString("0.0") + " m";
                if (_noteDamage > 0f) text += " for " + _noteDamage.ToString("0");
                if (_noteGeometry) text += " (by geometry)";
            }
            else if (_noteStop != null) text += "stopped by '" + _noteStop.name + "' at " + _noteDistance.ToString("0.0") + " m";
            else text += "met nothing";
            return text;
        }

        /// <summary>A utility item leaves the hand: thrown where the player is looking, lobbed slightly upward.</summary>
        void ThrowUtility(in PlayerInputCmd cmd, UtilityDefinition item)
        {
            Vector3 direction = AimMath.Direction(cmd.Yaw, cmd.Pitch - item.tossPitch);
            int id = _projectiles.Spawn(_currentMotor.EyePosition, direction, item.projectile, item.utilityId, 1f);
            Raise(ProjectileLaunched, id, item.projectile, item.color, item.color, "ProjectileLaunched");
            Raise(UtilityThrown, item, "UtilityThrown");
        }

        void OnProjectileEvent(ProjectileEvent projectileEvent)
        {
            if (projectileEvent.HitTarget) Raise(ShotLanded, "ShotLanded");
        }

        // ------------------------------------------------------------------ presentation

        /// <summary>Renders the state between the last two ticks. <paramref name="alpha"/> is 0..1 between them.</summary>
        void Present(float alpha)
        {
            MotorState a = _previousMotor, b = _currentMotor;
            WeaponSimulator inHand = _sim.ActiveWeapon;
            WeaponState weapon = inHand.State;
            WeaponStats stats = inHand.Stats;

            // Position is blended between ticks; the view angles are not, they come straight
            // from this frame's mouse input so aiming has no added latency.
            float yaw = _input.Yaw, pitch = _input.Pitch;
            Vector2 recoil = Vector2.Lerp(_previousRecoil, _currentRecoil, alpha);
            // Unity refuses a rotation that is not a number, which would leave the view stuck.
            if (float.IsNaN(recoil.x) || float.IsNaN(recoil.y) || float.IsInfinity(recoil.x) || float.IsInfinity(recoil.y))
            {
                recoil = Vector2.zero;
                _previousRecoil = _currentRecoil = Vector2.zero;
            }
            Vector3 feet = Vector3.Lerp(a.Position, b.Position, alpha) + _viewError;
            Vector3 eye = feet + Vector3.up * Mathf.Lerp(a.EyeHeight, b.EyeHeight, alpha);
            ViewFeet = feet;
            ViewEyeHeight = eye.y - feet.y;
            ViewYaw = yaw;
            ViewPitch = pitch;

            transform.rotation = Quaternion.Euler(0f, yaw, 0f);

            float viewYaw = yaw + recoil.x, viewPitch = pitch - recoil.y;
            _camera.Apply(new CameraPose
            {
                EyePosition = eye,
                Yaw = viewYaw,
                Pitch = viewPitch,
                AdsAmount = weapon.AdsAmount,
                AdsZoom = AimZoom,
                Sprinting = b.Sprinting,
                Sliding = b.Stance == Stance.Sliding,
            }, Time.deltaTime);

            bool swapping = weapon.Phase == WeaponPhase.Holstering || weapon.Phase == WeaponPhase.Equipping;
            // How far through pulling out or putting away, as drawn: the state is the newest tick's, the frame a little behind it.
            float through = weapon.PhaseDuration > 0f
                ? Mathf.Clamp01((weapon.PhaseDuration - weapon.PhaseTimer - (1f - alpha) * SimConstants.TickDelta) / weapon.PhaseDuration)
                : 1f;
            bool hands = InputEnabled && Alive;
            if (hands && _input.InspectPressed) _viewModel.Inspect();
            _viewModel.Tick(new ViewModelInput
            {
                AdsAmount = weapon.AdsAmount,
                Sprinting = b.Sprinting,
                Lowered = b.Mantling || _sim.Belt.IsThrowing,
                Drawn = weapon.Phase == WeaponPhase.Equipping ? through : 1f,
                PutAway = weapon.Phase == WeaponPhase.Holstering ? through : 0f,
                Reloading = weapon.Phase == WeaponPhase.Reloading,
                ReloadElapsed = Mathf.Max(0f, weapon.ReloadElapsed - (1f - alpha) * SimConstants.TickDelta),
                ReloadTotal = weapon.ReloadTotal,
                ReloadIntro = stats.reloadIntroTime,
                RoundTime = stats.reloadStyle == ReloadStyle.PerRound ? stats.reloadTime : 0f,
                Rounds = stats.UsesAmmo ? weapon.AmmoInMagazine : 0,
                Capacity = stats.UsesAmmo ? stats.magazineSize : 0,
                Charge = weapon.ChargeAmount,
                // A full scope view replaces the weapon model while it is up.
                // And there is nothing to hold while out of the round.
                Hidden = !Alive || (!swapping && ActiveBuild.Reticle == ReticleStyle.Scope && weapon.AdsAmount > ScopeHidesWeapon),
                MoveAmount = b.Grounded ? Mathf.Clamp01(b.HorizontalSpeed / _sim.Motor.Config.sprintSpeed) : 0f,
                Yaw = viewYaw,
                Pitch = viewPitch,
                Airborne = !b.Grounded,
                VerticalSpeed = b.Velocity.y,
                Trigger = hands && !swapping && _input.TriggerHeld,
            }, Time.deltaTime);
        }

        /// <summary>How far into aiming a scope's view has covered the screen enough to take the weapon model away (see the HUD's scope).</summary>
        public const float ScopeHidesWeapon = 0.88f;

        /// <summary>
        /// How far aiming zooms with the weapon in hand: its sight's zoom, and for a full scope,
        /// scaled by the player's choice in Settings, Sights. Never less than no zoom.
        /// </summary>
        public float AimZoom
        {
            get
            {
                if (_sim == null) return 1f;
                float zoom = _sim.ActiveWeapon.Stats.adsZoom;
                if (ActiveBuild != null && ActiveBuild.Reticle == ReticleStyle.Scope) zoom *= SightLook.ZoomFactor(GameSettings.ScopeZoom);
                return Mathf.Max(zoom, 1f);
            }
        }

        /// <summary>
        /// Final mouse sensitivity. While aiming it scales with the zoom, so the same hand
        /// movement covers the same distance on screen at any magnification.
        /// </summary>
        float LookScale()
        {
            WeaponSimulator inHand = _sim.ActiveWeapon;
            float adsScale = GameSettings.AdsSensitivityMultiplier / AimZoom;
            return GameSettings.Sensitivity * Mathf.Lerp(1f, adsScale, inHand.State.AdsAmount);
        }
    }
}
