using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using Recoil.Client.Weapons;
using Recoil.Shared.Loadouts;
using Recoil.Shared.Match;
using Recoil.Shared.Movement;
using Recoil.Shared.Weapons;

namespace Recoil.Client.Visuals
{
    /// <summary>What a body is doing this frame, for <see cref="SoldierView.Animate"/>.</summary>
    public struct SoldierMotion
    {
        /// <summary>World velocity, m/s.</summary>
        public Vector3 Velocity;
        /// <summary>Where they are looking, in degrees; positive pitch is down.</summary>
        public float Yaw, Pitch;
        public float EyeHeight, StandEyeHeight;
        public Stance Stance;
        public bool Grounded;
        /// <summary>The body stays upright however far they look down, and only the weapon and head follow the view: for the player's own.</summary>
        public bool Upright;
    }

    /// <summary>
    /// A player's body as the Blender-made soldier: a realistic body and face (Body), the
    /// uniform, gloves and boots (Uniform) and the plate carrier and belt kit (Kit), each a
    /// skinned mesh over one fifteen-bone skeleton, posed every frame from how the player is
    /// moving. Near the joints the skin follows two bones, so elbows, knees, shoulders and
    /// hips bend smoothly.
    ///
    /// The legs walk and run with the speed, step sideways when strafing, bend to crouch,
    /// leap or hop in the air and stretch out in a slide. The torso and head share the view's pitch,
    /// and the gun turns with them. A long gun is held as a rifleman holds one: side on, the
    /// left shoulder and foot forward, the cheek down on the stock. Gloved hands closed round
    /// the weapon's own grips (the ones the first-person view uses) take the place of the
    /// soldier's open ones, and each arm is solved to its wrist, elbows down and out.
    ///
    /// Purely for looking at: no colliders, and the hitboxes are a separate, fixed set of
    /// shapes, so no pose or outfit makes anyone easier or harder to hit.
    /// </summary>
    public sealed class SoldierView
    {
        public const string Set = "Soldier";
        /// <summary>The armor's model file: a skinned mesh for every layer, on the soldier's own skeleton.</summary>
        public const string ArmorSet = "Armor";
        /// <summary>The model of one layer of armor: "ArmorChest2".</summary>
        public static string ArmorModel(ArmorArea area, int layer) => "Armor" + area + layer;

        /// <summary>
        /// How much of the eye's drop in a crouch the hips drop by: the rest the legs and back
        /// take up. The hitboxes crouch the same way (<c>BodyShapes</c>).
        /// </summary>
        public const float CrouchShare = 0.62f;

        /// <summary>The bones the animation drives, as named in the model file.</summary>
        public static readonly string[] Names =
        {
            "Pelvis", "Torso", "Head", "ThighL", "ShinL", "FootL", "ThighR", "ShinR", "FootR",
            "UpperArmL", "ForearmL", "HandL", "UpperArmR", "ForearmR", "HandR",
        };

        /// <summary>The model file is there, readable, and has the body and every bone.</summary>
        public static bool Available
        {
            get
            {
                if (ModelLibrary.Get(Set, "Body") == null) return false;
                var present = new HashSet<string>();
                foreach (ModelBone bone in ModelLibrary.Bones(Set)) present.Add(bone.Name);
                foreach (string name in Names)
                {
                    if (!present.Contains(name)) return false;
                }
                return true;
            }
        }

        readonly Transform _root;
        readonly Dictionary<string, Transform> _bones = new Dictionary<string, Transform>();
        readonly Dictionary<string, Vector3> _pivots = new Dictionary<string, Vector3>();
        readonly List<(SkinnedMeshRenderer Renderer, ModelZone[] Zones)> _parts = new List<(SkinnedMeshRenderer, ModelZone[])>();
        // The same parts' own shapes, and the things hung on a bone, for finding where a shot landed.
        readonly List<(GameObject Object, Shape Shape)> _shapes = new List<(GameObject, Shape)>();
        readonly List<Shape> _shown = new List<Shape>();
        readonly Vector3 _pelvisRest;
        readonly float _thigh, _shin, _upperArm, _forearm, _ankle, _hipDrop;
        readonly Vector3 _upperRestL, _upperRestR, _foreRestL, _foreRestR;

