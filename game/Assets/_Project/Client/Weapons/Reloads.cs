using System.Collections.Generic;
using UnityEngine;

namespace Recoil.Client.Weapons
{
    /// <summary>Everything the hands do with one gun besides holding it.</summary>
    public sealed class GunRoutine
    {
        /// <summary>Changing the magazine with rounds still in the gun, and from empty, when the action has to be worked too.</summary>
        public HandlingMotion Swap, SwapEmpty;
        /// <summary>For a gun loaded a round at a time: opening it, one round (over and over), and closing it again.</summary>
        public HandlingMotion Open, Round, Close, CloseEmpty;
        /// <summary>Working the action by hand after a shot.</summary>
        public HandlingMotion Work;
        /// <summary>Turning it over to look at it, which does nothing to it (see <see cref="Inspections"/>).</summary>
        public HandlingMotion Look;
    }

    /// <summary>
    /// How each gun is loaded, the way the real one is: the script of every hand and part. A
    /// script is written in seconds at the pace the weapon has with nothing fitted, in the gun's own
    /// frame (metres, x right, y up, z to the muzzle, the origin on the bore above the trigger).
    /// Hold names are those worked out for the weapon by art/blender/holds.py, except that
    /// "Support" and "Mag" become the holds for whatever grip or drum is fitted.
    /// </summary>
    public static class Reloads
    {
        static Dictionary<string, GunRoutine> _made;

        /// <summary>A weapon's routine, or null for one that has none. (A blade's is only to be looked at.)</summary>
        public static GunRoutine For(string weaponId)
        {
            _made = _made ?? new Dictionary<string, GunRoutine>();
            if (!_made.TryGetValue(weaponId, out GunRoutine routine))
            {
                routine = Make(weaponId);
                HandlingMotion look = Inspections.For(weaponId);
                if (look != null) (routine = routine ?? new GunRoutine()).Look = look;
                _made[weaponId] = routine;
            }
            return routine;
        }

        /// <summary>What a hand does to the action once a magazine is in an empty gun.</summary>
        enum Charging
        {
            /// <summary>The right hand pulls the handle on the bolt, on the gun's right.</summary>
            RightBolt,
            /// <summary>The left palm slaps the bolt catch.</summary>
            Slap,
            /// <summary>The left hand pulls the handle on the left.</summary>
            LeftHandle,
        }

        static GunRoutine Make(string id)
        {
            switch (id)
            {
                case "ar_m4a1": return Rifle(2.2f, 2.8f, 0.075f, Charging.Slap);
                case "ar_ak47": return Rifle(2.5f, 3.2f, 0.07f, Charging.RightBolt, rock: 16f, lug: new Vector3(0f, -0.03f, 0.105f));
                case "smg_mp5": return Rifle(2.3f, 2.9f, 0.06f, Charging.LeftHandle);
                case "mr_svd": return Rifle(2.7f, 3.3f, 0.06f, Charging.RightBolt, rock: 14f, lug: new Vector3(0f, -0.03f, 0.115f));
                case "sg_aa12": return Rifle(3.0f, 3.6f, 0.06f, Charging.RightBolt);
                case "sr_m107": return Rifle(3.4f, 4.2f, 0.08f, Charging.RightBolt, rock: 10f, lug: new Vector3(0f, -0.06f, 0.12f), heavy: true);
                case "smg_p90": return P90();
                case "lmg_pkm": return MachineGun();
                case "pistol_m17": return Pistol(1.6f, 2.0f, new Vector3(0f, -0.956f, -0.292f), 0.115f);
                case "pistol_m1911": return Pistol(1.7f, 2.1f, new Vector3(0f, -0.951f, -0.309f), 0.115f);
                case "pistol_deagle": return Pistol(1.9f, 2.3f, new Vector3(0f, -0.961f, -0.276f), 0.120f);
                case "pistol_93r": return Pistol(1.8f, 2.2f, new Vector3(0f, -0.951f, -0.309f), 0.118f);
                case "pistol_skorpion": return Skorpion();
                case "pistol_357": return Revolver();
                case "sg_sawed_off": return Double();
                case "sg_m870": return Pump();
                case "sr_m24": return BoltAction();
                case "gl_m32": return Drum();
                case "rl_rpg7": return Rocket(4.0f, 0.27f, twist: 24f);
                case "rl_m202": return Rocket(5.5f, 0.20f, twist: 0f);
                default: return null;
            }
        }

        // Where a hand goes for more, from where the magazine sits: down to the left hip, out of view. As the player sees it (<see cref="Seen"/>).
        static readonly Vector3 Pouch = new Vector3(-0.27f, -0.33f, -0.20f), PouchTurn = new Vector3(18f, -14f, -26f);

        /// <summary>A way as the player sees it (right, up, ahead), in the frame of a gun tipped by <paramref name="turn"/>: down is down, however far the gun is rolled.</summary>
        static Vector3 Seen(Vector3 turn, Vector3 way) => Quaternion.Inverse(Quaternion.Euler(turn.x, turn.y, turn.z)) * way;

        /// <summary>The gun jogged as something is pulled out of it or driven home.</summary>
        static void Jog(HandlingMotion m, float time, Vector3 at, Vector3 turn, Vector3 by, Vector3 byTurn)
        {
            m.Tip(time - 0.05f, at.x, at.y, at.z, turn.x, turn.y, turn.z);
            m.Tip(time + 0.03f, at.x + by.x, at.y + by.y, at.z + by.z, turn.x + byTurn.x, turn.y + byTurn.y, turn.z + byTurn.z, Ease.Settling);
            m.Tip(time + 0.18f, at.x, at.y, at.z, turn.x, turn.y, turn.z);
        }

        // ---------------------------------------------------------------- box magazines under a long gun

        static GunRoutine Rifle(float swap, float empty, float clear, Charging charging, float rock = 0f, Vector3 lug = default, bool heavy = false)
        {
            return new GunRoutine
            {
                Swap = RifleSwap(swap, 0f, clear, charging, rock, lug, heavy),
                SwapEmpty = RifleSwap(swap, empty - swap, clear, charging, rock, lug, heavy),
            };
        }

