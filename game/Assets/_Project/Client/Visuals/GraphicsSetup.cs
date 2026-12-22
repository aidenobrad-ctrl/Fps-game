using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using Recoil.Client.Settings;

namespace Recoil.Client.Visuals
{
    /// <summary>
    /// Turns the video settings into engine settings: the quality preset (shadows, ambient
    /// occlusion, anti-aliasing, bloom), ray tracing, render scale, VSync, the frame rate cap
    /// and the window mode.
    /// Applied at start and whenever the settings change.
    ///
    /// The preset changes the render pipeline asset at run time. In the Editor that would
    /// save into the project's asset, so the Editor's original values are put back when play
    /// stops.
    /// </summary>
    public static class GraphicsSetup
    {
        struct PipelineValues
        {
            public int Msaa, Cascades, ShadowResolution;
            public float RenderScale, ShadowDistance;
        }

        static bool _initialized;
        static bool _haveOriginal;
        static PipelineValues _original;
        static readonly List<(ScriptableRendererFeature feature, bool active)> OriginalFeatures = new List<(ScriptableRendererFeature, bool)>();
        static WindowMode _appliedWindow;
        static bool _windowApplied;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics()
        {
            _initialized = false;
            _haveOriginal = false;
            _windowApplied = false;
            OriginalFeatures.Clear();
        }

        const string PipelineAssetPath = "Assets/_Project/Rendering/PB_URP_Asset.asset";
        static bool _pipelineReported;

        /// <summary>
        /// The game is drawn with the Universal Render Pipeline: its materials, the soldiers' painted
        /// faces, the post-processing and the quality presets all depend on it. Before the first
        /// scene loads, this makes sure it is on. In the Editor, a project that lost the setting
        /// (opened in another Unity version, or the Project Doctor did not get to run) gets the
        /// game's URP asset put back in Project Settings > Graphics; anywhere else it says what to do.
        /// </summary>
        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
        static void EnsurePipeline()
        {
            if (GraphicsSettings.currentRenderPipeline != null || Application.isBatchMode) return;
#if UNITY_EDITOR
            var asset = UnityEditor.AssetDatabase.LoadAssetAtPath<RenderPipelineAsset>(PipelineAssetPath);
            if (asset != null)
            {
                GraphicsSettings.defaultRenderPipeline = asset;
                Debug.LogWarning("Recoil: no render pipeline was set, so the game was being drawn with Unity's Built-in pipeline " +
                                 "(plain faces, no post-processing). The game's URP asset is now set in Project Settings > Graphics.");
                if (GraphicsSettings.currentRenderPipeline != null) return;
            }
#endif
            if (_pipelineReported) return;
            _pipelineReported = true;
            Debug.LogError("Recoil: the Universal Render Pipeline is not active, so faces, materials and effects will look wrong. " +
                           "Stop Play mode and set Edit > Project Settings > Graphics > Default Render Pipeline to " + PipelineAssetPath +
                           ", or run Recoil > Run Project Doctor.");
        }

        /// <summary>Call once settings are loaded. Safe to call again.</summary>
        public static void Initialize()
        {
            if (Application.isBatchMode) return;
            if (!_initialized)
            {
                _initialized = true;
                GameSettings.Changed += Apply;
                Application.quitting += RestoreEditorPipeline;
            }
            ScreenEffects.Ensure();
            Apply();
        }

        public static void Apply()
        {
            AutoGraphics.Choose();
            GraphicsQuality quality = GameSettings.Quality;

            QualitySettings.vSyncCount = GameSettings.VSync ? 1 : 0;
            Application.targetFrameRate = GameSettings.VSync || GameSettings.FrameCap <= 0 ? -1 : GameSettings.FrameCap;

            if (GraphicsSettings.currentRenderPipeline is UniversalRenderPipelineAsset pipeline)
            {
                if (!_haveOriginal)
                {
                    _haveOriginal = true;
                    _original = new PipelineValues
                    {
                        Msaa = pipeline.msaaSampleCount,
                        Cascades = pipeline.shadowCascadeCount,
                        ShadowResolution = pipeline.mainLightShadowmapResolution,
                        RenderScale = pipeline.renderScale,
                        ShadowDistance = pipeline.shadowDistance,
                    };
                }
                // Ray traced light is one value a pixel, which multisampled edges would smear.
                pipeline.msaaSampleCount = RayTracing.Active || quality == GraphicsQuality.Low ? 1 : quality == GraphicsQuality.Medium ? 2 : 4;
                pipeline.shadowDistance = quality == GraphicsQuality.Low ? 30f : quality == GraphicsQuality.Medium ? 55f : quality == GraphicsQuality.High ? 90f : 120f;
                pipeline.shadowCascadeCount = quality == GraphicsQuality.Low ? 1 : quality == GraphicsQuality.Medium ? 2 : 4;
                pipeline.mainLightShadowmapResolution = quality == GraphicsQuality.Low ? 1024 : quality == GraphicsQuality.Ultra ? 4096 : 2048;
                pipeline.renderScale = Mathf.Clamp(GameSettings.RenderScale, GameSettings.MinRenderScale, GameSettings.MaxRenderScale);
                ApplyFeatures(pipeline, quality);
            }

            if (RenderSettings.sun != null)
                RenderSettings.sun.shadows = quality == GraphicsQuality.Low ? LightShadows.Hard : LightShadows.Soft;

            foreach (Camera camera in Camera.allCameras) ConfigureCamera(camera);
            ScreenEffects.Ensure().ApplyQuality(quality);
            ApplyWindow();
        }

