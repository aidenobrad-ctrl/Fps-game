using UnityEngine;
using UnityEngine.Rendering;

namespace Recoil.Client.FiringRange
{
    /// <summary>
    /// The light and air of every level, set from code so it looks the same whatever the scene's
    /// own lighting settings are and needs no light bake: a photographed sky, a sun standing
    /// where the sky's sun is, soft light from the sky and off the ground, that same sky
    /// reflected in anything shiny, and a haze in the distance.
    /// </summary>
    public static class RangeEnvironment
    {
        const string SkyShaderResource = "Shaders/RecoilSky";
        const string SkyResource = "Sky/SkyClouds";
        const string ReflectionResource = "Sky/SkyLight";

        /// <summary>Where the sun is in the sky picture: how far round it (0 to 1), and how high in degrees.</summary>
        const float SunAcross = 0.5953f, SunHeight = 48f;

        static readonly Color PlainSky = new Color(0.56f, 0.7f, 0.86f);
        static readonly Color Haze = new Color(0.6f, 0.62f, 0.68f);

        static Material _sky;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() => _sky = null;

        public static void Apply(bool createSunLight)
        {
            // Bluish light from above, warm light back off sunlit ground. Ambient occlusion (or
            // ray tracing) takes it away again in corners and indoors.
            RenderSettings.ambientMode = AmbientMode.Trilight;
            RenderSettings.ambientSkyColor = new Color(0.58f, 0.64f, 0.76f);
            RenderSettings.ambientEquatorColor = new Color(0.47f, 0.49f, 0.53f);
            RenderSettings.ambientGroundColor = new Color(0.33f, 0.32f, 0.31f);

            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.Linear;
            RenderSettings.fogColor = Haze;
            RenderSettings.fogStartDistance = 70f;
            RenderSettings.fogEndDistance = 420f;

            if (createSunLight)
            {
                var sun = new GameObject("Sun").AddComponent<Light>();
                sun.type = LightType.Directional;
                sun.color = new Color(1f, 0.94f, 0.84f);
                sun.intensity = 1.7f;
                sun.shadows = LightShadows.Soft;
                // As high as the sun in the sky picture; the sky is then turned to meet it.
                sun.transform.rotation = Quaternion.Euler(SunHeight, -35f, 0f);
                RenderSettings.sun = sun;
            }

            ApplySky();
        }

        static void ApplySky()
        {
            var reflection = Resources.Load<Cubemap>(ReflectionResource);
            if (reflection != null)
            {
                RenderSettings.defaultReflectionMode = DefaultReflectionMode.Custom;
                RenderSettings.customReflectionTexture = reflection;
                RenderSettings.reflectionIntensity = 0.85f;
            }

            if (_sky == null)
            {
                var shader = Resources.Load<Shader>(SkyShaderResource);
                var picture = Resources.Load<Texture2D>(SkyResource);
                if (shader == null || !shader.isSupported || picture == null) return;     // the flat sky colour does
                _sky = new Material(shader) { name = "Recoil Sky" };
                _sky.SetTexture("_Sky", picture);
                _sky.SetColor("_Haze", Haze);
            }

            if (RenderSettings.sun != null)
            {
                Vector3 towards = -RenderSettings.sun.transform.forward;
                _sky.SetVector("_SunDirection", towards);
                _sky.SetFloat("_Turn", Mathf.Atan2(towards.x, towards.z) / (2f * Mathf.PI) + 0.5f - SunAcross);
            }
            RenderSettings.skybox = _sky;
        }

        public static void ConfigureCamera(Camera camera)
        {
            camera.clearFlags = RenderSettings.skybox != null ? CameraClearFlags.Skybox : CameraClearFlags.SolidColor;
            camera.backgroundColor = PlainSky;
            Visuals.GraphicsSetup.ConfigureCamera(camera);
        }
    }
}
