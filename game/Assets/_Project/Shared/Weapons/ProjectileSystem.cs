using System;
using System.Collections.Generic;
using UnityEngine;
using Recoil.Shared.Combat;
using Recoil.Shared.Simulation;

namespace Recoil.Shared.Weapons
{
    /// <summary>One projectile in flight.</summary>
    public struct Projectile
    {
        public int Id;
        public Vector3 Position;
        /// <summary>Where it was one tick ago, for blending its drawn position between ticks.</summary>
        public Vector3 PreviousPosition;
        public Vector3 Velocity;
        public float Age;
        public float Travelled;
        public int BouncesLeft;
        public float DamageScale;
        public WeaponStats Stats;
        public string WeaponId;
        /// <summary>Who launched it. It passes through their own body and never damages them. May be null.</summary>
        public IDamageable Owner;
        /// <summary>Visual-only systems: it has reached where it would end and is waiting to be told how.</summary>
        public bool Finished;
        /// <summary>
        /// Out of bounces with its fuse still burning: it stays exactly where it stopped (C4 on a
        /// wall, a grenade done rolling) until the fuse runs out. Not moved again, so it can never
        /// slide off or sink through what it is lying on: a sweep that starts touching a surface
        /// does not see it.
        /// </summary>
        public bool Resting;
        /// <summary>A grenade: how long since it last touched something. Rolling, it is hardly ever off the floor.</summary>
        public float SinceTouch;
    }

    public enum ProjectileEventKind : byte
    {
        Bounce,
        /// <summary>Stopped on the level or on a target without exploding.</summary>
        Impact,
        Explosion,
        /// <summary>Ran out of lifetime in mid-air.</summary>
        Expired,
    }

    /// <summary>Something that happened to a projectile, for effects and sound.</summary>
    public struct ProjectileEvent
    {
        public ProjectileEventKind Kind;
        public int ProjectileId;
        public Vector3 Point;
        public Vector3 Normal;
        /// <summary>Explosion radius; 0 for everything else.</summary>
        public float Radius;
        public bool HitTarget;
        public string WeaponId;
        /// <summary>A bounce: how fast it knocked into the surface, m/s.</summary>
        public float Knock;
    }

    /// <summary>
    /// Simulates every projectile in the world: rockets, grenades, bolts, energy shots, thrown
    /// knives. Like movement and weapons it advances in fixed ticks, so it can run on the
    /// server unchanged. Each tick a projectile is swept along its path, which means fast
    /// ones cannot skip through thin walls or targets.
    /// </summary>
    public sealed class ProjectileSystem
    {
        const int MaxSegmentsPerTick = 4;

        // How a grenade (something that bounces and has a fuse) meets a surface. It is a lump of
        // steel: it knocks and hops lower each time, losing speed along the ground as well, then
        // rolls to a stop, further down a slope.
        /// <summary>Into a surface slower than this, it does not bounce at all.</summary>
        const float SoftKnock = 1.1f;
        /// <summary>The share of its speed along the surface that a bounce leaves.</summary>
        const float GripKept = 0.6f;
        /// <summary>How quickly rolling slows it, m/s every second.</summary>
        const float RollDrag = 5f;
        /// <summary>Slower than this on something flat enough, it lies still.</summary>
        const float RestBelow = 0.22f;
        const float FlatEnough = 0.75f;
        /// <summary>How far off a surface it is kept, so that the next sweep does not start inside it.</summary>
        const float ClearOf = 0.004f;

        static bool IsGrenade(WeaponStats stats) => stats.fuseTime > 0f && stats.bounces > 0;

        /// <summary>
        /// A grenade touching a surface: changes its velocity to what it leaves with.
        /// </summary>
        /// <param name="sinceTouch">How long since it last touched something, for how much rolling has slowed it.</param>
        /// <param name="knock">How fast it went into the surface; 0 if it is only rolling.</param>
        /// <returns>True once it has come to rest.</returns>
        static bool Touch(ref Vector3 velocity, Vector3 normal, float kept, float sinceTouch, out float knock)
        {
            float into = Mathf.Max(0f, -Vector3.Dot(velocity, normal));
            Vector3 along = velocity + normal * into;
            if (into > SoftKnock)
            {
                knock = into;
                // The harder it lands, the less of it comes back.
                float back = into * kept * Mathf.Lerp(1.1f, 0.75f, Mathf.InverseLerp(2f, 14f, into));
                velocity = along * GripKept + normal * (back > SoftKnock * 0.5f ? back : 0f);
                return false;
            }
            knock = 0f;
            float speed = along.magnitude;
            float left = speed - RollDrag * Mathf.Min(sinceTouch, 0.1f);
            if (left < RestBelow && normal.y > FlatEnough)
            {
                velocity = Vector3.zero;
                return true;
            }
            velocity = speed > 0.0001f ? along * (Mathf.Max(0f, left) / speed) : Vector3.zero;
            return false;
        }