        // The skeleton in the file's order, and the layers of armor put on so far (kept, switched off, once taken off).
        readonly Transform[] _skeleton;
        readonly Dictionary<string, GameObject> _armor = new Dictionary<string, GameObject>();

        Material _uniform, _gear, _plate, _skin, _lips, _team;
        float _phase, _gait, _air, _slide, _sprint, _time;

        // How far the shoulders turn side on, in degrees: for a long gun, and for a blade or a fist.
        const float LongGunTurn = 30f, BladeTurn = 14f;
        // How far the hips turn with them when the feet are planted, and how much lower they are.
        const float PlantedTurn = 12f, PlantedDrop = 0.018f;
        // A hand of the soldier's own, drawn in to the wrist while a closed one stands in for it.
        static readonly Vector3 HandAway = Vector3.one * 1e-4f;

        Transform _gun, _grip, _support;
        // The gloved hands on the weapon, and what says where they are.
        HandRig _right, _left;
        GunHandling _handling;
        bool _oneHanded;
        float _turnTarget, _turn, _planted;
        // A jump: how much of a run it was taken at, which foot was ahead, whether they are coming down, and the give in the knees after.
        float _leap, _down, _landed;
        bool _leftAhead, _wasAirborne, _ranOff;
        ShadowCastingMode _shadows;

        public Transform Root => _root;
        /// <summary>Where a gun's origin goes. It turns with the view's pitch.</summary>
        public Transform WeaponMount { get; }
        readonly Transform _weaponPivot;

        public SoldierView(Transform parent, bool castShadows)
        {
            _root = new GameObject("Soldier").transform;
            _root.SetParent(parent, false);
            _shadows = castShadows ? ShadowCastingMode.On : ShadowCastingMode.Off;
            try
            {
                // The skeleton, from the file: each bone at its joint, hanging from its parent.
                IReadOnlyList<ModelBone> skeleton = ModelLibrary.Bones(Set);
                var transforms = new Transform[skeleton.Count];
                for (int i = 0; i < skeleton.Count; i++)
                {
                    ModelBone bone = skeleton[i];
                    var t = new GameObject(bone.Name).transform;
                    Transform holder = bone.Parent < 0 ? _root : transforms[bone.Parent];
                    t.SetParent(holder, false);
                    t.localPosition = bone.Pivot - (bone.Parent < 0 ? Vector3.zero : skeleton[bone.Parent].Pivot);
                    transforms[i] = t;
                    _bones[bone.Name] = t;
                    _pivots[bone.Name] = bone.Pivot;
                }
                _skeleton = transforms;

                // Every skinned mesh in the file, all on the one skeleton.
                foreach (ModelMesh model in ModelLibrary.All(Set))
                {
                    // The uniform's and the kit's baked maps: the cloth's weave and stitching, and the shade in its folds.
                    if (model.Skinned) AddPart(model, model.Name);
                }
                Refresh();

                _pelvisRest = _bones["Pelvis"].localPosition;
                _thigh = Length("ThighL", "ShinL");
                _shin = Length("ShinL", "FootL");
                _upperArm = Length("UpperArmL", "ForearmL");
                _forearm = Length("ForearmL", "HandL");
                _ankle = _pivots["FootL"].y;
                _hipDrop = _pivots["Pelvis"].y - _pivots["ThighL"].y;
                _upperRestL = _pivots["ForearmL"] - _pivots["UpperArmL"];
                _upperRestR = _pivots["ForearmR"] - _pivots["UpperArmR"];
                _foreRestL = _pivots["HandL"] - _pivots["ForearmL"];
                _foreRestR = _pivots["HandR"] - _pivots["ForearmR"];

                // The gun's pivot is the right shoulder pocket.
                _weaponPivot = new GameObject("Weapon Pivot").transform;
                _weaponPivot.SetParent(_bones["Torso"], false);
                _weaponPivot.localPosition = new Vector3(0.13f, 0.36f, 0.05f);
                WeaponMount = new GameObject("Weapon Mount").transform;
                WeaponMount.SetParent(_weaponPivot, false);
            }
            catch
            {
                // Leave nothing half built behind for whoever handles the failure.
                Object.Destroy(_root.gameObject);
                throw;
            }
        }