        static HandlingMotion RifleSwap(float swap, float more, float clear, Charging charging, float rock, Vector3 lug, bool heavy)
        {
            var m = new HandlingMotion(swap + more);
            // The same beats at each gun's pace: the hand on the old one, it out, away, the new one up, and in.
            float t = swap / 2.3f;
            float grab = 0.27f * t, freed = 0.46f * t, gone = 0.74f * t, back = 0.86f * t, below = 1.26f * t, seated = 1.52f * t;
            var rocked = new Vector3(-rock, 0f, 0f);
            // Brought up with the muzzle to the left and rolled over, so that the well faces the left hand and the eye, and the stock is out of the way.
            Vector3 at = heavy ? new Vector3(-0.03f, 0.080f, 0.05f) : new Vector3(-0.015f, 0.090f, 0.055f), turn = heavy ? new Vector3(-13f, -22f, -38f) : new Vector3(-17f, -26f, -46f);

            m.Right(0f, "Grip").Right(0.12f, "Ready").Tip(0f, 0f, 0f, 0f, 0f, 0f, 0f);
            m.Tip(0.24f * t, at.x, at.y, at.z, turn.x, turn.y, turn.z);
            Jog(m, grab + 0.10f, at, turn, new Vector3(0f, -0.008f, 0f), new Vector3(1.5f, 0f, -1f));
            Jog(m, seated, at, turn, new Vector3(0f, 0.013f, 0f), new Vector3(-2.5f, 0f, 1.5f));

            // The left hand rides on the magazine all the way there and back.
            m.Left(0f, "Support").Left(grab, "Mag").Left(seated + 0.05f, "Mag");
            m.Part("Mag").Pivot = lug;
            m.Carry("Mag", grab + 0.03f, Vector3.zero);
            if (rock > 0f) m.Carry("Mag", grab + 0.13f, Vector3.zero, rocked);
            m.Carry("Mag", freed, new Vector3(0f, -clear, 0f), rocked, Ease.Smooth);
            Vector3 hip = Seen(turn, Pouch);
            m.Carry("Mag", gone, hip, PouchTurn, Ease.Smooth).Carry("Mag", back, hip, PouchTurn);
            m.Carry("Mag", below, new Vector3(0f, -clear - 0.012f, 0f), rocked + new Vector3(0f, 0f, -4f), Ease.Smooth);
            if (rock > 0f) m.Carry("Mag", seated - 0.12f, new Vector3(0f, -0.004f, 0f), rocked, Ease.Smooth);
            m.Carry("Mag", seated, Vector3.zero, Vector3.zero, Ease.Falling);
            m.Hear(grab + 0.06f, HandlingCue.MagazineOut).Hear(seated - 0.03f, HandlingCue.MagazineIn);

            if (more <= 0f)
            {
                m.Left(seated + 0.34f * t, "Support").Tip(seated + 0.22f, at.x, at.y, at.z, turn.x, turn.y, turn.z).Tip(swap - 0.06f, 0f, 0f, 0f, 0f, 0f, 0f);
                m.Right(swap - 0.22f, "Ready").Right(swap - 0.05f, "Grip");
                return m;
            }

            float end = swap + more, start = seated + 0.06f;
            if (charging == Charging.Slap)
            {
                float hit = start + 0.30f;
                m.Left(hit - 0.06f, "Slap", new Vector3(-0.045f, 0.004f, 0f)).Left(hit, "Slap").Left(hit + 0.07f, "Slap");
                m.Tip(hit - 0.05f, at.x, at.y, at.z, turn.x, turn.y, turn.z).Tip(hit + 0.03f, at.x + 0.010f, at.y, at.z, turn.x, turn.y + 2f, turn.z - 3f, Ease.Settling);
                m.Hear(hit, HandlingCue.BoltForward);
                m.Left(hit + 0.42f, "Support").Tip(end - 0.08f, 0f, 0f, 0f, 0f, 0f, 0f);
                m.Right(end - 0.24f, "Ready").Right(end - 0.06f, "Grip");
            }
            else if (charging == Charging.LeftHandle)
            {
                float on = start + 0.36f, pulled = on + 0.17f;
                m.Left(on, "Charge").Left(pulled, "Charge").Left(pulled + 0.02f, "Charge", new Vector3(-0.006f, 0.004f, -0.066f), free: true, open: 0.4f);
                m.Slide("Charge", on + 0.02f, 0f).Slide("Charge", pulled, 1f).Slide("Charge", pulled + 0.02f, 1f).Slide("Charge", pulled + 0.07f, 0f, Ease.Falling);
                m.Hear(pulled - 0.04f, HandlingCue.BoltBack).Hear(pulled + 0.06f, HandlingCue.BoltForward);
                // Rolled part of the way back, to see the handle.
                m.Tip(on, -0.02f, 0.072f, 0.050f, -15f, -18f, -26f).Tip(pulled, -0.02f, 0.070f, 0.030f, -16f, -18f, -26f).Tip(pulled + 0.09f, -0.02f, 0.072f, 0.056f, -14f, -18f, -25f, Ease.Settling);
                m.Left(pulled + 0.38f, "Support").Tip(end - 0.07f, 0f, 0f, 0f, 0f, 0f, 0f);
                m.Right(end - 0.24f, "Ready").Right(end - 0.06f, "Grip");
            }
            else
            {
                // The left hand takes the weight; the gun is rolled over so the handle comes up on top.
                float held = start + 0.26f, on = held + 0.20f, pulled = on + (heavy ? 0.24f : 0.17f);
                m.Left(held, "Support");
                m.Right(held - 0.10f, "Ready").Right(on, "Bolt").Right(pulled, "Bolt").Right(pulled + 0.02f, "Bolt", new Vector3(0.012f, 0.004f, heavy ? -0.106f : -0.084f), free: true, open: 0.4f);
                m.Slide("Bolt", on + 0.02f, 0f).Slide("Bolt", pulled, 1f).Slide("Bolt", pulled + 0.02f, 1f).Slide("Bolt", pulled + 0.07f, 0f, Ease.Falling);
                m.Hear(pulled - 0.04f, HandlingCue.BoltBack).Hear(pulled + 0.06f, HandlingCue.BoltForward);
                m.Tip(on, -0.05f, 0.088f, 0.05f, -18f, -20f, 30f).Tip(pulled, -0.05f, 0.084f, 0.028f, -19f, -20f, 31f).Tip(pulled + 0.09f, -0.05f, 0.090f, 0.058f, -17f, -20f, 29f, Ease.Settling);
                m.Right(end - 0.12f, "Grip").Tip(end - 0.04f, 0f, 0f, 0f, 0f, 0f, 0f);
            }
            return m;
        }

        // ---------------------------------------------------------------- pistols

