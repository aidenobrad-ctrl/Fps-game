using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;
using UnityEngine;
using Recoil.Client.Visuals;
using Recoil.Client.Weapons;

namespace Recoil.Tests
{
    /// <summary>The hands on every weapon, and what they do with it: played through as the game plays them, on the real files.</summary>
    public class HandlingTests
    {
        const float Dt = 1f / 60f;
        static readonly string[] Perround = { "sg_m870", "sr_m24", "gl_m32" };

        static string Project(string path)
        {
            string root = Environment.GetEnvironmentVariable("RECOIL_PROJECT") ?? "";
            string there = Path.Combine(root, "Assets/_Project", path);
            return File.Exists(there) || Directory.Exists(there) ? there : "Assets/_Project/" + path;
        }

        static Dictionary<string, Dictionary<string, HandHold>> Holds() => HandHolds.Parse(File.ReadAllBytes(Project("Resources/Models/Handling.bytes")));

        static List<string> Guns() =>
            Directory.GetFiles(Project("Resources/Models/Weapons"), "*.bytes").Select(Path.GetFileNameWithoutExtension).OrderBy(id => id, StringComparer.Ordinal).ToList();

        static Dictionary<string, GunPart> Parts(string id)
        {
            var parts = new Dictionary<string, GunPart>();
            foreach (ModelData model in ModelFile.ParseSet(File.ReadAllBytes(Project("Resources/Models/Weapons/" + id + ".bytes"))).Models)
            {
                if (!model.Name.StartsWith(id + ".", StringComparison.Ordinal)) continue;
                string name = model.Name.Substring(id.Length + 1);
                if (name != "Irons" && name != "Mount" && name != "Stock") parts[name] = new GunPart(null, PartMotion.Of(model.Points));
            }
            return parts;
        }

        static IEnumerable<HandlingMotion> Motions(GunRoutine r) => new[] { r.Swap, r.SwapEmpty, r.Open, r.Round, r.Close, r.CloseEmpty, r.Work }.Where(m => m != null);

        static GunHandling Handling(string id, out Dictionary<string, GunPart> parts) =>
            new GunHandling(parts = Parts(id), Holds()[id], Reloads.For(id), new GunHandling.Fit { Stretch = 1f });

        /// <summary>A whole reload and the moment after it, frame by frame, at the gun's own pace.</summary>
        static void Play(GunHandling hands, string id, int rounds, int capacity, Action<float> each)
        {
            bool byRound = Perround.Contains(id);
            GunRoutine routine = Reloads.For(id);
            float intro = byRound ? routine.Open.Length : 0f, round = byRound ? routine.Round.Length : 1f;
            float total = byRound ? intro + round * (capacity - rounds) : (rounds <= 0 ? routine.SwapEmpty : routine.Swap).Length;
            for (float time = 0f; time < total + 1.2f; time += Dt)
            {
                bool loading = time < total;
                int now = !loading ? capacity : byRound ? rounds + Mathf.Max(0, (int)((time - intro) / round)) : rounds;
                hands.Tick(new HandlingInput { Reloading = loading, Elapsed = time, Total = total, IntroTime = intro, RoundTime = byRound ? round : 0f, Rounds = now, Capacity = capacity }, Dt);
                each(time);
            }
        }