        /// <summary>A skinned mesh on the skeleton, with its baked maps. It takes its materials from the next <see cref="Refresh"/>.</summary>
        GameObject AddPart(ModelMesh model, string maps)
        {
            var meshObject = new GameObject(model.Name);
            meshObject.transform.SetParent(_root, false);
            var renderer = meshObject.AddComponent<SkinnedMeshRenderer>();
            renderer.sharedMesh = model.Mesh;
            renderer.bones = _skeleton;
            renderer.rootBone = _bones["Pelvis"];
            // Generous, so a crouch or a slide never takes the body outside its bounds.
            renderer.localBounds = new Bounds(Vector3.zero, new Vector3(2.4f, 2.8f, 2.4f));
            renderer.shadowCastingMode = _shadows;
            renderer.receiveShadows = _shadows == ShadowCastingMode.On;
            RayTracing.ChangesShape(renderer);
            ModelMaterials.ApplyMaps(renderer, maps, model.TexelScale);
            _parts.Add((renderer, model.Zones));
            if (model.Data != null) _shapes.Add((meshObject, new Shape { Data = model.Data, Bones = _skeleton.Length, Bone = -1 }));
            return meshObject;
        }

        /// <summary>Something the soldier is made of or wears, as it was modelled.</summary>
        public struct Shape
        {
            public ModelData Data;
            /// <summary>How many bones the skeleton has.</summary>
            public int Bones;
            /// <summary>The one bone it hangs on, or -1 for a skin over all of them.</summary>
            public int Bone;
            /// <summary>Where its origin is in the rest pose.</summary>
            public Vector3 Offset;
        }

        /// <summary>Says that something stiff hangs on a bone (headgear, a pack), so that it can be shot at as well. Nothing needs telling when it goes.</summary>
        public void Hung(GameObject thing, ModelMesh model, string bone, Vector3 offset)
        {
            _shapes.RemoveAll(s => s.Object == null);
            int index = System.Array.IndexOf(_skeleton, _bones[bone]);
            if (model.Data != null && !model.Data.Skinned && index >= 0) _shapes.Add((thing, new Shape { Data = model.Data, Bones = _skeleton.Length, Bone = index, Offset = offset }));
        }

        /// <summary>Everything on the soldier now.</summary>
        public IReadOnlyList<Shape> Shapes()
        {
            _shown.Clear();
            foreach ((GameObject thing, Shape shape) in _shapes)
            {
                if (thing != null && thing.activeSelf) _shown.Add(shape);
            }
            return _shown;
        }

        public int BoneCount => _skeleton.Length;
        public Transform BoneAt(int index) => _skeleton[index];
        public Vector3 PivotAt(int index) => ModelLibrary.Bones(Set)[index].Pivot;

        /// <summary>What a mesh made in the rest pose needs to follow the bones.</summary>
        public Matrix4x4[] BindPoses()
        {
            if (_bindPoses != null) return _bindPoses;
            _bindPoses = new Matrix4x4[_skeleton.Length];
            for (int i = 0; i < _bindPoses.Length; i++) _bindPoses[i] = Matrix4x4.Translate(-PivotAt(i));
            return _bindPoses;
        }

        Matrix4x4[] _bindPoses;

        /// <summary>Puts a mesh made in the rest pose on this skeleton.</summary>
        public void Follow(SkinnedMeshRenderer renderer)
        {
            renderer.bones = _skeleton;
            renderer.rootBone = _bones["Pelvis"];
            renderer.localBounds = new Bounds(Vector3.zero, new Vector3(2.4f, 2.8f, 2.4f));
        }

        /// <summary>
        /// Puts on armor, and takes off any other: on each part of the body, every layer up to
        /// the number worn, one over another. Without the model file nothing changes to look at.
        /// </summary>
        public void WearArmor(ArmorData armor)
        {
            bool added = false;
            for (int a = 0; a < ArmorData.Areas; a++)
            {
                var area = (ArmorArea)a;
                int worn = armor != null ? armor.Get(area) : 0;
                for (int layer = 1; layer <= ArmorData.MaxLayers; layer++)
                {
                    string name = ArmorModel(area, layer);
                    if (!_armor.TryGetValue(name, out GameObject piece))
                    {
                        // Made the first time it is worn.
                        if (layer > worn) continue;
                        ModelMesh model = ModelLibrary.Get(ArmorSet, name);
                        // (The bones a mesh follows are numbered, so the two files must list the same ones.)
                        if (model == null || !model.Skinned || model.Mesh.bindposes.Length != _skeleton.Length) continue;
                        piece = AddPart(model, ArmorSet);
                        _armor[name] = piece;
                        added = true;
                    }
                    if (piece.activeSelf != layer <= worn) piece.SetActive(layer <= worn);
                }
            }
            if (added) Refresh();
        }

