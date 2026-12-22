using System.Collections.Generic;
using UnityEngine;
using Recoil.Shared.Simulation;

namespace Recoil.Client.Weapons
{
    /// <summary>
    /// Keeps what the player holds in front of everything else, so that it never sinks into a wall
    /// they walk up to, or into their own chest and legs when they look down to load it.
    ///
    /// It is all posed at its true size, then drawn in towards the eye: shrunk about it, which
    /// makes no difference at all to the picture, since everything stays on the same line of sight,
    /// but puts the whole gun within a hand's breadth of the eye, where nothing else can be. (No
    /// second camera, so it is lit, blurred and shaded like the rest of the world.)
    ///
    /// The shadows on the ground are cast by a whole soldier who is only there as a shadow (see
    /// LocalBodyView), whose arms and gun are never quite where these are. So these take no shadows
    /// from them, which showed as blotches sliding over the gun; instead all of it is darkened together,
    /// smoothly, as its owner walks into the shade. (Resources/Materials/Near... are never loaded:
    /// they are there so that a built game keeps the shaders for it.)
    /// </summary>
    public sealed class NearView : MonoBehaviour
    {
        /// <summary>How big it is drawn: the longest gun then ends about 0.2 m from the eye, closer than a wall can come.</summary>
        public const float Scale = 0.15f;
        /// <summary>How close to the eye the camera draws: what 3 cm is at the true size.</summary>
        public const float NearPlane = 0.03f * Scale;
        /// <summary>How bright it is in full shade, against the sun: what is left is the light of the sky.</summary>
        const float Shade = 0.42f;

        static readonly int BaseColor = Shader.PropertyToID("_BaseColor"), ReceiveShadows = Shader.PropertyToID("_ReceiveShadows");
        static readonly RaycastHit[] Hits = new RaycastHit[1];

        /// <summary>One of the shared materials, in a copy that takes no shadows.</summary>
        struct Copy
        {
            public Material Material;
            public Color Color;
        }

        readonly Dictionary<Material, Copy> _copies = new Dictionary<Material, Copy>();
        float _light = 1f, _shown = 1f;

        /// <summary>The one on this object, which may have to be put there first.</summary>
        public static NearView On(Transform view) => view.TryGetComponent(out NearView near) ? near : view.gameObject.AddComponent<NearView>();

        /// <summary>At its true size, to be posed.</summary>
        public void Open() => transform.localScale = Vector3.one;

        /// <summary>Drawn in, to be seen.</summary>
        public void Shut() => transform.localScale = new Vector3(Scale, Scale, Scale);

        /// <summary>Where something drawn here really is: what leaves the gun for the world starts there.</summary>
        public Vector3 True(Vector3 drawn)
        {
            Vector3 eye = transform.position;
            return eye + (drawn - eye) / Mathf.Max(transform.localScale.x, 1e-3f);
        }

        /// <summary>The same, but on this side of any wall that the gun would be through if it were not drawn in.</summary>
        public Vector3 TrueInFront(Vector3 drawn)
        {
            Vector3 eye = transform.position, at = True(drawn), way = at - eye;
            float far = way.magnitude;
            if (far < 0.05f || !Physics.Raycast(eye, way / far, out RaycastHit wall, far + 0.03f, GameLayers.WorldMask, QueryTriggerInteraction.Ignore)) return at;
            return eye + way * (Mathf.Max(wall.distance - 0.05f, 0.05f) / far);
        }

        /// <summary>Puts everything under here in materials that take no shadows. Call for anything new.</summary>
        public void Dress(Transform root)
        {
            if (root == null) return;
            foreach (Renderer renderer in root.GetComponentsInChildren<Renderer>(true))
            {
                Material[] materials = renderer.sharedMaterials;
                bool changed = false;
                for (int i = 0; i < materials.Length; i++)
                {
                    Material near = Near(materials[i]);
                    changed |= near != materials[i];
                    materials[i] = near;
                }
                if (changed) renderer.sharedMaterials = materials;
            }
        }

        Material Near(Material shared)
        {
            // (What gives its own light, a dot or a lens, has no shadows to refuse.)
            if (shared == null || !shared.HasProperty(ReceiveShadows) || !shared.HasProperty(BaseColor)) return shared;
            if (_copies.TryGetValue(shared, out Copy copy) && copy.Material != null) return copy.Material;
            foreach (Copy other in _copies.Values) if (other.Material == shared) return shared;
            var made = new Copy { Material = new Material(shared) { name = shared.name + " (near)" }, Color = shared.GetColor(BaseColor) };
            Settle(made);
            _copies[shared] = made;
            return made.Material;
        }

        /// <summary>The look they were made from may have changed: every copy the same as its original again.</summary>
        public void Refresh()
        {
            foreach (Material shared in new List<Material>(_copies.Keys))
            {
                Copy copy = _copies[shared];
                if (copy.Material == null) continue;
                if (shared == null)
                {
                    Destroy(copy.Material);
                    _copies.Remove(shared);
                    continue;
                }
                copy.Material.CopyPropertiesFromMaterial(shared);
                copy.Color = shared.GetColor(BaseColor);
                Settle(copy);
                _copies[shared] = copy;
            }
        }

        void Settle(in Copy copy)
        {
            copy.Material.EnableKeyword("_RECEIVE_SHADOWS_OFF");
            copy.Material.SetFloat(ReceiveShadows, 0f);
            // Still solid, whatever this is called: it is how a Lit material is left out of the ambient
            // occlusion found on screen, which measures in metres and would blacken every crease of
            // something drawn this small. (The guns have their own, painted.)
            copy.Material.EnableKeyword("_SURFACE_TYPE_TRANSPARENT");
            copy.Material.SetColor(BaseColor, Dimmed(copy.Color, _shown));
        }

        static Color Dimmed(Color color, float light) => new Color(color.r * light, color.g * light, color.b * light * Mathf.Lerp(1.08f, 1f, light), color.a);

        void LateUpdate()
        {
            _light = Mathf.MoveTowards(_light, Sunlit(), Time.deltaTime * 3.5f);
            float shown = Mathf.Lerp(Shade, 1f, _light * _light * (3f - 2f * _light));
            if (Mathf.Abs(shown - _shown) < 0.004f && !(_light == 1f && _shown != 1f)) return;
            _shown = shown;
            foreach (Copy copy in _copies.Values) if (copy.Material != null) copy.Material.SetColor(BaseColor, Dimmed(copy.Color, shown));
        }

        /// <summary>How much of the sun reaches the gun: seen from its grip, its muzzle and either shoulder.</summary>
        float Sunlit()
        {
            Light sun = RenderSettings.sun;
            if (sun == null || !sun.isActiveAndEnabled || sun.shadows == LightShadows.None) return 1f;
            Vector3 eye = transform.position, towards = -sun.transform.forward;
            Vector3 ahead = transform.forward * 0.3f, right = transform.right * 0.18f;
            int lit = 0;
            for (int i = 0; i < 4; i++)
            {
                Vector3 from = eye + (i == 0 ? ahead : i == 1 ? right : i == 2 ? -right : ahead * -0.4f);
                if (Physics.RaycastNonAlloc(from, towards, Hits, 120f, GameLayers.WorldMask, QueryTriggerInteraction.Ignore) == 0) lit++;
            }
            return lit / 4f;
        }

        void OnDestroy()
        {
            foreach (Copy copy in _copies.Values) if (copy.Material != null) Destroy(copy.Material);
            _copies.Clear();
        }
    }
}