        [Test]
        public void EveryGun_CanBeLoaded_WithHoldsAndPartsThatItHas()
        {
            Dictionary<string, Dictionary<string, HandHold>> holds = Holds();
            Assert.That(Guns(), Is.Not.Empty);
            foreach (string id in Guns())
            {
                GunRoutine routine = Reloads.For(id);
                Assert.That(routine, Is.Not.Null, id + " has no reload");
                Assert.That(routine.Round != null ? routine.Open != null && routine.Close != null && routine.CloseEmpty != null : routine.Swap != null && routine.SwapEmpty != null, id + ": all of its reload");
                Assert.That(routine.Round != null, Is.EqualTo(Perround.Contains(id)), id + ": loaded a round at a time, or all at once");
                Assert.That(holds.ContainsKey(id), id + " has no holds");
                Dictionary<string, GunPart> parts = Parts(id);
                foreach (HandlingMotion motion in Motions(routine))
                {
                    foreach (HandlingMotion.HandKey key in motion.LeftKeys)
                        Assert.That(holds[id].ContainsKey(key.Hold) && (holds[id][key.Hold].Left || !motion.RightKeys.Any(k => k.Hold == key.Hold)), id + ": the left hand's " + key.Hold);
                    foreach (HandlingMotion.HandKey key in motion.RightKeys)
                        Assert.That(holds[id].ContainsKey(key.Hold) && !holds[id][key.Hold].Left, id + ": the right hand's " + key.Hold);
                    foreach (string part in motion.Parts.Keys) Assert.That(parts.ContainsKey(part), id + " has no " + part);
                    foreach ((float time, HandlingCue _) in motion.Cues) Assert.That(time, Is.InRange(0f, motion.Length), id + ": heard within it");
                    foreach (List<HandlingMotion.HandKey> keys in new[] { motion.LeftKeys, motion.RightKeys })
                    {
                        for (int i = 1; i < keys.Count; i++) Assert.That(keys[i].Time, Is.GreaterThanOrEqualTo(keys[i - 1].Time - 1e-4f), id + ": in order, " + keys[i].Hold);
                        if (keys.Count > 0) Assert.That(keys[keys.Count - 1].Time, Is.LessThanOrEqualTo(motion.Length + 1e-4f), id + ": done in time");
                    }
                }
                foreach (HandHold hold in holds[id].Values)
                {
                    Assert.That(hold.Part == null || parts.ContainsKey(hold.Part), id + " " + hold.Name + " is on a part it has not got");
                    Assert.That(hold.Wrist.At.magnitude, Is.LessThan(0.9f), id + " " + hold.Name);
                }
            }
        }

        [Test]
        public void Shooting_PullsTheTrigger_AndTheFingerWithIt()
        {
            int index = Array.IndexOf(HandHolds.JointNames, "Index2");
            foreach (string id in Guns())
            {
                GunHandling hands = Handling(id, out Dictionary<string, GunPart> parts);
                Assert.That(parts.ContainsKey("Trigger"), id + " has a trigger that moves");
                for (int i = 0; i < 30; i++) hands.Tick(new HandlingInput { Rounds = 2, Capacity = 4 }, Dt);
                Quaternion resting = hands.Right.Joints[index];
                Assert.That(Quaternion.Angle(parts["Trigger"].Now.Turn, Quaternion.identity), Is.LessThan(0.1f), id + ": forward, let go");

                // Held back, as on a gun that goes on firing.
                hands.Fired();
                float pulled = 0f;
                for (int i = 0; i < 6; i++)
                {
                    hands.Tick(new HandlingInput { Rounds = 1, Capacity = 4, Trigger = true }, Dt);
                    pulled = Mathf.Max(pulled, Quaternion.Angle(parts["Trigger"].Now.Turn, Quaternion.identity));
                }
                Assert.That(pulled, Is.GreaterThan(10f), id + ": right back");
                if (!hands.Busy) Assert.That(Quaternion.Angle(resting, hands.Right.Joints[index]), Is.GreaterThan(5f), id + ": by the finger");

                for (int i = 0; i < 150; i++) hands.Tick(new HandlingInput { Rounds = 1, Capacity = 4 }, Dt);
                Assert.That(Quaternion.Angle(parts["Trigger"].Now.Turn, Quaternion.identity), Is.LessThan(0.1f), id + ": and forward again");
                // (Which way it points: the holds are stored rounded off, too roughly for an angle between two of them.)
                Assert.That((resting * Vector3.forward - hands.Right.Joints[index] * Vector3.forward).magnitude, Is.LessThan(0.004f), id + ": the finger too");
            }
        }

