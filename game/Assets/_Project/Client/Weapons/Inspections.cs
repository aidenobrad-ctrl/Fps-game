using UnityEngine;

namespace Recoil.Client.Weapons
{
    /// <summary>
    /// Turning a weapon over in the hands to have a look at it: the left side, then the right, and
    /// on the way whatever there is to see on that one, a full magazine, a round in the chamber, the
    /// cylinder spun. Written as the reloads are (<see cref="Reloads"/>), and only for show: every
    /// part ends where it began, and <see cref="GunHandling.Inspect"/> breaks it off for anything else.
    /// </summary>
    public static class Inspections
    {
        /// <summary>A place and a turn (degrees) for the whole gun.</summary>
        struct Pose
        {
            public Vector3 At, Turn;

            public Pose(float x, float y, float z, float pitch, float yaw, float roll)
            {
                At = new Vector3(x, y, z);
                Turn = new Vector3(pitch, yaw, roll);
            }
        }

        // The left side up to the eye with the muzzle across to the left, and the right side with it swung across to the right.
        static readonly Pose RifleLeft = new Pose(-0.075f, 0.082f, 0.075f, -15f, -40f, -42f), RifleRight = new Pose(-0.235f, 0.055f, 0.085f, -13f, 40f, 24f);
        static readonly Pose HeavyLeft = new Pose(-0.06f, 0.070f, 0.06f, -10f, -30f, -30f), HeavyRight = new Pose(-0.215f, 0.050f, 0.075f, -10f, 32f, 20f);
        static readonly Pose HandgunLeft = new Pose(-0.055f, 0.088f, 0.050f, -14f, -46f, -40f), HandgunRight = new Pose(-0.165f, 0.080f, 0.060f, -12f, 50f, 26f);
        static readonly Pose TubeLeft = new Pose(-0.09f, 0.050f, 0.05f, -8f, -24f, -16f), TubeRight = new Pose(-0.20f, 0.040f, 0.05f, -8f, 24f, 12f);

        public static HandlingMotion For(string id)
        {
            switch (id)
            {
                case "ar_m4a1": return Magazine(0.075f, null);
                case "smg_mp5": return Magazine(0.060f, null);
                case "ar_ak47": return Magazine(0.07f, "Bolt", rock: 16f, lug: new Vector3(0f, -0.03f, 0.105f));
                case "mr_svd": return Magazine(0.06f, "Bolt", rock: 14f, lug: new Vector3(0f, -0.03f, 0.115f));
                case "sg_aa12": return Chamber(RifleLeft, RifleRight, 0.4f);
                case "sr_m107": return Chamber(HeavyLeft, HeavyRight, 0.35f);
                case "lmg_pkm": return Sides(HeavyLeft, HeavyRight, 3.2f);
                case "smg_p90": return Sides(new Pose(-0.06f, 0.045f, 0.13f, -8f, -36f, -34f), new Pose(-0.20f, 0.040f, 0.13f, -8f, 40f, 24f), 3.0f);
                case "pistol_m17":
                case "pistol_m1911":
                case "pistol_deagle":
                case "pistol_93r": return SlideBack("Slide");
                case "pistol_skorpion": return SlideBack("Bolt");
                case "pistol_357": return Spun();
                case "sg_sawed_off": return Broken();
                case "sg_m870": return Pumped();
                case "sr_m24": return Opened();
                case "gl_m32": return Sides(HeavyLeft, HeavyRight, 3.2f);
                case "rl_rpg7":
                case "rl_m202": return Sides(TubeLeft, TubeRight, 3.2f);
                case "melee_fists": return Fists();
                default: return id != null && id.StartsWith("melee_", System.StringComparison.Ordinal) ? Blade() : null;
            }
        }

        static HandlingMotion Start(float length, Pose left, float up)
        {
            var m = new HandlingMotion(length);
            m.Right(0f, "Grip").Right(0.16f, "Ready").Left(0f, "Support").Tip(0f, 0f, 0f, 0f, 0f, 0f, 0f);
            return To(m, up, left);
        }

        static HandlingMotion To(HandlingMotion m, float time, Pose pose, Ease ease = Ease.Smooth) =>
            m.Tip(time, pose.At.x, pose.At.y, pose.At.z, pose.Turn.x, pose.Turn.y, pose.Turn.z, ease);

