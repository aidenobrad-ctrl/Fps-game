using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using NUnit.Framework;
using Recoil.Client.Visuals;
using Recoil.Client.Weapons;
using Recoil.Shared.Loadouts;
using UnityEngine;

namespace Recoil.Tests
{
    /// <summary>The Blender-made model files: readable, complete, and the right size.</summary>
    public class ModelTests
    {
        static ModelSet LoadSet(string set)
        {
            string root = Environment.GetEnvironmentVariable("RECOIL_PROJECT") ?? "";
            foreach (string candidate in new[] { Path.Combine(root, "Assets/_Project/Resources/Models", set + ".bytes"), "Assets/_Project/Resources/Models/" + set + ".bytes" })
            {
                if (File.Exists(candidate)) return ModelFile.ParseSet(File.ReadAllBytes(candidate));
            }
            Assert.Fail("Resources/Models/" + set + ".bytes was not found. Make it with art/blender/recoil_models.py (or, a gun, make_guns.py).");
            return null;
        }

        static List<ModelData> Load(string set) => LoadSet(set).Models;

        /// <summary>The guns: every weapon with a model of its own, in a file of its own.</summary>
        static IEnumerable<string> GunIds() => WeaponIds().Where(id => !id.StartsWith("melee_"));

        /// <summary>A weapon's model and its separate pieces, by name.</summary>
        static Dictionary<string, ModelData> Weapon(string id) =>
            Load(id.StartsWith("melee_") ? ViewModelBuilder.WeaponSet : GunMaterials.Folder + id).ToDictionary(m => m.Name);

        static void WellFormed(ModelData model)
        {
            Assert.That(model.Positions.Length, Is.GreaterThan(8), model.Name);
            Assert.That(model.Normals.Length, Is.EqualTo(model.Positions.Length), model.Name);
            Assert.That(model.Normals.All(n => Mathf.Abs(n.magnitude - 1f) < 0.02f), model.Name + ": normals are unit length");
            Assert.That(model.Indices.Sum(i => i.Length), Is.GreaterThan(30), model.Name);
            Assert.That(model.Zones.Distinct().Count(), Is.EqualTo(model.Zones.Length), model.Name + ": one submesh per zone");
        }

        /// <summary>
        /// Unity draws a triangle only when its corners run clockwise seen from the front (for corners
        /// a, b, c, Cross(b - a, c - a) points out of the face). Loaded, every model must face the way its
        /// normals do; otherwise it is drawn inside out (hollow faces, helmets seen into).
        /// </summary>
        [Test]
        public void EveryModel_FacesOutward_AsUnityDrawsIt()
        {
            foreach (string set in new[] { SoldierView.Set, SoldierView.ArmorSet, "Gear", "Guns", "Projectiles", "GunParts", "HandR", "HandL" }.Concat(GunIds().Select(id => GunMaterials.Folder + id)))
            {
                foreach (ModelData model in Load(set))
                {
                    int outward = 0, inward = 0;
                    foreach (int[] triangles in model.Indices)
                    {
                        for (int i = 0; i + 2 < triangles.Length; i += 3)
                        {
                            Vector3 a = model.Positions[triangles[i]], b = model.Positions[triangles[i + 1]], c = model.Positions[triangles[i + 2]];
                            Vector3 normal = model.Normals[triangles[i]] + model.Normals[triangles[i + 1]] + model.Normals[triangles[i + 2]];
                            float facing = Vector3.Dot(Vector3.Cross(b - a, c - a), normal);
                            if (facing > 0f) outward++;
                            else if (facing < 0f) inward++;
                        }
                    }
                    Assert.That(outward, Is.GreaterThan(19 * inward), set + "/" + model.Name + ": " + outward + " triangles face out, " + inward + " in");
                }
            }
        }