        float Length(string from, string to) => Mathf.Max(0.05f, (_pivots[to] - _pivots[from]).magnitude);

        /// <summary>A bone of the skeleton, for hanging things on.</summary>
        public Transform Bone(string name) => _bones[name];

        /// <summary>Where a bone's joint is in the model's rest pose.</summary>
        public Vector3 Pivot(string name) => _pivots[name];

        /// <summary>The material a zone of the soldier, or of anything they wear, takes.</summary>
        public Material ZoneMaterial(ModelZone zone)
        {
            switch (zone)
            {
                case ModelZone.Dark: return ModelMaterials.Dark;
                case ModelZone.Metal: return ModelMaterials.Metal;
                case ModelZone.Trim: return _gear ?? ModelMaterials.Dark;
                case ModelZone.Helmet: return _plate ?? ModelMaterials.Dark;
                case ModelZone.Visor: return ModelMaterials.Visor;
                case ModelZone.Team: return _team ?? ModelMaterials.Dark;
                case ModelZone.Skin: return _skin ?? ModelMaterials.Dark;
                case ModelZone.Lips: return _lips ?? _skin ?? ModelMaterials.Dark;
                case ModelZone.Hair: return ModelMaterials.Hair;
                case ModelZone.Eye: return ModelMaterials.EyeWhite;
                case ModelZone.Iris: return ModelMaterials.Iris;
                case ModelZone.Boots: return ModelMaterials.Boots;
                case ModelZone.Glow: return ModelMaterials.Dark;
                default: return _uniform ?? ModelMaterials.Dark;
            }
        }

        /// <summary>Dresses the soldier: the uniform's colour and pattern, the gear's colour, the hard armor's, and the skin tone.</summary>
        public void SetMaterials(Material uniform, Material gear, Material plate, Material skin, Material lips)
        {
            _uniform = uniform;
            _gear = gear;
            _plate = plate;
            _skin = skin;
            _lips = lips;
            Refresh();
        }

        /// <summary>The armbands' colour: the team's, or null for plain dark ones.</summary>
        public void SetTeam(Material team)
        {
            if (ReferenceEquals(team, _team)) return;
            _team = team;
            Refresh();
        }

        void Refresh()
        {
            foreach ((SkinnedMeshRenderer renderer, ModelZone[] zones) in _parts)
            {
                var materials = new Material[zones.Length];
                for (int i = 0; i < zones.Length; i++) materials[i] = ZoneMaterial(zones[i]);
                renderer.sharedMaterials = materials;
            }
        }

        /// <summary>
        /// How the body takes part in shadows: On (seen and casting, the default), Off (seen,
        /// casting none) or ShadowsOnly (not seen at all, only its shadow).
        /// </summary>
        public void SetShadowCasting(ShadowCastingMode mode)
        {
            _shadows = mode;
            foreach ((SkinnedMeshRenderer renderer, ModelZone[] _) in _parts)
            {
                renderer.shadowCastingMode = mode;
                renderer.receiveShadows = mode == ShadowCastingMode.On;
            }
        }

        public void SetVisible(bool visible)
        {
            if (_root.gameObject.activeSelf != visible) _root.gameObject.SetActive(visible);
        }