        readonly List<Projectile> _live = new List<Projectile>(32);
        readonly List<HitReport> _reports = new List<HitReport>(8);
        int _nextId = 1;

        /// <summary>Presentation hook. Never drive gameplay from it.</summary>
        public event Action<ProjectileEvent> Happened;
        /// <summary>A projectile or its explosion damaged something.</summary>
        public event Action<HitReport> HitConfirmed;

        public IReadOnlyList<Projectile> Live => _live;

        /// <summary>
        /// A system that only draws. It flies projectiles against the level so they look
        /// right, but never touches a target, deals damage or decides how one ends: a client
        /// uses it to show projectiles the server is simulating, and removes each when the
        /// server says what became of it.
        /// </summary>
        public bool VisualOnly { get; set; }

        /// <param name="owner">Who launched it; may be null.</param>
        /// <param name="id">Leave at 0 to assign one. A visual-only system passes the server's id.</param>
        /// <returns>The new projectile's id.</returns>
        public int Spawn(Vector3 origin, Vector3 direction, WeaponStats stats, string weaponId, float damageScale,
            IDamageable owner = null, int id = 0)
        {
            if (id == 0) id = _nextId++;
            _live.Add(new Projectile
            {
                Id = id,
                Owner = owner,
                Position = origin,
                PreviousPosition = origin,
                Velocity = direction * stats.projectileSpeed,
                BouncesLeft = stats.bounces,
                DamageScale = damageScale,
                Stats = stats,
                WeaponId = weaponId,
            });
            return id;
        }

        public void Clear() => _live.Clear();

        /// <summary>Removes one projectile without any event. Returns where it was.</summary>
        public bool Remove(int id, out Vector3 lastPosition)
        {
            for (int i = 0; i < _live.Count; i++)
            {
                if (_live[i].Id != id) continue;
                lastPosition = _live[i].Position;
                _live.RemoveAt(i);
                return true;
            }
            lastPosition = default;
            return false;
        }

        /// <summary>
        /// Moves one projectile forward several ticks at once. For a visual-only system that
        /// heard about a projectile late and needs to draw it where it is by now.
        /// </summary>
        public void FastForward(int id, int ticks, float dt)
        {
            if (!VisualOnly) return;
            for (int i = 0; i < _live.Count; i++)
            {
                if (_live[i].Id != id) continue;
                Projectile projectile = _live[i];
                for (int t = 0; t < ticks; t++) Advance(ref projectile, 0, dt);
                projectile.PreviousPosition = projectile.Position;
                _live[i] = projectile;
                return;
            }
        }

        /// <summary>Advances every projectile by one tick.</summary>
        public void Step(int tick, float dt)
        {
            for (int i = _live.Count - 1; i >= 0; i--)
            {
                Projectile projectile = _live[i];
                if (Advance(ref projectile, tick, dt)) _live[i] = projectile;
                else _live.RemoveAt(i);
            }
        }