        [Test]
        public void TheSoldier_IsSkinnedBodyUniformAndKit_OnASkeletonOfEveryBone()
        {
            ModelSet soldier = LoadSet(SoldierView.Set);
            var bones = soldier.Bones.Select(b => b.Name).ToList();
            foreach (string name in SoldierView.Names) Assert.That(bones, Does.Contain(name));
            Assert.That(soldier.Bones[bones.IndexOf("Head")].Pivot.y, Is.InRange(1.4f, 1.6f), "the neck");
            Assert.That(soldier.Bones[bones.IndexOf("ThighL")].Pivot.x, Is.LessThan(0f), "left is -x");

            List<ModelData> skinned = soldier.Models.Where(m => m.Skinned).ToList();
            Assert.That(skinned.Select(m => m.Name), Is.EquivalentTo(new[] { "Body", "Uniform", "Kit" }));
            foreach (ModelData part in skinned)
            {
                WellFormed(part);
                Assert.That(part.Weight1.All(w => w >= 0f && w <= 0.5f), part.Name + ": the nearer bone always leads");
            }
            Assert.That(skinned.Sum(m => m.Weight1.Count(w => w > 0.05f)), Is.GreaterThan(500), "the skin and cloth blend between bones at the joints");
            // Standing, the top of the head is about 1.75 m up and the soles touch the floor.
            Assert.That(skinned.Max(m => m.Positions.Max(p => p.y)), Is.InRange(1.7f, 1.85f));
            Assert.That(skinned.Min(m => m.Positions.Min(p => p.y)), Is.InRange(-0.01f, 0.02f));

            // A face with eyes, mapped onto their textures.
            ModelData body = skinned.Single(m => m.Name == "Body");
            foreach (ModelZone zone in new[] { ModelZone.Skin, ModelZone.Eye })
            {
                int slot = Array.IndexOf(body.Zones, zone);
                Assert.That(slot, Is.GreaterThanOrEqualTo(0), zone.ToString());
                Assert.That(body.Indices[slot].All(i => body.Uvs[i].x >= -0.001f && body.Uvs[i].x <= 1.001f && body.Uvs[i].y >= -0.001f && body.Uvs[i].y <= 1.001f),
                    zone + ": texture coordinates inside the texture");
            }
            // A uniform and kit in the player's colours, armbands for the team, boots, and no glowing visor.
            var zones = skinned.SelectMany(m => m.Zones).ToList();
            foreach (ModelZone zone in new[] { ModelZone.Primary, ModelZone.Trim, ModelZone.Team, ModelZone.Dark, ModelZone.Boots, ModelZone.Metal })
                Assert.That(zones, Has.Member(zone), zone.ToString());
            Assert.That(zones, Has.No.Member(ModelZone.Glow));

            foreach (string side in new[] { "L", "R" })
            {
                WellFormed(soldier.Models.Single(m => m.Name == "FPForearm" + side));
                WellFormed(soldier.Models.Single(m => m.Name == "FPHand" + side));
            }
        }

        static readonly Dictionary<ArmorArea, string[]> ArmorBones = new Dictionary<ArmorArea, string[]>
        {
            { ArmorArea.Head, new[] { "Head" } },
            { ArmorArea.Chest, new[] { "Torso", "Pelvis", "UpperArmL", "UpperArmR", "Head" } },
            { ArmorArea.Arms, new[] { "UpperArmL", "UpperArmR", "ForearmL", "ForearmR" } },
            { ArmorArea.Legs, new[] { "ThighL", "ThighR", "ShinL", "ShinR" } },
        };

        [Test]
        public void EveryLayerOfArmor_IsAMeshOnTheSoldiersSkeleton_OverItsOwnPartOfTheBody()
        {
            ModelSet armor = LoadSet(SoldierView.ArmorSet), soldier = LoadSet(SoldierView.Set);
            // The bones are followed by number, so both files must have the same ones in the same order and place.
            Assert.That(armor.Bones.Select(b => b.Name), Is.EqualTo(soldier.Bones.Select(b => b.Name)));
            for (int i = 0; i < armor.Bones.Count; i++) Assert.That((armor.Bones[i].Pivot - soldier.Bones[i].Pivot).magnitude, Is.LessThan(1e-4f), armor.Bones[i].Name);

            foreach (ArmorArea area in Enum.GetValues(typeof(ArmorArea)))
            {
                for (int layer = 1; layer <= ArmorData.MaxLayers; layer++)
                {
                    string name = SoldierView.ArmorModel(area, layer);
                    ModelData model = armor.Models.SingleOrDefault(m => m.Name == name);
                    Assert.That(model, Is.Not.Null, name);
                    Assert.That(model.Skinned, name);
                    WellFormed(model);
                    var allowed = ArmorBones[area].Select(b => armor.Bones.FindIndex(x => x.Name == b)).ToList();
                    Assert.That(model.Bone0.All(b => allowed.Contains(b)), name + " moves with its own part of the body");
                    Assert.That(model.Uvs.All(u => u.x >= -0.001f && u.x <= 1.001f && u.y >= -0.001f && u.y <= 1.001f), name + ": texture coordinates inside the texture");
                    // Padding under, hard plates over.
                    if (layer > 1) Assert.That(model.Zones, Has.Member(ModelZone.Helmet), name + " is hard");
                    else if (area != ArmorArea.Head) Assert.That(model.Zones, Has.Member(ModelZone.Trim), name + " is padding");
                    Assert.That(model.Positions.Max(p => p.magnitude), Is.LessThan(2f), name);
                }
            }
            Assert.That(armor.Models.Single(m => m.Name == SoldierView.ArmorModel(ArmorArea.Head, 3)).Zones, Has.Member(ModelZone.Visor));
            foreach (string own in new[] { "FPArmorArms1", "FPArmorArms3" }) WellFormed(armor.Models.Single(m => m.Name == own));
        }