        /// <summary>
        /// Takes up a weapon built on <see cref="WeaponMount"/>: puts it against the shoulder (or
        /// out in front, for a handgun, a blade or fists) and closes a hand round each of its holds.
        /// </summary>
        public void Hold(in ViewModelLayout weapon)
        {
            LetGo();
            if (weapon.Root == null || weapon.Grip == null) return;
            bool blade = weapon.Kind == ViewModelKind.Blade || weapon.Kind == ViewModelKind.Thrown;
            _gun = weapon.Root;
            _gun.localPosition = weapon.Handgun ? BodyShapes.HandgunHold : blade ? BodyShapes.BladeHold : new Vector3(0f, 0f, -weapon.RearZ - 0.03f);
            _gun.localRotation = blade && !weapon.Handgun ? Quaternion.Euler(BodyShapes.BladeTilt, 0f, 0f) : Quaternion.identity;
            _grip = weapon.Grip;
            _support = weapon.Support;
            _oneHanded = weapon.OneHanded;
            _turnTarget = weapon.Handgun ? 0f : blade ? BladeTurn : LongGunTurn;

            _handling = weapon.Handling;
            if (_handling == null) return;
            _right = Close(_handling.Right, left: false, "HandR");
            _left = Close(_handling.Left, left: true, "HandL");
        }

        /// <summary>Empty hands. The weapon itself is whoever built it's to destroy; the hands on it go with it.</summary>
        public void LetGo()
        {
            if (_right?.Wrist != null) Object.Destroy(_right.Wrist.gameObject);
            if (_left?.Wrist != null) Object.Destroy(_left.Wrist.gameObject);
            _right = _left = null;
            _handling = null;
            _bones["HandR"].localScale = _bones["HandL"].localScale = Vector3.one;
            _gun = _grip = _support = null;
            _oneHanded = false;
            _turnTarget = 0f;
        }

        /// <summary>A gloved hand on the weapon, in place of the soldier's own; nothing (and the open hand stays) without the model.</summary>
        HandRig Close(HandState state, bool left, string bone)
        {
            HandRig hand = state.Present ? HandRig.Make(_gun, left, near: false, ZoneMaterial, _shadows) : null;
            if (hand != null) _bones[bone].localScale = HandAway;
            return hand;
        }

        // ------------------------------------------------------------------ posing

