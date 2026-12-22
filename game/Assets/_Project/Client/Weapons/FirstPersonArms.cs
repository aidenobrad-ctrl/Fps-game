using UnityEngine;
using Recoil.Client.Visuals;
using Recoil.Shared.Cosmetics;
using Recoil.Shared.Loadouts;

namespace Recoil.Client.Weapons
{
    /// <summary>
    /// The player's own gloved hands and sleeves on the weapon in the first-person view. Each hand
    /// (<see cref="HandRig"/>) is where the weapon's <see cref="GunHandling"/> has it: closed on
    /// the grip, under the handguard, or busy with a magazine. Each arm runs from a shoulder
    /// fixed beside the camera through an elbow worked out every frame to the wrist: a
    /// sleeved upper arm and forearm (<see cref="SleeveShape"/>), closed and rounded, in the
    /// player's uniform, so the arms stay whole and attached wherever the weapon goes, and
    /// never come up into the sight line. Armor worn on the arms is strapped over the forearms.
    /// </summary>
    public sealed class FirstPersonArms
    {
        // Shoulders, in the camera's space. The elbows hang down and out from them.
        static readonly Vector3 RightShoulder = new Vector3(0.2f, -0.26f, -0.12f);
        static readonly Vector3 LeftShoulder = new Vector3(-0.18f, -0.28f, -0.06f);
        static readonly Vector3 RightPole = new Vector3(0.7f, -1f, -0.2f);
        static readonly Vector3 LeftPole = new Vector3(-0.6f, -1f, 0.2f);
        const float UpperArm = SleeveShape.UpperArmLength;
        const float Lower = SleeveShape.ForearmLength;

        struct Arm
        {
            public HandRig Hand;
            public HandState State;
            public Transform Forearm, Upper;
            public Vector3 Shoulder, Pole;
        }

        static Mesh _forearmMesh, _upperArmMesh;

        readonly Transform _camera;
        readonly Arm[] _arms = new Arm[2];
        int _count;

        FirstPersonArms(Transform camera)
        {
            _camera = camera;
        }

        /// <summary>
        /// Puts the arms on a built weapon, in <paramref name="look"/>'s colours. Returns null
        /// (and the weapon is shown without arms) if there is no way worked out to hold it.
        /// </summary>
        /// <param name="camera">The transform the weapon's pose is given in: the view model's.</param>
        /// <param name="armor">What the player is wearing, or null for none.</param>
        public static FirstPersonArms Attach(in ViewModelLayout layout, CharacterLook look, Transform camera, ArmorData armor = null)
        {
            if (layout.Root == null || layout.Handling == null || camera == null || !layout.Handling.Right.Present) return null;
            look = look ?? new CharacterLook();
            CosmeticItem uniformItem = look.Item(CosmeticSlot.SuitColor), gearItem = look.Item(CosmeticSlot.TrimColor);
            CosmeticItem pattern = look.Item(CosmeticSlot.Pattern);
            Material uniform = ModelMaterials.Cloth(pattern.Pattern, uniformItem.Color, Color.Lerp(uniformItem.Color * 0.7f, gearItem.Color, 0.25f));
            Material gear = ModelMaterials.Cloth(PatternKind.Plain, gearItem.Color, gearItem.Color);
            Material plate = armor != null && armor.arms > 0 ? Plate(gearItem.Color) : null;

            Material Zone(ModelZone zone)
            {
                switch (zone)
                {
                    case ModelZone.Metal: return ModelMaterials.Metal;
                    case ModelZone.Trim: return gear;
                    case ModelZone.Helmet: return plate != null ? plate : ModelMaterials.Dark;
                    case ModelZone.Primary: return uniform;
                    default: return ModelMaterials.Dark;
                }
            }

            var arms = new FirstPersonArms(camera);
            arms.Add(layout.Root, false, layout.Handling.Right, RightShoulder, RightPole, uniform, Zone);
            if (layout.Handling.Left.Present) arms.Add(layout.Root, true, layout.Handling.Left, LeftShoulder, LeftPole, uniform, Zone);
            for (int i = 0; armor != null && i < arms._count; i++)
            {
                for (int layer = 1; layer <= armor.arms; layer++) Strap(arms._arms[i].Forearm, "FP" + SoldierView.ArmorModel(ArmorArea.Arms, layer), Zone);
            }
            arms.Update();
            return arms;
        }