        [Test]
        public void TheBakedTextures_AreThere()
        {
            string root = Environment.GetEnvironmentVariable("RECOIL_PROJECT") ?? "";
            var textures = new List<string> { "SkinAlbedo.png", "SkinNormal.jpg", "EyeAlbedo.png", "UniformNormal.jpg", "UniformShade.jpg", "KitNormal.jpg", "KitShade.jpg", "ArmorNormal.jpg", "ArmorShade.jpg" };
            foreach (Recoil.Shared.Cosmetics.HairKind kind in Enum.GetValues(typeof(Recoil.Shared.Cosmetics.HairKind)))
            {
                string model = CharacterLookView.HairModel(kind);
                if (model != null) textures.Add(model + "Normal.jpg");
            }
            foreach (string texture in textures)
            {
                bool found = new[] { Path.Combine(root, "Assets/_Project/Resources/Models", texture), "Assets/_Project/Resources/Models/" + texture }.Any(File.Exists);
                Assert.That(found, Is.True, texture + " is made with art/blender/recoil_models.py");
            }
        }

        /// <summary>A picture whose settings file has no import settings could not be loaded in the game: every face had blank eyes.</summary>
        [Test]
        public void EveryPicture_HasItsImportSettings()
        {
            string root = Path.Combine(Environment.GetEnvironmentVariable("RECOIL_PROJECT") ?? "", "Assets/_Project/Resources");
            if (!Directory.Exists(root)) root = "Assets/_Project/Resources";
            var pictures = Directory.GetFiles(root, "*.*", SearchOption.AllDirectories).Where(f => f.EndsWith(".png") || f.EndsWith(".jpg") || f.EndsWith(".hdr")).ToList();
            Assert.That(pictures, Is.Not.Empty);
            foreach (string picture in pictures) Assert.That(File.ReadAllText(picture + ".meta"), Does.Contain("TextureImporter:"), picture);
        }

        [Test]
        public void TheEyesDrawnWithoutAPicture_HavePupils_WhereTheModelLooksForThem()
        {
            foreach (Vector2 middle in new[] { new Vector2(0.2925f, 0.29f), new Vector2(0.7071f, 0.7029f) })
            {
                Assert.That(ModelMaterials.EyeColour(middle.x, middle.y).g, Is.LessThan(0.1f), "the pupil");
                Assert.That(ModelMaterials.EyeColour(middle.x + 0.07f, middle.y).g, Is.InRange(0.15f, 0.5f), "the iris");
                Assert.That(ModelMaterials.EyeColour(middle.x + 0.2f, middle.y).g, Is.GreaterThan(0.7f), "the white");
            }
        }