        /// <summary>
        /// Turns the renderer's own extras on or off: ray traced light when it is used, screen-space
        /// ambient occlusion when it is not (it darkens creases and corners from what is on screen).
        /// The Project Doctor puts them on the renderer. URP's screen-space shadows are only there
        /// so that a built game keeps the shaders ray traced shadows need, and are never run.
        /// </summary>
        static void ApplyFeatures(UniversalRenderPipelineAsset pipeline, GraphicsQuality quality)
        {
            foreach (ScriptableRendererData renderer in pipeline.rendererDataList)
            {
                if (renderer == null) continue;
                foreach (ScriptableRendererFeature feature in renderer.rendererFeatures)
                {
                    if (feature == null) continue;
                    bool active;
                    switch (feature.GetType().Name)
                    {
                        case "RayTracedLighting": active = RayTracing.Active; break;
                        case "ScreenSpaceAmbientOcclusion": active = !RayTracing.Active && quality >= GraphicsQuality.Medium; break;
                        case "ScreenSpaceShadows": active = false; break;
                        default: continue;
                    }
                    if (!OriginalFeatures.Exists(entry => entry.feature == feature)) OriginalFeatures.Add((feature, feature.isActive));
                    if (feature.isActive != active) feature.SetActive(active);
                }
            }
        }

        /// <summary>Post-processing and anti-aliasing for a camera that draws the game.</summary>
        public static void ConfigureCamera(Camera camera)
        {
            if (camera == null || !(GraphicsSettings.currentRenderPipeline is UniversalRenderPipelineAsset)) return;
            UniversalAdditionalCameraData data = camera.GetUniversalAdditionalCameraData();
            data.renderPostProcessing = true;
            switch (GameSettings.Quality)
            {
                case GraphicsQuality.Low:
                    data.antialiasing = AntialiasingMode.None;
                    break;
                case GraphicsQuality.Medium:
                    data.antialiasing = AntialiasingMode.FastApproximateAntialiasing;
                    break;
                case GraphicsQuality.High:
                    // Four-times MSAA does it, except with ray tracing, which goes without.
                    data.antialiasing = RayTracing.Active ? AntialiasingMode.SubpixelMorphologicalAntiAliasing : AntialiasingMode.None;
                    data.antialiasingQuality = AntialiasingQuality.High;
                    break;
                default:
                    data.antialiasing = AntialiasingMode.SubpixelMorphologicalAntiAliasing;
                    data.antialiasingQuality = AntialiasingQuality.High;
                    break;
            }
        }

        static void ApplyWindow()
        {
            if (Application.isEditor) return;
            if (_windowApplied && _appliedWindow == GameSettings.Window) return;
            _windowApplied = true;
            _appliedWindow = GameSettings.Window;

            Resolution native = Screen.currentResolution;
            switch (GameSettings.Window)
            {
                case WindowMode.Fullscreen:
                    Screen.SetResolution(native.width, native.height, FullScreenMode.ExclusiveFullScreen);
                    break;
                case WindowMode.Borderless:
                    Screen.SetResolution(native.width, native.height, FullScreenMode.FullScreenWindow);
                    break;
                default:
                    Screen.SetResolution(Mathf.RoundToInt(native.width * 0.75f), Mathf.RoundToInt(native.height * 0.75f), FullScreenMode.Windowed);
                    break;
            }
        }

        /// <summary>Leaves the project's pipeline asset as it was before play started.</summary>
        static void RestoreEditorPipeline()
        {
            if (!Application.isEditor || !_haveOriginal) return;
            if (!(GraphicsSettings.currentRenderPipeline is UniversalRenderPipelineAsset pipeline)) return;
            pipeline.msaaSampleCount = _original.Msaa;
            pipeline.shadowCascadeCount = _original.Cascades;
            pipeline.mainLightShadowmapResolution = _original.ShadowResolution;
            pipeline.renderScale = _original.RenderScale;
            pipeline.shadowDistance = _original.ShadowDistance;
            foreach ((ScriptableRendererFeature feature, bool active) in OriginalFeatures)
            {
                if (feature != null) feature.SetActive(active);
            }
        }
    }
}