        [Test]
        public void LookingAWeaponOver_UsesWhatItHas_EndsWhereItBegan_AndStopsForAnythingElse()
        {
            Dictionary<string, Dictionary<string, HandHold>> holds = Holds();
            foreach (string id in Guns().Concat(holds.Keys.Where(k => k.StartsWith("melee_", StringComparison.Ordinal))))
            {
                HandlingMotion look = Reloads.For(id)?.Look;
                Assert.That(look, Is.Not.Null, id);
                bool gun = !id.StartsWith("melee_", StringComparison.Ordinal);
                foreach (HandlingMotion.HandKey key in look.RightKeys.Concat(look.LeftKeys))
                    Assert.That(holds[id].ContainsKey(key.Hold) || (!gun && key.Hold == "Support"), id + " has no " + key.Hold);
                if (!gun) continue;
                Dictionary<string, GunPart> has = Parts(id);
                foreach (string part in look.Parts.Keys) Assert.That(has.ContainsKey(part), id + " has no " + part);
                foreach ((float time, HandlingCue _) in look.Cues) Assert.That(time, Is.InRange(0f, look.Length), id);

                foreach (int broken in new[] { 0, 1, 2, 3 })
                {
                    GunHandling hands = Handling(id, out Dictionary<string, GunPart> parts);
                    var still = new HandlingInput { Rounds = 3, Capacity = 4 };
                    for (int i = 0; i < 30; i++) hands.Tick(still, Dt);
                    Placed right = hands.Right.Wrist, left = hands.Left.Wrist;
                    hands.Inspect();
                    float turned = 0f;
                    for (float time = 0f; time < (broken == 0 ? look.Length + 0.3f : look.Length * 0.4f); time += Dt)
                    {
                        hands.Tick(still, Dt);
                        turned = Mathf.Max(turned, hands.TipTurn.magnitude);
                    }
                    Assert.That(turned, Is.GreaterThan(20f), id + " is turned to be seen");
                    if (broken > 0)
                    {
                        Assert.That(hands.Inspecting, id);
                        still.Trigger = broken == 1;
                        still.Aiming = broken == 2;
                        still.FingerOff = broken == 3;
                        hands.Tick(still, Dt);
                        Assert.That(hands.Busy, Is.False, id + ": put back at once");
                        still.Trigger = still.Aiming = still.FingerOff = false;
                        for (int i = 0; i < 60; i++) hands.Tick(still, Dt);
                    }
                    Assert.That(hands.Busy, Is.False, id);
                    Assert.That(hands.Tip.magnitude + (hands.Right.Wrist.At - right.At).magnitude + (hands.Left.Wrist.At - left.At).magnitude, Is.LessThan(0.004f), id + " is held as before");
                    foreach (KeyValuePair<string, GunPart> part in parts)
                        Assert.That(part.Value.Now.At.magnitude < 0.001f && Quaternion.Angle(part.Value.Now.Turn, Quaternion.identity) < 0.5f || part.Key == "Round", id + "." + part.Key + " is home");
                }
            }
        }

        [Test]
        public void EveryWeapon_IsHeld_AndTheEmptyHandsAreThere()
        {
            Dictionary<string, Dictionary<string, HandHold>> holds = Holds();
            foreach (string hand in new[] { "Loose", "Fist", "Loose L", "Fist L" }) Assert.That(holds[HandHolds.Empty].ContainsKey(hand), hand);
            Assert.That(holds.ContainsKey(HandHolds.Thrown) && !holds[HandHolds.Thrown]["Grip"].Left);
            foreach (string id in Guns()) Assert.That(holds[id].ContainsKey("Grip") && holds[id].ContainsKey("Ready") && holds[id].ContainsKey("Support"), id);
            foreach (string id in holds.Keys.Where(k => k.StartsWith("melee_", StringComparison.Ordinal)))
                Assert.That(holds[id].ContainsKey("Grip") && !holds[id]["Grip"].Left, id);
            Assert.That(holds["melee_fists"]["Support"].Left, "both fists");
            Assert.That(holds.Keys.Count(k => k.StartsWith("melee_", StringComparison.Ordinal)), Is.EqualTo(11), "ten to choose from, and bare hands");
        }