        [Test]
        public void EveryHeadgearAndBackItem_HasItsModels()
        {
            Dictionary<string, ModelData> gear = Load(CharacterLookView.GearSet).ToDictionary(m => m.Name);
            foreach (Recoil.Shared.Cosmetics.HeadgearKind kind in Enum.GetValues(typeof(Recoil.Shared.Cosmetics.HeadgearKind)))
            {
                foreach (string name in CharacterLookView.HeadgearModels(kind))
                {
                    Assert.That(gear.ContainsKey(name), kind + " -> " + name);
                    WellFormed(gear[name]);
                }
            }
            foreach (Recoil.Shared.Cosmetics.HairKind kind in Enum.GetValues(typeof(Recoil.Shared.Cosmetics.HairKind)))
            {
                string name = CharacterLookView.HairModel(kind);
                if (name == null) continue;
                Assert.That(gear.ContainsKey(name), kind + " -> " + name);
                WellFormed(gear[name]);
                // Fitted to the head: over the scalp, not floating above it or sunk into the face.
                Assert.That(gear[name].Positions.Max(p => p.y), Is.InRange(1.73f, 1.82f), name);
                Assert.That(gear[name].Positions.Min(p => p.y), Is.GreaterThan(1.5f), name);
            }
            foreach (Recoil.Shared.Cosmetics.BackKind kind in Enum.GetValues(typeof(Recoil.Shared.Cosmetics.BackKind)))
            {
                string name = CharacterLookView.BackModel(kind);
                if (name == null) continue;
                Assert.That(gear.ContainsKey(name), kind + " -> " + name);
                WellFormed(gear[name]);
            }
        }

        /// <summary>Every weapon's id, read from its asset (WPN_*.asset) without the editor.</summary>
        static List<string> WeaponIds()
        {
            string root = Environment.GetEnvironmentVariable("RECOIL_PROJECT") ?? "";
            var ids = new List<string>();
            foreach (string folder in new[] { Path.Combine(root, "Assets/_Project/Content/Weapons"), "Assets/_Project/Content/Weapons" })
            {
                if (!Directory.Exists(folder)) continue;
                foreach (string file in Directory.GetFiles(folder, "WPN_*.asset"))
                {
                    foreach (string line in File.ReadLines(file))
                    {
                        string trimmed = line.Trim();
                        if (trimmed.StartsWith("weaponId: ")) ids.Add(trimmed.Substring("weaponId: ".Length).Trim());
                    }
                }
                if (ids.Count > 0) break;
            }
            Assert.That(ids, Is.Not.Empty, "the weapon assets were not found");
            return ids;
        }

        [Test]
        public void EveryWeapon_HasAWholeModel_WithThePointsItIsHeldBy()
        {
            foreach (string id in WeaponIds())
            {
                if (id == "melee_fists") continue;
                Dictionary<string, ModelData> models = Weapon(id);
                Assert.That(models.ContainsKey(id), id + " has no model");
                ModelData model = models[id];
                WellFormed(model);
                var points = model.Points.ToDictionary(p => p.Name);
                Assert.That(points.ContainsKey("Grip") && points.ContainsKey("Muzzle"), id + ": a grip and a muzzle");
                bool blade = id.StartsWith("melee_");
                if (!blade)
                {
                    Assert.That(points.ContainsKey("Eye") && points.ContainsKey("Butt"), id + ": where the eye goes and the butt");
                    bool handgun = points["Butt"].Position.z > -0.12f;
                    if (!handgun) Assert.That(points.ContainsKey("Support") || points.ContainsKey("Foregrip"), id + ": somewhere for the left hand");
                    // The sights are above the bore and behind the muzzle; the grip below it.
                    Assert.That(points["Eye"].Position.y, Is.GreaterThan(0f), id);
                    Assert.That(points["Grip"].Position.y, Is.LessThan(0f), id);
                    Assert.That(points["Muzzle"].Position.z, Is.GreaterThan(points["Eye"].Position.z + 0.2f), id);
                }
                foreach (ModelPoint point in model.Points)
                    Assert.That(Mathf.Abs(point.Direction.magnitude - 1f), Is.LessThan(0.01f), id + " " + point.Name);
                // A real size: no weapon is longer than a .50 rifle.
                foreach (Vector3 p in model.Positions)
                {
                    Assert.That(Mathf.Abs(p.x), Is.LessThan(0.2f), id);
                    Assert.That(Mathf.Abs(p.z), Is.LessThan(1.05f), id);
                }
            }
        }