        static GunRoutine Pistol(float swap, float empty, Vector3 outward, float clear) =>
            new GunRoutine { Swap = PistolSwap(swap, 0f, outward, clear), SwapEmpty = PistolSwap(swap, empty - swap, outward, clear) };

        static HandlingMotion PistolSwap(float swap, float more, Vector3 outward, float clear)
        {
            var m = new HandlingMotion(swap + more);
            float t = swap / 1.65f;
            float pressed = 0.18f * t, dropped = 0.50f * t, fetched = 0.56f * t, below = 0.92f * t, half = 1.02f * t, palm = 1.11f * t, seated = 1.17f * t;
            var at = new Vector3(-0.04f, 0.085f, 0.04f);
            var turn = new Vector3(-16f, -30f, -48f);
            m.Tip(0f, 0f, 0f, 0f, 0f, 0f, 0f).Tip(pressed, at.x, at.y, at.z, turn.x, turn.y, turn.z);
            Jog(m, seated, at, turn, new Vector3(0f, 0.012f, 0.004f), new Vector3(-4f, 0f, 1f));
            m.Right(0f, "Grip").Right(0.10f, "Ready");

            // Let go by the catch, it drops out by its own weight; the left hand is already on the way to the next.
            m.Left(0f, "Support").Left(0.06f, "Support").Left(dropped + 0.004f, "Support", Seen(turn, new Vector3(-0.20f, -0.30f, -0.14f)), open: 0.6f).Left(fetched + 0.03f, "Mag");
            m.Carry("Mag", pressed, Vector3.zero).Carry("Mag", dropped - 0.10f * t, outward * clear * 1.6f, Vector3.zero, Ease.Falling);
            Vector3 hip = Seen(turn, new Vector3(-0.22f, -0.32f, -0.16f));
            m.Carry("Mag", dropped, outward * clear * 1.6f + Seen(turn, new Vector3(0f, -0.40f, -0.02f)), new Vector3(20f, 0f, 14f), Ease.Straight);
            m.Show("Mag", 0f, true).Show("Mag", dropped, false).Show("Mag", dropped + 0.01f, true);
            m.Carry("Mag", dropped + 0.001f, hip, PouchTurn, Ease.Straight).Carry("Mag", fetched + 0.04f, hip, PouchTurn);
            m.Carry("Mag", below, outward * (clear + 0.008f)).Carry("Mag", half, outward * 0.05f).Carry("Mag", palm, outward * 0.022f, Vector3.zero, Ease.Straight).Carry("Mag", seated, Vector3.zero, Vector3.zero, Ease.Falling);
            m.Left(half, "Mag").Left(palm, "Push").Left(seated + 0.05f, "Push");
            m.Hear(pressed, HandlingCue.MagazineOut).Hear(seated - 0.02f, HandlingCue.MagazineIn);

            if (more <= 0f)
            {
                m.Left(swap - 0.14f, "Support").Tip(swap - 0.08f, 0f, 0f, 0f, 0f, 0f, 0f).Right(swap - 0.2f, "Ready").Right(swap - 0.05f, "Grip");
                return m;
            }
            // The slide has stayed back. A hand over the top of it draws it off its catch and lets it go.
            float end = swap + more, on = seated + 0.30f, pulled = on + 0.10f;
            m.Slide("Slide", 0f, 0.9f).Slide("Slide", on, 0.9f).Slide("Slide", pulled, 1f).Slide("Slide", pulled + 0.012f, 1f).Slide("Slide", pulled + 0.055f, 0f, Ease.Falling);
            m.Left(on, "Slide").Left(pulled, "Slide").Left(pulled + 0.015f, "Slide", new Vector3(0f, 0.008f, -0.056f), free: true, open: 0.35f);
            m.Hear(pulled + 0.045f, HandlingCue.BoltForward);
            m.Tip(on, -0.045f, 0.060f, 0.03f, -9f, -20f, -20f).Tip(pulled, -0.045f, 0.060f, 0.044f, -8f, -20f, -20f).Tip(pulled + 0.08f, -0.045f, 0.062f, 0.050f, -5f, -20f, -19f, Ease.Settling);
            m.Left(end - 0.13f, "Support").Tip(end - 0.08f, 0f, 0f, 0f, 0f, 0f, 0f).Right(end - 0.2f, "Ready").Right(end - 0.05f, "Grip");
            return m;
        }

        /// <summary>A machine pistol with its magazine ahead of the trigger, and a knob either side of its cover to cock it by.</summary>
        static GunRoutine Skorpion() => new GunRoutine { Swap = Skorpion(1.9f, 0f), SwapEmpty = Skorpion(1.9f, 0.4f) };

        static HandlingMotion Skorpion(float swap, float more)
        {
            var m = new HandlingMotion(swap + more);
            const float grab = 0.24f, freed = 0.40f, gone = 0.64f, back = 0.72f, below = 1.06f, seated = 1.28f;
            var at = new Vector3(-0.04f, 0.080f, 0.04f);
            var turn = new Vector3(-15f, -28f, -46f);
            m.Tip(0f, 0f, 0f, 0f, 0f, 0f, 0f).Tip(0.22f, at.x, at.y, at.z, turn.x, turn.y, turn.z);
            Jog(m, seated, at, turn, new Vector3(0f, 0.012f, 0f), new Vector3(-3f, 0f, 1f));
            m.Right(0f, "Grip").Right(0.10f, "Ready");
            m.Left(0f, "Support").Left(grab, "Mag").Left(seated + 0.05f, "Mag");
            Vector3 hip = Seen(turn, Pouch);
            m.Carry("Mag", grab + 0.03f, Vector3.zero).Carry("Mag", freed, new Vector3(0f, -0.05f, 0f)).Carry("Mag", gone, hip, PouchTurn).Carry("Mag", back, hip, PouchTurn);
            m.Carry("Mag", below, new Vector3(0f, -0.06f, 0f), new Vector3(0f, 0f, -4f)).Carry("Mag", seated, Vector3.zero, Vector3.zero, Ease.Falling);
            m.Hear(grab + 0.06f, HandlingCue.MagazineOut).Hear(seated - 0.03f, HandlingCue.MagazineIn);
            float end = swap + more;
            if (more > 0f)
            {
                const float on = seated + 0.34f, pulled = on + 0.13f;
                m.Left(on, "Slide").Left(pulled, "Slide").Left(pulled + 0.015f, "Slide", new Vector3(0f, 0.008f, -0.048f), free: true, open: 0.35f);
                m.Slide("Bolt", on, 0f).Slide("Bolt", pulled, 1f).Slide("Bolt", pulled + 0.012f, 1f).Slide("Bolt", pulled + 0.055f, 0f, Ease.Falling);
                m.Hear(pulled - 0.03f, HandlingCue.BoltBack).Hear(pulled + 0.045f, HandlingCue.BoltForward);
                m.Tip(on, -0.045f, 0.055f, 0.03f, -8f, -20f, -14f).Tip(pulled + 0.08f, -0.045f, 0.057f, 0.045f, -4f, -20f, -13f, Ease.Settling);
            }
            m.Left(end - 0.13f, "Support").Tip(end - 0.07f, 0f, 0f, 0f, 0f, 0f, 0f).Right(end - 0.2f, "Ready").Right(end - 0.05f, "Grip");
            return m;
        }