        /// <summary>Held there, but never quite still: turned a little more to the light.</summary>
        static HandlingMotion Rest(HandlingMotion m, float time, Pose pose, float pitch, float yaw, float roll) =>
            m.Tip(time, pose.At.x, pose.At.y + 0.004f, pose.At.z, pose.Turn.x + pitch, pose.Turn.y + yaw, pose.Turn.z + roll);

        /// <summary>Both hands back where they shoot from, and the gun down.</summary>
        static HandlingMotion End(HandlingMotion m)
        {
            m.Right(m.Length - 0.26f, "Ready").Right(m.Length - 0.06f, "Grip");
            return m.Tip(m.Length - 0.04f, 0f, 0f, 0f, 0f, 0f, 0f);
        }

        /// <summary>Where the left hand waits, below the gun and out of the way of looking at it.</summary>
        static readonly Vector3 Down = new Vector3(-0.05f, -0.20f, -0.06f);

        static void Aside(HandlingMotion m, float until) => m.Left(0.10f, "Support").Left(0.42f, "Support", Down, open: 0.5f).Left(until, "Support", Down, open: 0.5f);

        /// <summary>One side and the other, for what has nothing to open.</summary>
        static HandlingMotion Sides(Pose left, Pose right, float length)
        {
            HandlingMotion m = Start(length, left, 0.50f);
            Rest(m, length * 0.42f, left, 3f, -4f, 5f);
            To(m, length * 0.42f + 0.50f, right);
            Rest(m, length - 0.56f, right, -3f, 4f, -4f);
            return End(m);
        }

        /// <summary>The magazine drawn half out and tilted, to see that it is full, and pushed home; then the right side, and on some the bolt.</summary>
        static HandlingMotion Magazine(float clear, string bolt, float rock = 0f, Vector3 lug = default)
        {
            float length = bolt != null ? 4.1f : 3.7f;
            HandlingMotion m = Start(length, RifleLeft, 0.46f);
            var rocked = new Vector3(-rock, 0f, 0f);
            const float grab = 0.62f, home = 1.72f;
            m.Left(0.24f, "Support").Left(grab, "Mag").Left(home + 0.06f, "Mag").Left(home + 0.42f, "Support");
            m.Part("Mag").Pivot = lug;
            m.Carry("Mag", grab + 0.04f, Vector3.zero);
            if (rock > 0f) m.Carry("Mag", grab + 0.14f, Vector3.zero, rocked);
            m.Carry("Mag", grab + 0.36f, new Vector3(-0.012f, -clear - 0.045f, -0.01f), rocked + new Vector3(6f, 0f, -16f), Ease.Settling);
            m.Carry("Mag", home - 0.40f, new Vector3(-0.014f, -clear - 0.048f, -0.01f), rocked + new Vector3(2f, 6f, -20f));
            m.Carry("Mag", home - 0.13f, new Vector3(0f, -clear * 0.5f, 0f), rocked);
            m.Carry("Mag", home, Vector3.zero, Vector3.zero, Ease.Falling);
            m.Hear(grab + 0.08f, HandlingCue.MagazineOut).Hear(home - 0.03f, HandlingCue.MagazineIn);
            Rest(m, home - 0.05f, RifleLeft, 3f, -3f, 4f);
            Rest(m, home + 0.04f, RifleLeft, 0.5f, -3f, 5f);
            To(m, home + 0.60f, RifleRight);
            if (bolt != null) Peek(m, bolt, home + 0.74f, 0.42f);
            Rest(m, length - 0.60f, RifleRight, -3f, 4f, -4f);
            return End(m);
        }

        /// <summary>The right hand draws the handle back far enough to see brass, and lets it home.</summary>
        static void Peek(HandlingMotion m, string bolt, float on, float open)
        {
            m.Right(on - 0.30f, "Ready").Right(on, "Bolt").Right(on + 0.66f, "Bolt");
            m.Slide(bolt, on + 0.03f, 0f).Slide(bolt, on + 0.22f, open).Slide(bolt, on + 0.54f, open).Slide(bolt, on + 0.62f, 0f, Ease.Falling);
            m.Hear(on + 0.20f, HandlingCue.BoltBack).Hear(on + 0.61f, HandlingCue.BoltForward);
        }