        [Test]
        public void EveryGun_IsWellMade_ItsPartsRidingOnPartsItHas_AndLaidOutInsideItsPictures()
        {
            foreach (string id in GunIds())
            {
                Dictionary<string, ModelData> models = Weapon(id);
                foreach (ModelData piece in models.Values)
                {
                    WellFormed(piece);
                    Assert.That(piece.Name == id || piece.Name.StartsWith(id + "."), piece.Name);
                    Assert.That(piece.Positions.Length, Is.LessThan(65536), piece.Name);
                    foreach (Vector2 uv in piece.Uvs) Assert.That(uv.x >= 0f && uv.x <= 1f && uv.y >= 0f && uv.y <= 1f, piece.Name);
                    PartMotion motion = PartMotion.Of(piece.Points);
                    if (motion.On != null) Assert.That(models.ContainsKey(id + "." + motion.On), piece.Name + " rides on " + motion.On);
                }
                // Each reloads some way: from a magazine, or a round at a time.
                Assert.That(models.ContainsKey(id + ".Mag") || models.ContainsKey(id + ".Round"), id + ": something to load it with");
            }
        }

        [Test]
        public void EveryGun_HasItsPictures_ImportedAsWhatTheyAre()
        {
            string root = Environment.GetEnvironmentVariable("RECOIL_PROJECT") ?? "";
            string folder = Path.Combine(root, "Assets/_Project/Resources/Models/Weapons");
            if (!Directory.Exists(folder)) folder = "Assets/_Project/Resources/Models/Weapons";
            foreach (string id in GunIds())
            {
                foreach ((string picture, string srgb, string type) in new[] { ("Albedo.jpg", "1", "0"), ("Shade.jpg", "1", "0"), ("Mask.png", "0", "0"), ("Normal.jpg", "0", "1") })
                {
                    string file = Path.Combine(folder, id + picture);
                    Assert.That(File.Exists(file) && File.Exists(file + ".meta"), id + picture);
                    string settings = File.ReadAllText(file + ".meta");
                    Assert.That(settings, Does.Contain("sRGBTexture: " + srgb), id + picture + ": a colour, or numbers");
                    Assert.That(settings, Does.Contain("  textureType: " + type), id + picture + ": a picture, or a normal map");
                }
            }
        }

        [Test]
        public void EveryHandgun_HasSightsToPutTheDotsOn_LevelWithItsEyeLine_TheFrontOneInFront()
        {
            int handguns = 0;
            foreach (string id in GunIds())
            {
                Dictionary<string, ModelData> models = Weapon(id);
                float butt = models[id].Points.Single(p => p.Name == "Butt").Position.z;
                List<ModelPoint> all = models.Values.SelectMany(m => m.Points).ToList();
                if (!id.StartsWith("pistol_"))
                {
                    Assert.That(all.Any(p => p.Name == HandgunSights.RearPoint), Is.False, id);
                    continue;
                }
                handguns++;
                Assert.That(butt, Is.GreaterThan(-0.12f), id + " is held out in front");
                Vector3 rear = all.Single(p => p.Name == HandgunSights.RearPoint).Position, front = all.Single(p => p.Name == HandgunSights.FrontPoint).Position;
                Vector3 eye = models[id].Points.Single(p => p.Name == "Eye").Position;
                Assert.That(rear.y, Is.EqualTo(eye.y).Within(1e-5f), id + ": the eye looks through the rear dots");
                Assert.That(front.y, Is.EqualTo(eye.y).Within(1e-5f), id + ": and the front one");
                Assert.That(front.x, Is.EqualTo(0f).Within(1e-5f), id + ": the front dot is on the bore's line");
                Assert.That(front.z, Is.GreaterThan(rear.z + 0.1f), id + ": front in front");
                Assert.That(rear.z, Is.GreaterThan(eye.z + 0.2f), id + ": an arm's length from the eye");
                // The notch is open between the dots, and the post fits in it with light either side.
                float notch = Narrowest(models.Values, rear, outward: true), post = Narrowest(models.Values, front, outward: false);
                Assert.That(notch, Is.GreaterThan(post + 0.0002f), id + ": the notch is wider than the post");
            }
            Assert.That(handguns, Is.EqualTo(6));
        }