        // ---------------------------------------------------------------- the ones that are like nothing else

        /// <summary>The magazine lies along the top, under the sight: taken by its back end, drawn out to the rear and carried down the left side.</summary>
        static GunRoutine P90() => new GunRoutine { Swap = P90(2.9f, 0f), SwapEmpty = P90(2.9f, 0.5f) };

        static HandlingMotion P90(float swap, float more)
        {
            var m = new HandlingMotion(swap + more);
            const float grab = 0.34f, drawn = 0.72f, over = 0.86f, gone = 1.10f, back = 1.22f, behind = 1.62f, entered = 1.72f, nearly = 1.98f, seated = 2.10f;
            var at = new Vector3(-0.05f, 0.035f, 0.17f);
            var turn = new Vector3(15f, -14f, 14f);
            m.Tip(0f, 0f, 0f, 0f, 0f, 0f, 0f).Tip(0.30f, at.x, at.y, at.z, turn.x, turn.y, turn.z);
            Jog(m, seated, at, turn, new Vector3(0f, 0f, 0.014f), new Vector3(1.5f, 0f, 0f));
            m.Right(0f, "Grip").Right(0.12f, "Ready");
            m.Left(0f, "Support").Left(grab, "Mag").Left(seated + 0.06f, "Mag");
            m.Part("Mag").Pivot = new Vector3(0f, 0.045f, -0.17f);
            // (Its front end clears the bridge the sight stands on before it goes anywhere but straight back.)
            Vector3 clear = new Vector3(0f, 0.001f, -0.238f), aside = new Vector3(-0.10f, 0.03f, -0.20f), hip = Seen(turn, new Vector3(-0.34f, -0.34f, -0.20f));
            var asideTurn = new Vector3(0f, -10f, 24f);
            var hipTurn = new Vector3(20f, -20f, 50f);
            m.Carry("Mag", grab + 0.05f, Vector3.zero).Carry("Mag", grab + 0.12f, new Vector3(0f, 0f, -0.008f)).Carry("Mag", drawn, clear);
            m.Carry("Mag", over, aside, asideTurn, Ease.Straight).Carry("Mag", gone, hip, hipTurn, Ease.Settling).Carry("Mag", back, hip, hipTurn);
            m.Carry("Mag", behind, aside, asideTurn).Carry("Mag", entered, clear).Carry("Mag", nearly, new Vector3(0f, 0f, -0.012f)).Carry("Mag", seated, Vector3.zero, Vector3.zero, Ease.Falling);
            m.Hear(grab + 0.08f, HandlingCue.MagazineOut).Hear(seated - 0.02f, HandlingCue.MagazineIn);
            float end = swap + more;
            if (more > 0f)
            {
                const float on = seated + 0.42f, pulled = on + 0.15f;
                m.Left(on, "Charge").Left(pulled, "Charge").Left(pulled + 0.02f, "Charge", new Vector3(-0.006f, 0.004f, -0.048f), free: true, open: 0.4f);
                m.Slide("Charge", on + 0.02f, 0f).Slide("Charge", pulled, 1f).Slide("Charge", pulled + 0.02f, 1f).Slide("Charge", pulled + 0.07f, 0f, Ease.Falling);
                m.Hear(pulled - 0.04f, HandlingCue.BoltBack).Hear(pulled + 0.06f, HandlingCue.BoltForward);
                m.Tip(on, -0.03f, 0.06f, 0.07f, -6f, -24f, -16f).Tip(pulled + 0.02f, -0.03f, 0.058f, 0.052f, -7f, -24f, -16f);
            }
            m.Left(end - 0.18f, "Support").Tip(end - 0.08f, 0f, 0f, 0f, 0f, 0f, 0f).Right(end - 0.24f, "Ready").Right(end - 0.06f, "Grip");
            return m;
        }

        /// <summary>A belt from a box: the cover up, the box off and a new one on, the belt laid in, the cover shut, and the handle worked.</summary>
        static GunRoutine MachineGun() => new GunRoutine { Swap = MachineGun(6.2f, 0f), SwapEmpty = MachineGun(6.2f, 0.6f) };