        [Test]
        public void AReload_StartsAndEndsWithBothHandsWhereTheyBelong_AndEveryPartHome()
        {
            foreach (string id in Guns())
            {
                foreach (int rounds in new[] { 0, 1 })
                {
                    GunHandling hands = Handling(id, out Dictionary<string, GunPart> parts);
                    const int capacity = 4;
                    for (int i = 0; i < 30; i++) hands.Tick(new HandlingInput { Rounds = 1, Capacity = capacity }, Dt);
                    Placed right = hands.Right.Wrist, left = hands.Left.Wrist;
                    bool both = hands.Left.Present;
                    var home = parts.ToDictionary(p => p.Key, p => p.Value.Now);
                    float furthest = 0f;
                    Play(hands, id, rounds, capacity, time => furthest = Mathf.Max(furthest, Mathf.Max((hands.Right.Wrist.At - right.At).magnitude, both ? (hands.Left.Wrist.At - left.At).magnitude : 0f)));
                    // (The left on every gun but a bolt rifle, which it holds up while the right one loads.)
                    Assert.That(furthest, Is.GreaterThan(0.06f), id + ": a hand does something");
                    Assert.That(hands.Busy, Is.False, id);
                    Assert.That((hands.Right.Wrist.At - right.At).magnitude, Is.LessThan(0.002f), id + ": the right hand is back");
                    Assert.That((hands.Left.Wrist.At - left.At).magnitude, Is.LessThan(0.002f), id + ": the left hand is back");
                    Assert.That(hands.Tip.magnitude, Is.LessThan(0.001f), id + ": carried as before");
                    Assert.That(hands.TipTurn.magnitude, Is.LessThan(0.1f), id + ": and level");
                    foreach (KeyValuePair<string, GunPart> part in parts)
                    {
                        // (A drum has turned on, by whole chambers.)
                        if (part.Key == "Cylinder" || part.Key.StartsWith("Loaded", StringComparison.Ordinal)) continue;
                        Assert.That((part.Value.Now.At - home[part.Key].At).magnitude, Is.LessThan(0.001f), id + "." + part.Key + " is home");
                        Assert.That(Quaternion.Angle(part.Value.Now.Turn, home[part.Key].Turn), Is.LessThan(0.5f), id + "." + part.Key + " is home");
                    }
                }
            }
        }

        [Test]
        public void NoHand_JumpsFromOnePlaceToAnother()
        {
            foreach (string id in Guns())
            {
                foreach (int rounds in new[] { 0, 1 })
                {
                    GunHandling hands = Handling(id, out _);
                    for (int i = 0; i < 30; i++) hands.Tick(new HandlingInput { Rounds = rounds, Capacity = 4 }, Dt);
                    Vector3 right = hands.Right.Wrist.At, left = hands.Left.Wrist.At;
                    Quaternion rightTurn = hands.Right.Wrist.Turn, leftTurn = hands.Left.Wrist.Turn;
                    Play(hands, id, rounds, 4, time =>
                    {
                        // At a run no hand does more than about eight metres a second.
                        Assert.That((hands.Right.Wrist.At - right).magnitude, Is.LessThan(8f * Dt), id + " right, from " + rounds + ", at " + time);
                        Assert.That((hands.Left.Wrist.At - left).magnitude, Is.LessThan(8f * Dt), id + " left, from " + rounds + ", at " + time);
                        Assert.That(Quaternion.Angle(hands.Right.Wrist.Turn, rightTurn), Is.LessThan(40f), id + " right, from " + rounds + ", at " + time);
                        Assert.That(Quaternion.Angle(hands.Left.Wrist.Turn, leftTurn), Is.LessThan(40f), id + " left, from " + rounds + ", at " + time);
                        right = hands.Right.Wrist.At;
                        left = hands.Left.Wrist.At;
                        rightTurn = hands.Right.Wrist.Turn;
                        leftTurn = hands.Left.Wrist.Turn;
                    });
                }
            }
        }