        /// <summary>Poses the body for this frame.</summary>
        public void Animate(in SoldierMotion motion, float dt)
        {
            dt = Mathf.Clamp(dt, 0f, 0.1f);
            Vector3 flat = new Vector3(motion.Velocity.x, 0f, motion.Velocity.z);
            float speed = flat.magnitude;
            // Movement in the body's own frame: z forward, x to the right.
            float r = -motion.Yaw * Mathf.Deg2Rad;
            float localX = flat.x * Mathf.Cos(r) + flat.z * Mathf.Sin(r);
            float localZ = -flat.x * Mathf.Sin(r) + flat.z * Mathf.Cos(r);

            bool sliding = motion.Stance == Stance.Sliding;
            bool airborne = !motion.Grounded && !sliding;
            _gait = Mathf.MoveTowards(_gait, sliding || airborne ? 0f : Mathf.Clamp01(speed / 0.8f), dt * 6f);
            _air = Mathf.MoveTowards(_air, airborne ? 1f : 0f, dt * 6f);
            _slide = Mathf.MoveTowards(_slide, sliding ? 1f : 0f, dt * 8f);

            // A full stride every 1.4 m at a walk, 1.6 m at a run; a sprint's is longer. In the air there is nothing to step on.
            float stride = Mathf.Lerp(1.4f, 2.1f, Mathf.InverseLerp(5.6f, 8.6f, speed));
            _phase = Mathf.Repeat(_phase + speed * dt * (2f * Mathf.PI / stride) * (airborne ? 0.12f : 1f), 2f * Mathf.PI);
            _time += dt;
            float amplitude = Mathf.Clamp(speed / 5.6f, 0f, 1.3f) * _gait;
            float forward = speed > 0.05f ? localZ / speed : 1f;
            float sideways = speed > 0.05f ? localX / speed : 0f;
            if (airborne && !_wasAirborne)
            {
                // Off the ground: a stride carried on into a leap, or, standing, a hop.
                _leap = Mathf.InverseLerp(2.5f, 7f, speed) * Mathf.Clamp01(forward);
                _leftAhead = Mathf.Sin(_phase) >= 0f;
                _ranOff = _sprint > 0.5f;
                _down = 0f;
            }
            if (!airborne && _wasAirborne) _landed = 1f;
            _wasAirborne = airborne;
            _down = Mathf.MoveTowards(_down, airborne && motion.Velocity.y < -0.5f ? 1f : 0f, dt * 3.5f);
            _landed = Mathf.MoveTowards(_landed, 0f, dt * 3.2f);
            // (Whoever jumps at a sprint is still sprinting: the gun stays down until they stop.)
            bool sprinting = airborne ? _ranOff : !sliding && speed > 6.6f && forward > 0.7f;
            _sprint = Mathf.MoveTowards(_sprint, sprinting ? 1f : 0f, dt * 5f);

            // Crouching lowers the hips; the legs bend to keep the feet on the floor.
            float stand = Mathf.Max(0.5f, motion.StandEyeHeight);
            float drop = Mathf.Clamp(stand - motion.EyeHeight, 0f, 0.9f) * CrouchShare;
            drop = Mathf.Lerp(drop, 0.48f, _slide);
            // Ready with a weapon and standing still, the feet are planted: turned, apart and a little bent.
            _planted = Mathf.MoveTowards(_planted, _gun != null && !airborne && !sliding ? 1f - Mathf.Clamp01(speed / 1.2f) : 0f, dt * 5f);
            _turn = Mathf.MoveTowards(_turn, _turnTarget * (1f - 0.7f * _sprint), dt * 150f);
            drop += PlantedDrop * _planted + Mathf.Sin(_landed * _landed * Mathf.PI) * (0.045f + 0.03f * _leap) * (1f - _slide);
            // The hips are lowest as each foot lands at a run, highest over the standing foot at a walk.
            float running = Mathf.InverseLerp(2.5f, 4.5f, speed);
            float landing = Mathf.Abs(Mathf.Cos(_phase));
            float bob = amplitude * 0.035f * Mathf.Lerp(1f - landing, landing, running);
            // And they shift over whichever foot is down, and turn with the stride.
            float shift = amplitude * 0.022f * Mathf.Cos(_phase) * (1f - 0.5f * running);
            float twist = amplitude * 8f * Mathf.Sin(_phase) * Mathf.Clamp(forward, -1f, 1f);
            Transform pelvis = _bones["Pelvis"];
            pelvis.localPosition = _pelvisRest + new Vector3(shift, -drop - bob, 0f);
            pelvis.localRotation = Quaternion.Euler(0f, twist + PlantedTurn * _planted, amplitude * 3f * Mathf.Cos(_phase) * (1f - running));
            float hipHeight = _pelvisRest.y - _hipDrop - drop - bob;
            LegBend(hipHeight, out float thighBase, out float kneeBase);

            Leg("L", _phase, thighBase, kneeBase, amplitude, forward, sideways, front: false);
            Leg("R", _phase + Mathf.PI, thighBase, kneeBase, amplitude, forward, sideways, front: true);

            // The upper body: a lean into a run (more at a sprint), back in a slide, and a share
            // of the view's pitch. The shoulders turn against the hips so the gun stays steady,
            // and standing still the chest rises and falls.
            float pitch = Mathf.Clamp(motion.Pitch, -80f, 80f), bent = motion.Upright ? Mathf.Min(pitch, 0f) * 0.5f : pitch;
            float lean = amplitude * 7f * Mathf.Clamp01(forward) + _sprint * 8f - _slide * 18f + _air * _leap * 7f;
            float breath = (1f - Mathf.Clamp01(amplitude)) * Mathf.Sin(_time * 1.7f) * 1.2f;
            // The shoulders turn side on last, inside the lean, so it is still a lean straight ahead;
            // the head and the weapon turn back by as much, the cheek coming down on the stock.
            Quaternion sideOn = Quaternion.Euler(0f, _turn, 0f), ahead = Quaternion.Euler(0f, -_turn, 0f);
            _bones["Torso"].localRotation = Quaternion.Euler(bent * 0.4f + lean + breath, -twist - PlantedTurn * _planted - _slide * 15f, 0f) * sideOn;
            float cheek = _turnTarget >= LongGunTurn ? _turn * (1f - _sprint) : 0f;
            _bones["Head"].localRotation = ahead * Quaternion.Euler(pitch * 0.35f - lean * 0.6f - breath + cheek * 0.15f, _slide * 15f, cheek * -0.25f);
            // At a sprint the gun comes down and across the chest.
            _weaponPivot.localRotation = ahead * Quaternion.Euler((pitch - bent * 0.4f) * (1f - _sprint) - lean + _sprint * 28f, _slide * 15f - _sprint * 30f, _sprint * -12f);

            Arms(amplitude);
        }