        static HandlingMotion MachineGun(float swap, float more)
        {
            var m = new HandlingMotion(swap + more);
            var at = new Vector3(-0.05f, 0.065f, 0.06f);
            var turn = new Vector3(0f, -30f, -8f);
            // Rolled further to bring the box to the left hand.
            var low = new Vector3(-0.05f, 0.085f, 0.06f);
            var lowTurn = new Vector3(-13f, -30f, -32f);
            m.Tip(0f, 0f, 0f, 0f, 0f, 0f, 0f).Tip(0.42f, at.x, at.y, at.z, turn.x, turn.y, turn.z);
            m.Right(0f, "Grip").Right(0.14f, "Ready");
            // The cover.
            m.Left(0f, "Support").Left(0.50f, "Cover").Left(0.98f, "Cover");
            m.Turn("Cover", 0.58f, 0f).Turn("Cover", 0.98f, 1f, Ease.Settling).Hear(0.58f, HandlingCue.Open);
            m.Tip(0.60f, at.x, at.y - 0.004f, at.z, turn.x + 1f, turn.y, turn.z).Tip(1.0f, at.x, at.y, at.z, turn.x, turn.y, turn.z);
            // The box, and the belt that is still in it.
            Vector3 hip = Seen(lowTurn, new Vector3(-0.27f, -0.34f, -0.18f)), boxTurn = new Vector3(12f, -12f, -14f);
            m.Tip(1.45f, low.x, low.y, low.z, lowTurn.x, lowTurn.y, lowTurn.z).Tip(3.36f, low.x, low.y, low.z, lowTurn.x, lowTurn.y, lowTurn.z);
            m.Left(1.52f, "Mag").Left(3.60f, "Mag");
            foreach (string part in new[] { "Mag", "Belt" })
            {
                m.Carry(part, 1.62f, Vector3.zero).Carry(part, 1.84f, new Vector3(0f, -0.06f, 0f)).Carry(part, 2.22f, hip, boxTurn).Carry(part, 2.50f, hip, boxTurn);
                m.Carry(part, 3.10f, new Vector3(0f, -0.07f, 0f), new Vector3(0f, 0f, -3f)).Carry(part, 3.40f, Vector3.zero, Vector3.zero, Ease.Falling);
            }
            m.Show("Belt", 0f, true).Show("Belt", 1.62f, false).Show("Belt", 3.98f, true);
            m.Hear(1.64f, HandlingCue.MagazineOut).Hear(3.38f, HandlingCue.MagazineIn);
            m.Tip(3.44f, low.x, low.y + 0.012f, low.z, lowTurn.x - 2f, lowTurn.y, lowTurn.z + 1f, Ease.Settling).Tip(3.62f, low.x, low.y, low.z, lowTurn.x, lowTurn.y, lowTurn.z);
            // The belt drawn up and laid across the feed.
            m.Left(3.92f, "Belt", new Vector3(0.03f, -0.05f, 0f), open: 0.2f).Left(4.10f, "Belt").Left(4.24f, "Belt").Hear(4.12f, HandlingCue.RoundIn);
            m.Tip(3.98f, at.x, at.y + 0.01f, at.z, turn.x, turn.y, turn.z);
            // The cover shut, and patted down.
            m.Left(4.52f, "Cover").Left(4.86f, "Cover").Turn("Cover", 4.56f, 1f).Turn("Cover", 4.84f, 0f, Ease.Falling).Hear(4.83f, HandlingCue.Close);
            m.Tip(4.80f, at.x, at.y + 0.01f, at.z, turn.x, turn.y, turn.z).Tip(4.90f, at.x, at.y - 0.008f, at.z, turn.x + 2f, turn.y, turn.z, Ease.Settling);
            m.Left(4.96f, "Cover").Left(5.36f, "Support");
            float end = swap + more;
            // The handle pulled right back and pushed home. Always: a belt feeds nothing until it is.
            float on = more > 0f ? 5.62f : 5.36f, pulled = on + 0.24f, home = pulled + 0.20f;
            m.Right(on - 0.26f, "Ready").Right(on, "Bolt").Right(home, "Bolt").Right(home + 0.30f, "Grip");
            m.Slide("Bolt", on + 0.02f, 0f).Slide("Bolt", pulled, 1f).Slide("Bolt", pulled + 0.04f, 1f).Slide("Bolt", home, 0f);
            m.Hear(pulled - 0.04f, HandlingCue.BoltBack).Hear(home - 0.03f, HandlingCue.BoltForward);
            m.Tip(on, -0.05f, 0.075f, 0.05f, -14f, -20f, 27f).Tip(pulled, -0.05f, 0.072f, 0.024f, -15f, -20f, 28f).Tip(home, -0.05f, 0.076f, 0.056f, -13f, -20f, 26f);
            m.Tip(end - 0.04f, 0f, 0f, 0f, 0f, 0f, 0f);
            return m;
        }

        /// <summary>The cylinder swung out, the cases knocked out with the muzzle up, six more dropped in with it down, and shut.</summary>
        static GunRoutine Revolver()
        {
            var m = new HandlingMotion(2.6f);
            m.Right(0f, "Grip").Right(0.10f, "Ready").Right(2.38f, "Ready").Right(2.55f, "Grip");
            m.Tip(0f, 0f, 0f, 0f, 0f, 0f, 0f).Tip(0.24f, -0.045f, 0.065f, 0.03f, -10f, -30f, -26f).Tip(0.52f, -0.05f, 0.085f, 0.04f, -48f, -26f, -22f);
            // Struck once with the palm: the cases jump back out of it.
            m.Tip(0.66f, -0.05f, 0.085f, 0.04f, -48f, -26f, -22f).Tip(0.72f, -0.05f, 0.070f, 0.04f, -51f, -26f, -22f, Ease.Settling).Tip(0.94f, -0.05f, 0.080f, 0.04f, -26f, -30f, -14f);
            m.Tip(1.20f, -0.05f, 0.070f, 0.04f, 14f, -34f, 2f).Tip(1.70f, -0.05f, 0.070f, 0.04f, 14f, -34f, 2f).Tip(2.02f, -0.04f, 0.055f, 0.03f, 0f, -20f, -10f).Tip(2.52f, 0f, 0f, 0f, 0f, 0f, 0f);
            m.Turn("Crane", 0.22f, 0f).Turn("Crane", 0.42f, 1f, Ease.Settling).Turn("Crane", 1.84f, 1f).Turn("Crane", 1.98f, 0f, Ease.Falling);
            m.Hear(0.24f, HandlingCue.Open).Hear(1.97f, HandlingCue.Close);
            m.Left(0f, "Support").Left(0.20f, "Support", new Vector3(-0.012f, 0f, 0.03f), open: 0.6f).Left(0.42f, "Support", new Vector3(-0.05f, 0.02f, 0.07f), open: 0.8f);
            m.Left(0.60f, "Support", new Vector3(-0.045f, 0.03f, 0.115f), open: 0.7f).Left(0.68f, "Support", new Vector3(-0.045f, 0.03f, 0.080f), open: 0.7f).Left(0.76f, "Support", new Vector3(-0.055f, 0.02f, 0.11f), open: 0.7f);
            var hip = new Vector3(-0.12f, -0.34f, -0.18f);
            // (Down to the belt by itself: what it is to pick up only gets there as the cases land.)
            m.Left(0.985f, "Support", hip, open: 0.6f).Left(1.12f, "Mag").Left(1.64f, "Mag");
            // (The six cases go; the six rounds come, held together.)
            m.Slide("Mag", 0.64f, 0f).Slide("Mag", 0.70f, 0.9f, Ease.Settling).Slide("Mag", 0.80f, 1f).Slide("Mag", 0.99f, 1f).Slide("Mag", 1f, 0f, Ease.Straight);
            m.Carry("Mag", 0.72f, Vector3.zero).Carry("Mag", 0.98f, new Vector3(0f, -0.26f, -0.30f), new Vector3(50f, 10f, 30f), Ease.Falling);
            m.Show("Mag", 0f, true).Show("Mag", 0.98f, false).Show("Mag", 1.0f, true).Hear(0.70f, HandlingCue.MagazineOut);
            m.Carry("Mag", 0.981f, hip, new Vector3(-30f, 0f, -20f), Ease.Straight).Carry("Mag", 1.12f, hip, new Vector3(-30f, 0f, -20f)).Carry("Mag", 1.44f, new Vector3(0f, 0f, -0.058f));
            m.Carry("Mag", 1.60f, Vector3.zero, Vector3.zero, Ease.Falling).Hear(1.57f, HandlingCue.RoundIn);
            // The heel of the hand pushes the cylinder home.
            m.Left(1.84f, "Support", new Vector3(-0.055f, 0.03f, 0.055f), open: 0.8f).Left(1.98f, "Support", new Vector3(-0.012f, 0.02f, 0.05f), open: 0.6f).Left(2.30f, "Support");
            return new GunRoutine { Swap = m, SwapEmpty = m };
        }