        /// <summary>Half the width of a sight near its top, above its dots: the notch's inner edge (outward), or the post's outer one.</summary>
        static float Narrowest(IEnumerable<ModelData> pieces, Vector3 sight, bool outward)
        {
            float found = outward ? 1f : 0f;
            foreach (ModelData piece in pieces)
            {
                foreach (Vector3 p in piece.Positions)
                {
                    // On the face turned to the eye.
                    if (Mathf.Abs(p.z - sight.z) > 0.0006f || p.y < sight.y + 0.0010f || p.y > sight.y + 0.0030f || Mathf.Abs(p.x) > 0.012f) continue;
                    found = outward ? Mathf.Min(found, Mathf.Abs(p.x)) : Mathf.Max(found, Mathf.Abs(p.x));
                }
            }
            return found;
        }

        [Test]
        public void TheHands_AreAGloveEach_OnSeventeenBones_OneTheMirrorOfTheOther()
        {
            var sizes = new List<Vector3>();
            foreach (string side in new[] { "R", "L" })
            {
                ModelSet set = LoadSet("Hand" + side);
                Assert.That(set.Bones.Count, Is.EqualTo(17), "a wrist, a forearm, and three to a finger");
                Assert.That(set.Bones[0].Name, Is.EqualTo("Wrist"));
                Assert.That(set.Bones[0].Pivot.magnitude, Is.LessThan(1e-4f), "modelled from the wrist");
                Assert.That(set.Models.Select(m => m.Name), Is.EquivalentTo(new[] { HandRig.Near, HandRig.Far }), "one for the player's own eyes, a lighter one for everybody else's");
                foreach (ModelData model in set.Models)
                {
                    WellFormed(model);
                    Assert.That(model.Skinned, side);
                    foreach (Vector3 p in model.Positions) Assert.That(p.magnitude, Is.LessThan(0.25f), side);
                }
                ModelData glove = set.Models.Single(m => m.Name == HandRig.Near);
                float thumb = set.Bones.Single(b => b.Name == "Thumb1").Pivot.x;
                Assert.That(side == "R" ? thumb < 0f : thumb > 0f, side + ": the thumb is on the inside");
                sizes.Add(new Vector3(glove.Positions.Max(p => Mathf.Abs(p.x)), glove.Positions.Max(p => p.y), glove.Positions.Max(p => p.z)));
            }
            Assert.That((sizes[0] - sizes[1]).magnitude, Is.LessThan(1e-3f), "a pair");
        }

        [Test]
        public void EveryProjectile_HasAModel()
        {
            Dictionary<string, ModelData> models = Load(ProjectileModels.Set).ToDictionary(m => m.Name);
            foreach (string id in new[] { "rl_rpg7", "gl_m32", "m67_frag", "rgn_impact", "c4_charge", "mk3_concussion" })
            {
                string model = ProjectileModels.For(id, null);
                Assert.That(model != null && models.ContainsKey(model), id + " -> " + model);
                WellFormed(models[model]);
            }
        }

        [Test]
        public void EveryWeaponPart_HasAModel_ThatFillsItsBox()
        {
            Dictionary<string, ModelData> parts = Load(ViewModelBuilder.GunSet).ToDictionary(m => m.Name);
            string[] layoutParts =
            {
                "Receiver", "Handguard", "Accent", "Barrel", "Suppressor", "MuzzleDevice", "Stock", "Grip", "Magazine", "Drum",
                "VerticalGrip", "AngledGrip", "Laser", "LaserLens", "SightFrame", "ScopeMount", "Scope", "RearSightL", "RearSightR",
                "FrontSight", "Tube", "Mouth", "Tail", "Band", "Sight", "Handle", "Guard", "Blade", "Ring",
            };
            foreach (string part in layoutParts)
            {
                string model = ViewModelBuilder.ModelFor(part);
                Assert.That(parts.ContainsKey(model), part + " -> " + model);
                ModelData data = parts[model];
                WellFormed(data);
                // Modelled to the unit box, so stretching it to a part's size gives that size (a little detail may stand proud).
                foreach (Vector3 p in data.Positions)
                {
                    Assert.That(Mathf.Abs(p.x), Is.LessThanOrEqualTo(0.56f), model);
                    Assert.That(Mathf.Abs(p.y), Is.LessThanOrEqualTo(0.56f), model);
                    Assert.That(Mathf.Abs(p.z), Is.LessThanOrEqualTo(0.56f), model);
                }
            }
        }
    }
}