        /// <returns>False once the projectile is finished.</returns>
        bool Advance(ref Projectile p, int tick, float dt)
        {
            WeaponStats stats = p.Stats;
            bool explosive = stats.explosionRadius > 0f;
            bool fused = stats.fuseTime > 0f;

            p.PreviousPosition = p.Position;
            p.Age += dt;
            p.SinceTouch += dt;
            if (p.Finished) return p.Age < stats.projectileLifetime + 2f;

            // Same integration as the character: average of start and end velocity.
            Vector3 startVelocity = p.Velocity;
            if (!p.Resting) p.Velocity += Vector3.down * (stats.projectileGravity * dt);
            Vector3 displacement = (startVelocity + p.Velocity) * (0.5f * dt);

            for (int segment = 0; segment < MaxSegmentsPerTick && !p.Resting; segment++)
            {
                float distance = displacement.magnitude;
                if (distance < 0.00001f) break;
                Vector3 direction = displacement / distance;

                if (!Sweep(p.Position, direction, distance, stats.projectileRadius, VisualOnly, out RaycastHit hit))
                {
                    p.Position += displacement;
                    p.Travelled += distance;
                    break;
                }

                p.Position += direction * hit.distance;
                p.Travelled += hit.distance;

                Hitbox hitbox = null;
                bool struckTarget = !VisualOnly && hit.collider.TryGetComponent(out hitbox);

                // It flies through whoever launched it.
                if (struckTarget && p.Owner != null && hitbox.Owner == p.Owner)
                {
                    p.Position += direction * 0.05f;
                    displacement = direction * Mathf.Max(0f, distance - hit.distance - 0.05f);
                    continue;
                }

                // A fused explosive can be set to bounce off targets and wait for its fuse.
                bool bouncesOffTargets = explosive && fused && !stats.detonateOnTarget;
                if (struckTarget && !bouncesOffTargets)
                {
                    if (explosive)
                    {
                        Detonate(ref p, hit.point + hit.normal * 0.05f, hit.normal, tick);
                    }
                    else
                    {
                        bool hitTarget = CombatResolver.ApplyHit(stats, p.WeaponId, hitbox, hit.point, direction,
                            p.Travelled, p.DamageScale, tick, out HitReport report, p.Owner);
                        if (hitTarget) HitConfirmed?.Invoke(report);
                        Raise(ProjectileEventKind.Impact, p, hit.point, hit.normal, 0f, hitTarget);
                    }
                    return false;
                }

                if (IsGrenade(stats))
                {
                    p.Resting = Touch(ref p.Velocity, hit.normal, stats.bounceSpeedKept, p.SinceTouch, out float knock);
                    p.SinceTouch = 0f;
                    if (knock > 0f)
                    {
                        if (p.BouncesLeft > 0)
                        {
                            p.BouncesLeft--;
                            p.DamageScale *= stats.bounceDamageMultiplier;
                        }
                        Raise(ProjectileEventKind.Bounce, p, hit.point, hit.normal, 0f, false, knock);
                    }
                    // Only just off the surface, so the next sweep does not start inside it and it is never seen to float.
                    p.Position += hit.normal * ClearOf;
                    displacement = p.Velocity * (dt * (1f - hit.distance / distance));
                    continue;
                }

                if (p.BouncesLeft > 0)
                {
                    p.BouncesLeft--;
                    p.DamageScale *= stats.bounceDamageMultiplier;
                    p.Velocity = Vector3.Reflect(p.Velocity, hit.normal) * stats.bounceSpeedKept;
                    displacement = Vector3.Reflect(direction, hit.normal) * ((distance - hit.distance) * stats.bounceSpeedKept);
                    // Lift off the surface so the next sweep does not start inside it.
                    p.Position += hit.normal * 0.01f;
                    Raise(ProjectileEventKind.Bounce, p, hit.point, hit.normal, 0f, false, distance / dt);
                    continue;
                }

                if (fused)
                {
                    // Out of bounces with the fuse still burning: it stays where it landed.
                    p.Velocity = Vector3.zero;
                    p.Resting = true;
                    break;
                }

                if (VisualOnly) return Finish(ref p);
                if (explosive) Detonate(ref p, hit.point + hit.normal * 0.05f, hit.normal, tick);
                else Raise(ProjectileEventKind.Impact, p, hit.point, hit.normal, 0f, false);
                return false;
            }

            if (VisualOnly) return (fused && p.Age >= stats.fuseTime) || p.Age >= stats.projectileLifetime ? Finish(ref p) : true;

            if (fused && p.Age >= stats.fuseTime)
            {
                Detonate(ref p, p.Position, Vector3.up, tick);
                return false;
            }

            if (p.Age >= stats.projectileLifetime)
            {
                if (explosive) Detonate(ref p, p.Position, Vector3.up, tick);
                else Raise(ProjectileEventKind.Expired, p, p.Position, Vector3.up, 0f, false);
                return false;
            }

            return true;
        }

        /// <summary>
        /// Where something launched now would go, through the world (people are not in the way):
        /// its position after each tick, and where it comes to its end, bursting on impact,
        /// lying where it stopped until its fuse runs out, or as far as it gets in its time. The
        /// same steps as a projectile in flight (<see cref="Advance"/>), for drawing a throw
        /// before it is made.
        /// </summary>
        /// <param name="path">Filled from the start with the path; its length caps how far ahead to look.</param>
        /// <returns>How many points of <paramref name="path"/> were filled.</returns>
        public static int Predict(Vector3 origin, Vector3 direction, WeaponStats stats, Vector3[] path, out Vector3 end, out Vector3 endNormal,
            float dt = SimConstants.TickDelta) =>
            Predict(origin, direction, stats, path, out end, out endNormal, out _, dt);