        static HandlingMotion Chamber(Pose left, Pose right, float open)
        {
            const float length = 3.7f;
            HandlingMotion m = Start(length, left, 0.50f);
            Rest(m, 1.25f, left, 3f, -4f, 5f);
            To(m, 1.80f, right);
            Peek(m, "Bolt", 1.98f, open);
            Rest(m, length - 0.60f, right, -3f, 4f, -4f);
            return End(m);
        }

        /// <summary>A handgun: one side, the other, and the slide eased back to see what is in the chamber.</summary>
        static HandlingMotion SlideBack(string slide)
        {
            const float length = 3.5f, on = 2.10f;
            HandlingMotion m = Start(length, HandgunLeft, 0.40f);
            Aside(m, 1.78f);
            Rest(m, 0.92f, HandgunLeft, 3f, -4f, 5f);
            To(m, 1.36f, HandgunRight);
            Rest(m, 1.72f, HandgunRight, -3f, 4f, -4f);
            var over = new Pose(-0.050f, 0.066f, 0.036f, -7f, -26f, -16f);
            To(m, on, over);
            m.Left(on, "Slide").Left(on + 0.66f, "Slide").Left(length - 0.22f, "Support");
            m.Slide(slide, on + 0.04f, 0f).Slide(slide, on + 0.22f, 0.42f).Slide(slide, on + 0.52f, 0.42f).Slide(slide, on + 0.60f, 0f, Ease.Falling);
            m.Hear(on + 0.59f, HandlingCue.BoltForward);
            Rest(m, on + 0.40f, over, 5f, -4f, 7f);
            To(m, on + 0.66f, over);
            return End(m);
        }

        /// <summary>The cylinder swung out, spun with a finger, and shut.</summary>
        static HandlingMotion Spun()
        {
            const float length = 3.4f, open = 0.98f, shut = 2.46f;
            HandlingMotion m = Start(length, HandgunLeft, 0.40f);
            Rest(m, 0.80f, HandgunLeft, 3f, -4f, 5f);
            var swung = new Pose(-0.055f, 0.074f, 0.040f, -4f, -36f, -14f);
            To(m, open + 0.16f, swung);
            Rest(m, shut - 0.20f, swung, 8f, -4f, 6f);
            To(m, shut + 0.04f, swung);
            m.Turn("Crane", open, 0f).Turn("Crane", open + 0.22f, 1f, Ease.Settling).Turn("Crane", shut - 0.14f, 1f).Turn("Crane", shut, 0f, Ease.Falling);
            m.Turn("Cylinder", open + 0.42f, 0f).Turn("Cylinder", shut - 0.18f, 12f, Ease.Settling);
            // (The hand comes up to spin it, gets out of the way to look, and comes back to shut it.)
            Aside(m, open + 0.10f);
            m.Left(open + 0.38f, "Support", new Vector3(-0.055f, 0.030f, 0.060f), open: 0.6f).Left(open + 0.48f, "Support", new Vector3(-0.055f, -0.020f, 0.060f), open: 0.8f).Left(open + 0.78f, "Support", Down, open: 0.5f);
            m.Left(shut - 0.42f, "Support", Down, open: 0.5f).Left(shut - 0.16f, "Support", new Vector3(-0.055f, 0.03f, 0.055f), open: 0.8f).Left(shut, "Support", new Vector3(-0.012f, 0.02f, 0.05f), open: 0.6f).Left(shut + 0.34f, "Support");
            m.Hear(open + 0.02f, HandlingCue.Open).Hear(shut - 0.01f, HandlingCue.Close);
            return End(m);
        }

        /// <summary>A double: one side, then broken open far enough to see the brass, and snapped shut.</summary>
        static HandlingMotion Broken()
        {
            const float length = 3.3f, open = 1.30f, shut = 2.36f;
            HandlingMotion m = Start(length, RifleLeft, 0.46f);
            Rest(m, 0.95f, RifleLeft, 3f, -4f, 5f);
            var over = new Pose(-0.065f, 0.050f, -0.02f, -20f, 4f, -9f);
            To(m, open, over);
            Rest(m, shut - 0.18f, over, -4f, 3f, 4f);
            m.Tip(shut + 0.03f, -0.04f, 0.035f, -0.02f, 3f, 4f, -5f, Ease.Falling);
            m.Turn("Lever", open - 0.12f, 0f).Turn("Lever", open - 0.02f, 1f).Turn("Lever", open + 0.30f, 0.6f).Turn("Lever", shut, 0.6f).Turn("Lever", shut + 0.06f, 0f, Ease.Falling);
            m.Turn("Barrels", open, 0f).Turn("Barrels", open + 0.26f, 0.85f, Ease.Settling).Turn("Barrels", shut - 0.18f, 0.85f).Turn("Barrels", shut, 0f, Ease.Falling);
            m.Hear(open, HandlingCue.Open).Hear(shut - 0.01f, HandlingCue.Close);
            return End(m);
        }