        /// <summary>The lever over, the barrels broken open, two shells out and two in, and shut with a snap.</summary>
        static GunRoutine Double()
        {
            var m = new HandlingMotion(2.2f);
            m.Right(0f, "Grip").Right(0.10f, "Ready").Right(1.98f, "Ready").Right(2.14f, "Grip");
            m.Tip(0f, 0f, 0f, 0f, 0f, 0f, 0f).Tip(0.24f, -0.05f, 0.03f, -0.02f, -8f, 8f, -6f).Tip(0.48f, -0.06f, 0.05f, -0.03f, -24f, 10f, -10f);
            m.Tip(1.66f, -0.06f, 0.05f, -0.03f, -24f, 10f, -10f).Tip(1.84f, -0.04f, 0.035f, -0.02f, 4f, 6f, -5f, Ease.Falling).Tip(2.12f, 0f, 0f, 0f, 0f, 0f, 0f);
            m.Turn("Lever", 0.10f, 0f).Turn("Lever", 0.20f, 1f).Turn("Lever", 0.50f, 1f).Turn("Lever", 0.60f, 0.6f).Turn("Lever", 1.80f, 0.6f).Turn("Lever", 1.86f, 0f, Ease.Falling);
            m.Turn("Barrels", 0.20f, 0f).Turn("Barrels", 0.44f, 1f, Ease.Falling).Turn("Barrels", 1.62f, 1f).Turn("Barrels", 1.82f, 0f, Ease.Falling);
            m.Hear(0.20f, HandlingCue.Open).Hear(1.81f, HandlingCue.Close);
            // The old shells jump back as it opens, over the shoulder.
            m.Slide("Mag", 0.40f, 0f).Slide("Mag", 0.52f, 1f, Ease.Settling).Slide("Mag", 0.80f, 1f).Slide("Mag", 1.32f, 1f).Slide("Mag", 1.46f, 0f);
            m.Carry("Mag", 0.48f, Vector3.zero).Carry("Mag", 0.74f, new Vector3(0.05f, 0.05f, -0.28f), new Vector3(-60f, 0f, 20f), Ease.Straight);
            m.Show("Mag", 0f, true).Show("Mag", 0.74f, false).Show("Mag", 0.80f, true).Hear(0.44f, HandlingCue.MagazineOut);
            var hip = new Vector3(-0.17f, -0.40f, -0.16f);
            m.Carry("Mag", 0.741f, hip, new Vector3(-20f, 0f, 0f), Ease.Straight).Carry("Mag", 0.90f, hip, new Vector3(-20f, 0f, 0f)).Carry("Mag", 1.26f, new Vector3(0f, 0.012f, -0.012f)).Carry("Mag", 1.34f, Vector3.zero);
            m.Hear(1.38f, HandlingCue.RoundIn).Hear(1.45f, HandlingCue.RoundIn);
            m.Left(0f, "Support").Left(0.46f, "Support").Left(0.745f, "Support", hip, open: 0.6f).Left(0.90f, "Mag").Left(1.47f, "Mag").Left(1.68f, "Support");
            return new GunRoutine { Swap = m, SwapEmpty = m };
        }

        /// <summary>A pump shotgun: rolled over, and shells pushed up into the tube one after another.</summary>
        static GunRoutine Pump()
        {
            var at = new Vector3(-0.02f, 0.090f, 0.05f);
            var turn = new Vector3(-13f, -26f, -62f);
            Vector3 hip = Seen(turn, new Vector3(-0.20f, -0.33f, -0.14f));
            var hipTurn = new Vector3(20f, 0f, 10f);

            var open = new HandlingMotion(0.35f);
            open.Right(0f, "Grip").Right(0.12f, "Ready").Tip(0f, 0f, 0f, 0f, 0f, 0f, 0f).Tip(0.32f, at.x, at.y, at.z, turn.x, turn.y, turn.z);
            open.Carry("Round", 0f, hip, hipTurn).Slide("Round", 0f, 1f).Show("Round", 0f, true).Left(0f, "Support").Left(0.34f, "Round");

            var round = new HandlingMotion(0.5f);
            round.Right(0f, "Ready").Tip(0f, at.x, at.y, at.z, turn.x, turn.y, turn.z).Tip(0.30f, at.x, at.y, at.z, turn.x, turn.y, turn.z)
                .Tip(0.36f, at.x, at.y + 0.004f, at.z + 0.006f, turn.x - 1f, turn.y, turn.z + 1f, Ease.Settling).Tip(0.5f, at.x, at.y, at.z, turn.x, turn.y, turn.z);
            round.Show("Round", 0f, true).Show("Round", 0.375f, false).Left(0f, "Round").Left(0.36f, "Round").Left(0.41f, "Round", open: 0.4f).Left(0.5f, "Round");
            // (Once it is in and out of sight it goes back with the hand, to be the next one.)
            round.Carry("Round", 0f, hip, hipTurn).Carry("Round", 0.19f, new Vector3(0f, -0.035f, -0.006f), new Vector3(8f, 0f, 0f)).Carry("Round", 0.25f, Vector3.zero).Carry("Round", 0.376f, Vector3.zero).Carry("Round", 0.5f, hip, hipTurn);
            round.Slide("Round", 0f, 1f).Slide("Round", 0.25f, 1f).Slide("Round", 0.35f, 0f).Slide("Round", 0.376f, 0f).Slide("Round", 0.5f, 1f).Hear(0.33f, HandlingCue.RoundIn);

            HandlingMotion Close(bool rack)
            {
                var close = new HandlingMotion(rack ? 0.62f : 0.34f);
                close.Right(0f, "Ready").Right(0.22f, "Ready").Right(0.34f, "Grip").Tip(0f, at.x, at.y, at.z, turn.x, turn.y, turn.z).Show("Round", 0f, false);
                close.Carry("Round", 0f, hip, hipTurn).Slide("Round", 0f, 1f).Left(0f, "Round").Left(0.24f, "Support");
                if (rack)
                {
                    close.Slide("Pump", 0.26f, 0f).Slide("Pump", 0.37f, 1f).Slide("Pump", 0.50f, 0f).Hear(0.35f, HandlingCue.BoltBack).Hear(0.48f, HandlingCue.BoltForward);
                    close.Tip(0.26f, -0.01f, 0.02f, -0.01f, -3f, 3f, -6f).Tip(0.37f, -0.01f, 0.02f, -0.02f, -4f, 3f, -4f);
                }
                return close.Tip(rack ? 0.60f : 0.32f, 0f, 0f, 0f, 0f, 0f, 0f);
            }
            return new GunRoutine { Open = open, Round = round, Close = Close(false), CloseEmpty = Close(true) };
        }