        /// <param name="landed">Which point of the path is where it first comes down on a floor; the last one if it never does.</param>
        public static int Predict(Vector3 origin, Vector3 direction, WeaponStats stats, Vector3[] path, out Vector3 end, out Vector3 endNormal,
            out int landed, float dt = SimConstants.TickDelta)
        {
            Vector3 position = origin, velocity = direction.normalized * stats.projectileSpeed;
            int bouncesLeft = stats.bounces;
            bool fused = stats.fuseTime > 0f, grenade = IsGrenade(stats);
            float sinceTouch = 0f;
            landed = -1;
            float lifetime = fused ? Mathf.Min(stats.fuseTime, stats.projectileLifetime) : stats.projectileLifetime;
            int count = 0;
            if (path.Length > 0) path[count++] = position;
            end = position;
            endNormal = Vector3.up;

            for (float age = 0f; age < lifetime && count < path.Length; age += dt)
            {
                sinceTouch += dt;
                Vector3 startVelocity = velocity;
                velocity += Vector3.down * (stats.projectileGravity * dt);
                Vector3 displacement = (startVelocity + velocity) * (0.5f * dt);
                bool stopped = false;

                for (int segment = 0; segment < MaxSegmentsPerTick; segment++)
                {
                    float distance = displacement.magnitude;
                    if (distance < 0.00001f) break;
                    Vector3 along = displacement / distance;
                    if (!Sweep(position, along, distance, stats.projectileRadius, true, out RaycastHit hit))
                    {
                        position += displacement;
                        break;
                    }

                    position += along * hit.distance;
                    if (landed < 0 && hit.normal.y > FlatEnough) landed = count;
                    if (grenade)
                    {
                        stopped = Touch(ref velocity, hit.normal, stats.bounceSpeedKept, sinceTouch, out _);
                        sinceTouch = 0f;
                        endNormal = hit.normal;
                        position += hit.normal * ClearOf;
                        if (stopped) break;
                        displacement = velocity * (dt * (1f - hit.distance / distance));
                        continue;
                    }
                    if (bouncesLeft > 0)
                    {
                        bouncesLeft--;
                        velocity = Vector3.Reflect(velocity, hit.normal) * stats.bounceSpeedKept;
                        displacement = Vector3.Reflect(along, hit.normal) * ((distance - hit.distance) * stats.bounceSpeedKept);
                        position += hit.normal * 0.01f;
                        continue;
                    }

                    endNormal = hit.normal;
                    if (fused)
                    {
                        // Out of bounces with the fuse still burning: it lies here until the fuse runs out.
                        stopped = true;
                        break;
                    }
                    path[count++] = position;
                    landed = count - 1;
                    end = hit.point + hit.normal * 0.05f;
                    return count;
                }

                path[count++] = position;
                if (stopped) break;
            }
            end = position;
            if (landed < 0) landed = count - 1;
            return count;
        }

        /// <summary>A visual-only projectile stops where it would end and waits to be removed.</summary>
        static bool Finish(ref Projectile p)
        {
            p.Finished = true;
            p.Velocity = Vector3.zero;
            return true;
        }

        static bool Sweep(Vector3 from, Vector3 direction, float distance, float radius, bool worldOnly, out RaycastHit hit)
        {
            int mask = worldOnly ? GameLayers.WorldMask : GameLayers.ShotMask;
            return radius > 0.001f
                ? Physics.SphereCast(from, radius, direction, out hit, distance, mask, QueryTriggerInteraction.Ignore)
                : Physics.Raycast(from, direction, out hit, distance, mask, QueryTriggerInteraction.Ignore);
        }

        void Detonate(ref Projectile p, Vector3 centre, Vector3 normal, int tick)
        {
            _reports.Clear();
            CombatResolver.Explode(centre, p.Stats, p.WeaponId, p.DamageScale, tick, _reports, p.Owner);
            Raise(ProjectileEventKind.Explosion, p, centre, normal, p.Stats.explosionRadius, _reports.Count > 0);
            for (int i = 0; i < _reports.Count; i++) HitConfirmed?.Invoke(_reports[i]);
        }

        void Raise(ProjectileEventKind kind, in Projectile p, Vector3 point, Vector3 normal, float radius, bool hitTarget, float knock = 0f)
        {
            Happened?.Invoke(new ProjectileEvent
            {
                Kind = kind,
                ProjectileId = p.Id,
                Point = point,
                Normal = normal,
                Radius = radius,
                HitTarget = hitTarget,
                WeaponId = p.WeaponId,
                Knock = knock,
            });
        }
    }
}