        /// <summary>A pump gun: one side, the other, and the pump drawn back a little to see into it.</summary>
        static HandlingMotion Pumped()
        {
            const float length = 3.4f, on = 1.94f;
            HandlingMotion m = Start(length, RifleLeft, 0.46f);
            Rest(m, 1.18f, RifleLeft, 3f, -4f, 5f);
            To(m, 1.76f, RifleRight);
            m.Slide("Pump", on, 0f).Slide("Pump", on + 0.22f, 0.45f).Slide("Pump", on + 0.56f, 0.45f).Slide("Pump", on + 0.70f, 0f);
            m.Hear(on + 0.20f, HandlingCue.BoltBack).Hear(on + 0.68f, HandlingCue.BoltForward);
            Rest(m, length - 0.60f, RifleRight, -3f, 4f, -4f);
            return End(m);
        }

        /// <summary>A bolt rifle: the bolt up and back far enough to see the round, and closed on it.</summary>
        static HandlingMotion Opened()
        {
            const float length = 3.7f, on = 1.92f;
            HandlingMotion m = Start(length, RifleLeft, 0.50f);
            Rest(m, 1.20f, RifleLeft, 3f, -4f, 5f);
            To(m, 1.76f, RifleRight);
            m.Right(on - 0.30f, "Ready").Right(on, "Bolt").Right(on + 0.88f, "Bolt");
            m.Turn("Bolt", on + 0.02f, 0f).Turn("Bolt", on + 0.14f, 1f).Turn("Bolt", on + 0.74f, 1f).Turn("Bolt", on + 0.86f, 0f);
            m.Slide("Bolt", on + 0.14f, 0f).Slide("Bolt", on + 0.32f, 0.55f).Slide("Bolt", on + 0.58f, 0.55f).Slide("Bolt", on + 0.74f, 0f);
            m.Hear(on + 0.28f, HandlingCue.BoltBack).Hear(on + 0.72f, HandlingCue.BoltForward);
            Rest(m, length - 0.60f, RifleRight, -3f, 4f, -4f);
            return End(m);
        }

        /// <summary>Anything with an edge: one flat to the light, turned over in the wrist, and the other.</summary>
        static HandlingMotion Blade()
        {
            const float length = 2.6f;
            var m = new HandlingMotion(length);
            m.Right(0f, "Grip").Left(0f, "Support").Tip(0f, 0f, 0f, 0f, 0f, 0f, 0f);
            m.Tip(0.38f, -0.090f, 0.055f, 0.03f, -12f, -38f, -34f).Tip(0.95f, -0.095f, 0.060f, 0.03f, -8f, -44f, -26f);
            m.Tip(1.30f, -0.075f, 0.070f, 0.02f, -24f, -10f, 62f).Tip(1.95f, -0.080f, 0.068f, 0.02f, -20f, -18f, 72f);
            return m.Tip(length - 0.04f, 0f, 0f, 0f, 0f, 0f, 0f);
        }

        /// <summary>No weapon: the fists brought up, turned to look at the knuckles, and shaken out.</summary>
        static HandlingMotion Fists()
        {
            const float length = 2.0f;
            var m = new HandlingMotion(length);
            m.Right(0f, "Grip").Left(0f, "Support").Tip(0f, 0f, 0f, 0f, 0f, 0f, 0f);
            m.Tip(0.36f, 0f, 0.05f, -0.03f, -14f, 0f, 9f).Tip(0.80f, 0f, 0.052f, -0.03f, -18f, 0f, -9f).Tip(1.20f, 0f, 0.045f, -0.02f, -8f, 0f, 5f);
            return m.Tip(length - 0.04f, 0f, 0f, 0f, 0f, 0f, 0f);
        }
    }
}