        /// <summary>Hip and knee angles that put the ankle straight under a hip at this height.</summary>
        void LegBend(float hipHeight, out float thigh, out float knee)
        {
            float reach = Mathf.Clamp(hipHeight - _ankle, 0.25f, _thigh + _shin - 0.005f);
            float hip = Mathf.Acos(Mathf.Clamp((_thigh * _thigh + reach * reach - _shin * _shin) / (2f * _thigh * reach), -1f, 1f));
            float inner = Mathf.Acos(Mathf.Clamp((_thigh * _thigh + _shin * _shin - reach * reach) / (2f * _thigh * _shin), -1f, 1f));
            // The thigh swings forward (negative about x) and the shin folds back.
            thigh = -hip * Mathf.Rad2Deg;
            knee = (Mathf.PI - inner) * Mathf.Rad2Deg;
        }

        void Leg(string side, float phase, float thighBase, float kneeBase, float amplitude, float forward, float sideways, bool front)
        {
            float swing = Mathf.Sin(phase);
            // The knee folds most while the leg swings through.
            float lift = Mathf.Max(0f, Mathf.Cos(phase)) * amplitude * 42f;
            float pitch = thighBase - swing * amplitude * 30f * forward - lift * 0.4f;
            float roll = swing * amplitude * 16f * sideways;
            // Planted, the left foot is forward and the right one back, a little apart.
            pitch += (front ? 9f : -7f) * _planted;
            roll += (front ? 4f : -4f) * _planted;
            float knee = kneeBase + lift;
            // Heel first as the leg comes down in front, rolling off the toes behind.
            float roll01 = amplitude * (-12f * Mathf.Max(0f, swing) + 18f * Mathf.Max(0f, -swing) * Mathf.Max(0f, -Mathf.Cos(phase)));

            // In the air: from a run, one knee driven forward and the other leg trailing; from standing,
            // both drawn up a little. Coming down they reach for the ground, not quite together.
            bool ahead = front != _leftAhead;
            float airPitch = Mathf.Lerp(ahead ? -34f : -20f, ahead ? -56f : 20f, _leap), airKnee = Mathf.Lerp(ahead ? 52f : 40f, ahead ? 64f : 46f, _leap);
            float reaching = _down * 0.75f;
            airPitch = Mathf.Lerp(airPitch, Mathf.Lerp(ahead ? -16f : -8f, ahead ? -30f : 2f, _leap), reaching);
            airKnee = Mathf.Lerp(airKnee, Mathf.Lerp(ahead ? 24f : 18f, ahead ? 26f : 30f, _leap), reaching);
            pitch = Mathf.Lerp(pitch, airPitch, _air);
            knee = Mathf.Lerp(knee, airKnee, _air);
            roll *= 1f - _air;
            // In a slide one leg leads and the other folds under.
            pitch = Mathf.Lerp(pitch, front ? -78f : -18f, _slide);
            knee = Mathf.Lerp(knee, front ? 8f : 100f, _slide);

            _bones["Thigh" + side].localRotation = Quaternion.Euler(pitch, 0f, roll);
            _bones["Shin" + side].localRotation = Quaternion.Euler(knee, 0f, 0f);
            // Keep the sole flat on the floor, toes lifting a little through the swing.
            // (Off the ground it hangs, toes down.)
            float level = -(pitch + knee) - lift * 0.2f + roll01 * (1f - _air) * (1f - _slide);
            _bones["Foot" + side].localRotation = Quaternion.Euler(Mathf.Lerp(level, Mathf.Lerp(ahead ? 14f : 26f, -4f, reaching), _air), 0f, -roll);
        }