        /// <summary>A bolt rifle under a scope: the right hand opens the bolt, thumbs rounds in one after another, and closes it.</summary>
        static GunRoutine BoltAction()
        {
            var at = new Vector3(-0.05f, 0.075f, 0.05f);
            var turn = new Vector3(-12f, -18f, 30f);
            var hip = new Vector3(0.16f, -0.34f, -0.20f);
            var hipTurn = new Vector3(0f, 30f, 0f);

            var open = new HandlingMotion(0.5f);
            open.Left(0f, "Support").Tip(0f, 0f, 0f, 0f, 0f, 0f, 0f).Tip(0.24f, at.x, at.y, at.z, turn.x, turn.y, turn.z);
            open.Right(0f, "Grip").Right(0.18f, "Bolt").Right(0.36f, "Bolt").Right(0.5f, "Round").Show("Round", 0f, false).Carry("Round", 0f, hip, hipTurn);
            open.Turn("Bolt", 0.18f, 0f).Turn("Bolt", 0.26f, 1f).Slide("Bolt", 0.26f, 0f).Slide("Bolt", 0.36f, 1f).Hear(0.34f, HandlingCue.BoltBack);

            var round = new HandlingMotion(0.55f);
            round.Left(0f, "Support").Tip(0f, at.x, at.y, at.z, turn.x, turn.y, turn.z).Tip(0.32f, at.x, at.y, at.z, turn.x, turn.y, turn.z)
                .Tip(0.40f, at.x, at.y - 0.005f, at.z, turn.x + 1f, turn.y, turn.z, Ease.Settling).Tip(0.55f, at.x, at.y, at.z, turn.x, turn.y, turn.z);
            round.Turn("Bolt", 0f, 1f).Slide("Bolt", 0f, 1f).Show("Round", 0f, true).Show("Round", 0.42f, false);
            round.Carry("Round", 0f, hip, hipTurn).Carry("Round", 0.26f, new Vector3(0.012f, 0.030f, -0.006f), new Vector3(0f, 0f, 0f)).Carry("Round", 0.39f, Vector3.zero, Vector3.zero, Ease.Falling).Carry("Round", 0.421f, Vector3.zero).Carry("Round", 0.55f, hip, hipTurn).Hear(0.38f, HandlingCue.RoundIn);
            round.Right(0f, "Round").Right(0.40f, "Round").Right(0.55f, "Round");

            var close = new HandlingMotion(0.6f);
            close.Left(0f, "Support").Tip(0f, at.x, at.y, at.z, turn.x, turn.y, turn.z).Tip(0.30f, at.x, at.y, at.z, turn.x, turn.y, turn.z).Tip(0.58f, 0f, 0f, 0f, 0f, 0f, 0f);
            close.Carry("Round", 0f, hip, hipTurn).Right(0f, "Round").Right(0.18f, "Bolt").Right(0.36f, "Bolt").Right(0.56f, "Grip").Show("Round", 0f, false);
            close.Slide("Bolt", 0.18f, 1f).Slide("Bolt", 0.28f, 0f).Turn("Bolt", 0.28f, 1f).Turn("Bolt", 0.36f, 0f).Hear(0.27f, HandlingCue.BoltForward);

            // After each shot: up, back, forward and down.
            var work = new HandlingMotion(0.98f);
            work.Left(0f, "Support").Right(0f, "Grip").Right(0.16f, "Grip").Right(0.34f, "Bolt").Right(0.74f, "Bolt").Right(0.95f, "Grip").Show("Round", 0f, false);
            work.Turn("Bolt", 0.34f, 0f).Turn("Bolt", 0.42f, 1f).Turn("Bolt", 0.66f, 1f).Turn("Bolt", 0.74f, 0f).Slide("Bolt", 0.42f, 0f).Slide("Bolt", 0.53f, 1f).Slide("Bolt", 0.56f, 1f).Slide("Bolt", 0.66f, 0f);
            work.Hear(0.50f, HandlingCue.BoltBack).Hear(0.65f, HandlingCue.BoltForward);
            work.Tip(0f, 0f, 0f, 0f, 0f, 0f, 0f).Tip(0.16f, 0f, 0f, 0f, 0f, 0f, 0f).Tip(0.38f, -0.02f, 0.012f, -0.01f, -2f, 2f, 12f).Tip(0.53f, -0.02f, 0.012f, -0.022f, -3f, 2f, 13f).Tip(0.66f, -0.02f, 0.012f, -0.004f, -1f, 2f, 12f).Tip(0.92f, 0f, 0f, 0f, 0f, 0f, 0f);
            return new GunRoutine { Open = open, Round = round, Close = close, CloseEmpty = close, Work = work };
        }