        [Test]
        public void WhatIsHeard_ComesInTheOrderItIsDone_AndOnlyOnce()
        {
            foreach (string id in Guns())
            {
                GunHandling hands = Handling(id, out _);
                var heard = new List<HandlingCue>();
                hands.Heard += heard.Add;
                for (int i = 0; i < 10; i++) hands.Tick(new HandlingInput { Rounds = 0, Capacity = 3 }, Dt);
                Assert.That(heard, Is.Empty, id + " is quiet at rest");
                Play(hands, id, 0, 3, _ => { });
                Assert.That(heard.Count, Is.InRange(2, 16), id + ": " + string.Join(" ", heard));
                if (Perround.Contains(id)) Assert.That(heard.Count(c => c == HandlingCue.RoundIn), Is.EqualTo(3), id + ": a sound for every round");
                int put = heard.IndexOf(HandlingCue.MagazineIn);
                if (put >= 0) Assert.That(heard.Count(c => c == HandlingCue.MagazineIn), Is.EqualTo(1), id);
                if (put >= 0 && heard.Contains(HandlingCue.MagazineOut)) Assert.That(heard.IndexOf(HandlingCue.MagazineOut), Is.LessThan(put), id + ": out before in");
                int back = heard.IndexOf(HandlingCue.BoltBack), forward = heard.LastIndexOf(HandlingCue.BoltForward);
                if (back >= 0) Assert.That(forward, Is.GreaterThan(back), id + ": what is pulled back goes home");
            }
        }

        [Test]
        public void AReloadBrokenOff_EasesBack_AndIsQuiet()
        {
            foreach (string id in Guns())
            {
                GunHandling hands = Handling(id, out _);
                for (int i = 0; i < 10; i++) hands.Tick(new HandlingInput { Rounds = 1, Capacity = 4 }, Dt);
                Vector3 left = hands.Left.Wrist.At;
                bool byRound = Perround.Contains(id);
                for (float time = 0f; time < 0.3f; time += Dt)
                    hands.Tick(new HandlingInput { Reloading = true, Elapsed = time, Total = 2.5f, IntroTime = byRound ? 0.5f : 0f, RoundTime = byRound ? 0.55f : 0f, Rounds = 1, Capacity = 4 }, Dt);
                Vector3 before = hands.Left.Wrist.At;
                hands.Tick(new HandlingInput { Rounds = 1, Capacity = 4 }, Dt);
                Assert.That((hands.Left.Wrist.At - before).magnitude, Is.LessThan(0.12f), id + " does not snap");
                for (int i = 0; i < 100; i++) hands.Tick(new HandlingInput { Rounds = 1, Capacity = 4 }, Dt);
                Assert.That((hands.Left.Wrist.At - left).magnitude, Is.LessThan(0.002f), id);
                Assert.That(hands.Busy, Is.False, id);
            }
        }

        [Test]
        public void EveryFinger_BendsTheWayFingersDo()
        {
            foreach (KeyValuePair<string, Dictionary<string, HandHold>> weapon in Holds())
            {
                foreach (HandHold hold in weapon.Value.Values)
                {
                    for (int i = 3; i < hold.Joints.Length; i++)
                    {
                        // Curled into the palm (about the axis across the hand), or bent back a very little.
                        Vector3 tip = hold.Joints[i] * new Vector3(0f, 0f, 1f);
                        Assert.That(tip.y, Is.LessThan(0.35f), weapon.Key + " " + hold.Name + " " + HandHolds.JointNames[i] + " is bent backwards");
                        Assert.That(Mathf.Abs(hold.Joints[i].x * hold.Joints[i].x + hold.Joints[i].y * hold.Joints[i].y + hold.Joints[i].z * hold.Joints[i].z + hold.Joints[i].w * hold.Joints[i].w - 1f), Is.LessThan(0.01f));
                    }
                }
            }
        }
    }
}
