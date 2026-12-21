using System.Collections.Generic;
using UnityEngine;

namespace Recoil.Client.Visuals
{
    /// <summary>
    /// Simple shapes made in code, for things that are only looked at: painted lines, flashes,
    /// markers. The levels themselves are made of <see cref="LevelSurfaces"/>.
    /// </summary>
    public static class GreyboxKit
    {
        static readonly Dictionary<PrimitiveType, Mesh> PrimitiveMeshes = new Dictionary<PrimitiveType, Mesh>();

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics()
        {
            PrimitiveMeshes.Clear();
        }

        /// <summary>A unit primitive with no collider, for things that are only looked at.</summary>
        public static GameObject Visual(Transform parent, string name, PrimitiveType shape,
            Vector3 localPosition, Vector3 localScale, Material material, bool castShadows = true)
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            go.transform.localPosition = localPosition;
            go.transform.localScale = localScale;

            go.AddComponent<MeshFilter>().sharedMesh = PrimitiveMesh(shape);
            var renderer = go.AddComponent<MeshRenderer>();
            renderer.sharedMaterial = material;
            if (!castShadows)
            {
                renderer.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
                renderer.receiveShadows = false;
            }
            return go;
        }

        /// <summary>The built-in mesh for a primitive shape, fetched once and shared.</summary>
        public static Mesh PrimitiveMesh(PrimitiveType shape)
        {
            if (PrimitiveMeshes.TryGetValue(shape, out Mesh mesh) && mesh != null) return mesh;

            GameObject temp = GameObject.CreatePrimitive(shape);
            temp.SetActive(false);
            mesh = temp.GetComponent<MeshFilter>().sharedMesh;
            Object.Destroy(temp);

            PrimitiveMeshes[shape] = mesh;
            return mesh;
        }
    }
}