        /// <summary>One layer of the arms' armor over a forearm's sleeve. (Not every layer has a piece there: the second is all on the shoulders.)</summary>
        static void Strap(Transform forearm, string name, System.Func<ModelZone, Material> zone)
        {
            ModelMesh model = ModelLibrary.Get(SoldierView.ArmorSet, name);
            if (model == null || forearm == null) return;
            var go = new GameObject(name);
            go.transform.SetParent(forearm, false);
            MeshRenderer renderer = ModelLibrary.Attach(go, model, zone, castShadows: false);
            ModelMaterials.ApplyMaps(renderer, SoldierView.ArmorSet, model.TexelScale);
        }

        static Material _plate;

        /// <summary>The hard plates' material, in the gear's colour. One is enough: only the player's own arms use it.</summary>
        static Material Plate(Color gear)
        {
            Color colour = ModelMaterials.PlateColor(gear);
            if (_plate == null)
            {
                _plate = ModelMaterials.Lit(colour);
                _plate.name = "First-Person Plates";
                ModelMaterials.Tune(_plate, 0.25f, 0.44f);
            }
            GreyboxMaterials.SetColor(_plate, colour);
            return _plate;
        }

        void Add(Transform root, bool left, HandState state, Vector3 shoulder, Vector3 pole, Material sleeve, System.Func<ModelZone, Material> zone)
        {
            HandRig hand = HandRig.Make(root, left, near: true, zone, UnityEngine.Rendering.ShadowCastingMode.Off);
            if (hand == null) return;

            // (A destroyed mesh only compares equal to null with ==, so not ??=.)
            if (_forearmMesh == null) _forearmMesh = Build("First-Person Forearm", SleeveShape.Forearm());
            if (_upperArmMesh == null) _upperArmMesh = Build("First-Person Upper Arm", SleeveShape.UpperArm());
            _arms[_count++] = new Arm
            {
                Hand = hand, State = state,
                Forearm = Sleeve(root, left ? "Forearm L" : "Forearm R", _forearmMesh, sleeve),
                Upper = Sleeve(root, left ? "Upper Arm L" : "Upper Arm R", _upperArmMesh, sleeve),
                Shoulder = shoulder, Pole = pole,
            };
        }

        static Mesh Build(string name, SleeveShape.Geometry geometry)
        {
            var mesh = new Mesh { name = name };
            mesh.vertices = geometry.Vertices;
            mesh.normals = geometry.Normals;
            mesh.uv = geometry.Uvs;
            mesh.triangles = geometry.Triangles;
            mesh.RecalculateTangents();
            mesh.RecalculateBounds();
            return mesh;
        }

        static Transform Sleeve(Transform root, string name, Mesh mesh, Material material)
        {
            var go = new GameObject(name);
            go.transform.SetParent(root, false);
            go.AddComponent<MeshFilter>().sharedMesh = mesh;
            var renderer = go.AddComponent<MeshRenderer>();
            renderer.sharedMaterial = material;
            renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            // The uniform's pattern at the same size as on the soldier: the sleeve's texture coordinates are in metres.
            var block = new MaterialPropertyBlock();
            block.SetVector("_DetailAlbedoMap_ST", new Vector4(ModelMaterials.PatternRepeatsPerMetre, ModelMaterials.PatternRepeatsPerMetre, 0f, 0f));
            renderer.SetPropertyBlock(block);
            return go.transform;
        }