        /// <summary>A six-shot launcher: the drum swung out, a grenade into each chamber as it is turned, and shut.</summary>
        static GunRoutine Drum()
        {
            var at = new Vector3(-0.10f, 0.06f, -0.02f);
            var turn = new Vector3(-14f, 16f, 6f);
            var hip = new Vector3(-0.18f, -0.34f, -0.18f);
            var hipTurn = new Vector3(20f, 0f, -20f);

            var open = new HandlingMotion(0.8f);
            open.Right(0f, "Grip").Right(0.14f, "Ready").Tip(0f, 0f, 0f, 0f, 0f, 0f, 0f).Tip(0.34f, at.x, at.y, at.z, turn.x - 20f, turn.y, turn.z).Tip(0.52f, at.x, at.y, at.z, turn.x - 20f, turn.y, turn.z).Tip(0.78f, at.x, at.y, at.z, turn.x, turn.y, turn.z);
            open.Turn("Crane", 0.16f, 0f).Turn("Crane", 0.42f, 1f, Ease.Settling).Hear(0.18f, HandlingCue.Open).Hear(0.50f, HandlingCue.MagazineOut);
            open.Left(0f, "Support").Left(0.18f, "Support", new Vector3(-0.03f, 0.01f, -0.10f), open: 0.7f).Left(0.42f, "Support", new Vector3(-0.12f, 0.0f, -0.10f), open: 0.8f).Left(0.78f, "Round");
            open.Slide("Round", 0f, 1f).Carry("Round", 0f, hip, hipTurn).Show("Round", 0f, false).Show("Round", 0.55f, true);

            var round = new HandlingMotion(0.75f);
            round.Right(0f, "Ready").Turn("Crane", 0f, 1f).Tip(0f, at.x, at.y, at.z, turn.x, turn.y, turn.z);
            round.Show("Round", 0f, true).Show("Round", 0.48f, false).Slide("Round", 0f, 1f).Slide("Round", 0.35f, 1f).Slide("Round", 0.47f, 0f).Slide("Round", 0.481f, 0f).Slide("Round", 0.75f, 1f).Hear(0.45f, HandlingCue.RoundIn);
            round.Carry("Round", 0f, hip, hipTurn).Carry("Round", 0.35f, Vector3.zero).Carry("Round", 0.481f, Vector3.zero).Carry("Round", 0.75f, hip, hipTurn);
            round.Left(0f, "Round").Left(0.47f, "Round").Left(0.54f, "Round", open: 0.4f).Left(0.75f, "Round");
            // (Turned to the next chamber with a flick of the fingers on the way back.)
            round.Turn("Cylinder", 0.50f, 0f).Turn("Cylinder", 0.64f, 1f, Ease.Settling);

            var close = new HandlingMotion(0.55f);
            close.Right(0f, "Ready").Right(0.40f, "Ready").Right(0.52f, "Grip").Tip(0f, at.x, at.y, at.z, turn.x, turn.y, turn.z).Tip(0.22f, at.x, at.y, at.z, turn.x, turn.y, turn.z).Tip(0.53f, 0f, 0f, 0f, 0f, 0f, 0f);
            close.Carry("Round", 0f, hip, hipTurn).Slide("Round", 0f, 1f).Left(0f, "Round").Left(0.16f, "Support", new Vector3(-0.12f, 0f, -0.10f), open: 0.8f).Left(0.30f, "Support", new Vector3(-0.03f, 0.01f, -0.10f), open: 0.7f).Left(0.50f, "Support");
            close.Turn("Crane", 0.16f, 1f).Turn("Crane", 0.30f, 0f, Ease.Falling).Hear(0.29f, HandlingCue.Close).Show("Round", 0f, false);
            return new GunRoutine { Open = open, Round = round, Close = close, CloseEmpty = close };
        }

        /// <summary>A rocket into the front of its tube: the launcher stood up on its grip, the rocket fetched, lined up, slid in and turned home.</summary>
        static GunRoutine Rocket(float length, float clear, float twist) =>
            new GunRoutine { Swap = Rocket(length, clear, twist, loaded: true), SwapEmpty = Rocket(length, clear, twist, loaded: false) };

        /// <param name="loaded">There are still some in it, to be drawn out first.</param>
        static HandlingMotion Rocket(float length, float clear, float twist, bool loaded)
        {
            var m = new HandlingMotion(length);
            float t = length / 4f;
            var at = new Vector3(-0.06f, -0.20f, -0.40f);
            var turn = new Vector3(-58f, -10f, 0f);
            m.Right(0f, "Grip").Right(0.16f, "Ready").Right(length - 0.3f, "Ready").Right(length - 0.08f, "Grip");
            m.Tip(0f, 0f, 0f, 0f, 0f, 0f, 0f).Tip(0.62f * t, at.x, at.y, at.z, turn.x, turn.y, turn.z);
            Jog(m, 2.36f * t, at, turn, new Vector3(0f, -0.014f, -0.004f), new Vector3(1.5f, 0f, 0f));
            m.Tip(2.95f * t, at.x, at.y, at.z, turn.x, turn.y, turn.z).Tip(length - 0.12f, 0f, 0f, 0f, 0f, 0f, 0f);
            var hip = new Vector3(-0.34f, -0.36f, -0.42f);
            var hipTurn = new Vector3(-10f, 10f, 30f);
            if (loaded)
            {
                m.Left(0f, "Support").Left(0.36f * t, "Mag");
                m.Carry("Mag", 0.38f * t, Vector3.zero).Carry("Mag", 0.66f * t, new Vector3(0f, 0f, clear)).Carry("Mag", 0.88f * t, hip, hipTurn).Hear(0.42f * t, HandlingCue.MagazineOut);
            }
            else
            {
                m.Show("Mag", 0f, false).Show("Mag", 0.80f * t, true).Carry("Mag", 0.80f * t, hip, hipTurn).Left(0f, "Support").Left(0.82f * t, "Mag");
            }
            m.Carry("Mag", 0.96f * t, hip, hipTurn).Carry("Mag", 1.62f * t, new Vector3(0f, 0.004f, clear + 0.02f), new Vector3(0f, 0f, twist)).Carry("Mag", 1.84f * t, new Vector3(0f, 0f, clear - 0.02f), new Vector3(0f, 0f, twist));
            m.Carry("Mag", 2.34f * t, Vector3.zero, new Vector3(0f, 0f, twist), Ease.Falling);
            if (twist != 0f) m.Carry("Mag", 2.56f * t, Vector3.zero);
            m.Hear(1.80f * t, HandlingCue.RoundIn).Hear(2.33f * t, HandlingCue.MagazineIn);
            return m.Left(2.62f * t, "Mag").Left(3.10f * t, "Support");
        }
    }
}