        void Arms(float amplitude)
        {
            Quaternion body = _root.rotation;
            if (_grip == null)
            {
                // Empty hands: the arms hang a little away from the kit and swing against the legs.
                float swing = Mathf.Sin(_phase) * amplitude * 24f;
                _bones["UpperArmL"].localRotation = Quaternion.Euler(swing, 0f, -3f);
                _bones["UpperArmR"].localRotation = Quaternion.Euler(-swing, 0f, 3f);
                _bones["ForearmL"].localRotation = Quaternion.Euler(-4f - amplitude * 30f + Mathf.Max(0f, swing) * 0.6f, 0f, 0f);
                _bones["ForearmR"].localRotation = Quaternion.Euler(-4f - amplitude * 30f + Mathf.Max(0f, -swing) * 0.6f, 0f, 0f);
                return;
            }

            Transform gun = WeaponMount;
            Vector3 up = gun.up, right = gun.right;
            // Each arm ends at the wrist of the hand closed on the weapon. (Without the hand models,
            // the wrist sits above and behind the grip and the support hand cups the handguard.)
            Vector3 rightWrist = _right != null ? Wrist(_right, _handling.Right, "UpperArmR") : _grip.position + up * 0.055f - gun.forward * 0.02f;
            Vector3 leftWrist;
            if (_left != null)
            {
                leftWrist = Wrist(_left, _handling.Left, "UpperArmL");
            }
            else if (_oneHanded)
            {
                // The free hand is up on guard.
                leftWrist = _bones["Torso"].TransformPoint(new Vector3(-0.13f, 0.2f, 0.3f));
            }
            else
            {
                Transform supportPoint = _support != null ? _support : _grip;
                leftWrist = supportPoint.position - up * 0.02f - right * 0.025f + (_support == null ? gun.forward * 0.08f : Vector3.zero);
            }
            Reach("R", rightWrist, body * new Vector3(0.7f, -1f, -0.3f), body);
            Reach("L", leftWrist, body * new Vector3(-0.8f, -1f, -0.1f), body);
        }

        /// <summary>
        /// Where a closed hand's wrist is. A hold further off than the arm is long is taken
        /// nearer: the hand slides back along the weapon until the arm can reach it.
        /// </summary>
        Vector3 Wrist(HandRig hand, HandState state, string shoulder)
        {
            hand.Pose(state);
            Vector3 wrist = hand.Wrist.position;
            Vector3 away = wrist - _bones[shoulder].position;
            float reach = _upperArm + _forearm - 0.004f;
            if (away.sqrMagnitude <= reach * reach || _gun == null) return wrist;
            Vector3 along = _gun.forward;
            float ahead = Vector3.Dot(away, along);
            float back = ahead - Mathf.Sqrt(Mathf.Max(ahead * ahead - away.sqrMagnitude + reach * reach, 0f));
            if (back <= 0f) return wrist;
            hand.Wrist.position -= along * back;
            return wrist - along * back;
        }

        /// <summary>Solves an arm so its wrist reaches <paramref name="target"/>, the elbow bending towards <paramref name="pole"/>.</summary>
        void Reach(string side, Vector3 target, Vector3 pole, Quaternion body)
        {
            Transform upper = _bones["UpperArm" + side], fore = _bones["Forearm" + side], hand = _bones["Hand" + side];
            Vector3 upperRest = side == "L" ? _upperRestL : _upperRestR;
            Vector3 foreRest = side == "L" ? _foreRestL : _foreRestR;

            Vector3 shoulder = upper.position;
            Vector3 toTarget = target - shoulder;
            float distance = Mathf.Clamp(toTarget.magnitude, 0.05f, _upperArm + _forearm - 0.002f);
            Vector3 direction = toTarget.sqrMagnitude > 1e-6f ? toTarget.normalized : body * Vector3.forward;
            float cosA = Mathf.Clamp((_upperArm * _upperArm + distance * distance - _forearm * _forearm) / (2f * _upperArm * distance), -1f, 1f);
            float sinA = Mathf.Sqrt(1f - cosA * cosA);
            Vector3 bend = Vector3.ProjectOnPlane(pole, direction);
            bend = bend.sqrMagnitude > 1e-6f ? bend.normalized : body * Vector3.down;
            Vector3 elbow = shoulder + direction * (cosA * _upperArm) + bend * (sinA * _upperArm);
            Vector3 wrist = shoulder + direction * distance;

            upper.rotation = Quaternion.FromToRotation(body * upperRest, elbow - shoulder) * body;
            fore.rotation = Quaternion.FromToRotation(body * foreRest, wrist - elbow) * body;
            hand.rotation = fore.rotation;
            (side == "L" ? _left : _right)?.CuffTo(elbow);
        }

        public void Destroy()
        {
            if (_root != null) Object.Destroy(_root.gameObject);
        }
    }
}