        /// <summary>Puts each hand where it is wanted, and lays its arm from the shoulder through the elbow to the wrist. Call after the weapon has been posed for the frame.</summary>
        public void Update()
        {
            for (int i = 0; i < _count; i++)
            {
                ref Arm arm = ref _arms[i];
                if (arm.Hand.Wrist == null || arm.Forearm == null || arm.Upper == null) continue;
                arm.Hand.Pose(arm.State);
                Vector3 wrist = arm.Hand.Wrist.position;
                Vector3 shoulder = Shoulder(_camera.TransformPoint(arm.Shoulder), wrist, UpperArm + Lower);
                Vector3 pole = Pole(shoulder, wrist, _camera.TransformDirection(arm.Pole), arm.Hand.Arm, _camera.up);
                Vector3 elbow = Elbow(shoulder, wrist, UpperArm, Lower, pole);
                Vector3 lower = wrist - elbow, upper = elbow - shoulder;
                if (lower.sqrMagnitude < 1e-8f || upper.sqrMagnitude < 1e-8f) continue;
                // Up away from the pole, which puts each sleeve's seam (its -y) on the outside of the elbow.
                Vector3 seam = -pole;
                arm.Hand.CuffTo(elbow);
                arm.Forearm.SetPositionAndRotation(elbow, Quaternion.LookRotation(lower, seam));
                arm.Forearm.localScale = new Vector3(1f, 1f, lower.magnitude / Lower);
                arm.Upper.SetPositionAndRotation(shoulder, Quaternion.LookRotation(upper, seam));
                // Stretched to the elbow, for a wrist the arm cannot quite reach.
                arm.Upper.localScale = new Vector3(1f, 1f, upper.magnitude / UpperArm);
            }
        }

        /// <summary>A long reach brings the shoulder along: up to a hand's breadth or so, before the arm is quite straight.</summary>
        public static Vector3 Shoulder(Vector3 shoulder, Vector3 wrist, float arm)
        {
            Vector3 toWrist = wrist - shoulder;
            float far = toWrist.magnitude, easy = arm * 0.96f;
            return far > easy ? shoulder + toWrist * (Mathf.Min(far - easy, 0.16f) / far) : shoulder;
        }

        /// <summary>
        /// Which way the elbow bends: down and out as an arm hangs, swung round towards where the
        /// hand's own forearm would lie, so that the wrist is bent no more than it has to be.
        /// </summary>
        /// <param name="natural">The way from the wrist to the elbow if the wrist were not bent at all.</param>
        /// <param name="up">Up, for whoever's eyes they are: an elbow is never lifted above its hand, into view.</param>
        public static Vector3 Pole(Vector3 shoulder, Vector3 wrist, Vector3 hang, Vector3 natural, Vector3 up)
        {
            Vector3 along = (wrist - shoulder).normalized;
            Vector3 swung = natural.normalized;
            swung -= along * Vector3.Dot(swung, along);
            Vector3 pole = hang.normalized * 0.7f + swung;
            float raised = Vector3.Dot(pole, up) + LowElbow;
            return raised > 0f ? pole - up * raised : pole;
        }

        const float LowElbow = 0.25f;

        /// <summary>
        /// Where the elbow goes for a hand at <paramref name="wrist"/>: two bones from the
        /// shoulder, bent towards the pole. Out of reach, the arm is simply straight.
        /// </summary>
        public static Vector3 Elbow(Vector3 shoulder, Vector3 wrist, float upper, float lower, Vector3 pole)
        {
            Vector3 toWrist = wrist - shoulder;
            float reach = Mathf.Clamp(toWrist.magnitude, Mathf.Abs(upper - lower) + 1e-4f, upper + lower - 1e-4f);
            Vector3 along = toWrist.sqrMagnitude > 1e-8f ? toWrist.normalized : Vector3.forward;
            float a = (upper * upper - lower * lower + reach * reach) / (2f * reach);
            float h = Mathf.Sqrt(Mathf.Max(upper * upper - a * a, 0f));
            Vector3 bend = pole - along * Vector3.Dot(pole, along);
            bend = bend.sqrMagnitude > 1e-8f ? bend.normalized : Vector3.down;
            Vector3 elbow = shoulder + along * a + bend * h;
            // Too far to reach: the forearm still ends at the wrist, the elbow drawn in behind it.
            return toWrist.magnitude > upper + lower ? wrist - (wrist - elbow).normalized * lower : elbow;
        }
    }
}
