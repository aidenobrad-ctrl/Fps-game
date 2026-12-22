using UnityEngine;
using UnityEngine.Rendering;
using Recoil.Client.Visuals;

namespace Recoil.Client.Weapons
{
    /// <summary>
    /// One gloved hand (art/blender/glove.py), a single skin over every joint a hand has, bent
    /// frame by frame as <see cref="GunHandling"/> says: closed round a grip, fetching a magazine,
    /// pulling a bolt. The first-person view and every soldier use the same one.
    /// </summary>
    public sealed class HandRig
    {
        /// <summary>The model sets, each with the hand twice: in full, and thinned out for hands seen from a few steps away.</summary>
        public const string RightSet = "HandR", LeftSet = "HandL";
        public const string Near = "Hand", Far = "HandFar";
        /// <summary>The glove's own pictures: its relief, and its shade and seams.</summary>
        public const string Maps = "Hands";

        /// <summary>Which way the forearm goes from the wrist of a right hand at rest, as it was modelled (glove.py says when it writes the hands).</summary>
        static readonly Vector3 ForearmRest = new Vector3(-0.073f, -0.059f, -0.996f);

        readonly Transform[] _joints;
        readonly Transform _forearm;
        readonly Vector3 _forearmRest;

        /// <summary>The wrist. Everything else hangs on it.</summary>
        public Transform Wrist { get; }

        HandRig(Transform wrist, Transform forearm, Vector3 forearmRest, Transform[] joints)
        {
            Wrist = wrist;
            _forearm = forearm;
            _forearmRest = forearmRest;
            _joints = joints;
        }

        /// <summary>Builds a hand on <paramref name="parent"/>, the thing its wrist is placed over; null if its model is missing.</summary>
        public static HandRig Make(Transform parent, bool left, bool near, System.Func<ModelZone, Material> zone, ShadowCastingMode shadows)
        {
            string set = left ? LeftSet : RightSet;
            ModelMesh model = ModelLibrary.Get(set, near ? Near : Far) ?? ModelLibrary.Get(set, Near);
            if (model == null || !model.Skinned) return null;

            var skeleton = ModelLibrary.Bones(set);
            var bones = new Transform[skeleton.Count];
            var joints = new Transform[HandHolds.JointNames.Length];
            Transform forearm = null;
            for (int i = 0; i < bones.Length; i++)
            {
                ModelBone bone = skeleton[i];
                bones[i] = new GameObject(bone.Name).transform;
                bones[i].SetParent(bone.Parent >= 0 ? bones[bone.Parent] : parent, false);
                bones[i].localPosition = bone.Parent >= 0 ? bone.Pivot - skeleton[bone.Parent].Pivot : Vector3.zero;
                if (bone.Name == "Forearm") forearm = bones[i];
                int joint = System.Array.IndexOf(HandHolds.JointNames, bone.Name);
                if (joint >= 0) joints[joint] = bones[i];
            }
            foreach (Transform joint in joints)
            {
                if (joint != null) continue;
                Object.Destroy(bones[0].gameObject);
                return null;
            }

            var skin = new GameObject(left ? "Hand L" : "Hand R");
            skin.transform.SetParent(bones[0], false);
            var renderer = skin.AddComponent<SkinnedMeshRenderer>();
            renderer.sharedMesh = model.Mesh;
            renderer.bones = bones;
            renderer.rootBone = bones[0];
            // As far as the fingers can reach, whichever way they bend.
            renderer.localBounds = new Bounds(new Vector3(0f, 0f, 0.05f), Vector3.one * 0.44f);
            renderer.shadowCastingMode = shadows;
            renderer.receiveShadows = shadows == ShadowCastingMode.On;
            RayTracing.ChangesShape(renderer);
            var materials = new Material[model.Zones.Length];
            for (int i = 0; i < materials.Length; i++) materials[i] = zone(model.Zones[i]);
            renderer.sharedMaterials = materials;
            ModelMaterials.ApplyMaps(renderer, Maps, model.TexelScale);

            return new HandRig(bones[0], forearm, left ? new Vector3(-ForearmRest.x, ForearmRest.y, ForearmRest.z) : ForearmRest, joints);
        }

        /// <summary>Puts the wrist and every finger where <paramref name="hand"/> has them.</summary>
        public void Pose(HandState hand)
        {
            Wrist.localPosition = hand.Wrist.At;
            Wrist.localRotation = hand.Wrist.Turn;
            for (int i = 0; i < _joints.Length; i++) _joints[i].localRotation = hand.Joints[i];
        }

        /// <summary>The way from the wrist to the elbow, in the world, if the wrist were not bent at all.</summary>
        public Vector3 Arm => Wrist.TransformDirection(_forearmRest);

        /// <summary>Turns the glove's cuff up the arm it is on, towards an elbow in the world, so that it stays inside the sleeve.</summary>
        public void CuffTo(Vector3 elbow)
        {
            Vector3 along = Wrist.InverseTransformPoint(elbow);
            if (_forearm != null && along.sqrMagnitude > 1e-8f) _forearm.localRotation = Quaternion.FromToRotation(_forearmRest, along);
        }
    }
}
