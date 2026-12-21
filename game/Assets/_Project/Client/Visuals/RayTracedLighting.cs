#if RECOIL_RAYTRACING
using UnityEngine;
using GraphicsFormat = UnityEngine.Experimental.Rendering.GraphicsFormat;
using UnityEngine.Rendering;
using UnityEngine.Rendering.RenderGraphModule;
using UnityEngine.Rendering.Universal;
using Recoil.Client.Settings;

namespace Recoil.Client.Visuals
{
    /// <summary>
    /// Ray traced sunlight and sky light, as a renderer feature of the Universal Render Pipeline.
    /// Before anything solid is drawn, the RayTracedLight compute shader works out for
    /// every pixel how much of the sun and how much of the sky it can see. The results go where
    /// URP's own Lit shader already looks for screen-space shadows and ambient occlusion, so
    /// every material in the game is lit by them unchanged.
    ///
    /// The Project Doctor adds it to the renderer; <see cref="GraphicsSetup"/> turns it on and
    /// off with the player's setting. Only the camera the game is played through uses it.
    /// </summary>
    public sealed class RayTracedLighting : ScriptableRendererFeature
    {
        const string ShaderResource = "Shaders/RayTracedLight";

        TracePass _trace;
        RestorePass _restore;

        public override void Create()
        {
            _trace?.Release();
            _trace = new TracePass { renderPassEvent = RenderPassEvent.AfterRenderingPrePasses + 1 };
            _restore = new RestorePass { renderPassEvent = RenderPassEvent.BeforeRenderingTransparents };
        }

        public override void AddRenderPasses(ScriptableRenderer renderer, ref RenderingData renderingData)
        {
            Camera camera = renderingData.cameraData.camera;
            if (!RayTracing.Available || camera.cameraType != CameraType.Game || camera.targetTexture != null) return;
            if (RenderSettings.sun == null || !_trace.Ready(ShaderResource)) return;
            _trace.ConfigureInput(ScriptableRenderPassInput.Depth | ScriptableRenderPassInput.Normal);
            renderer.EnqueuePass(_trace);
            renderer.EnqueuePass(_restore);
        }

        protected override void Dispose(bool disposing) => _trace?.Release();

        // URP's own names, from its Shadows.hlsl and AmbientOcclusion.hlsl.
        const string ShadowsKeyword = "_MAIN_LIGHT_SHADOWS", CascadesKeyword = "_MAIN_LIGHT_SHADOWS_CASCADE",
            ScreenShadowsKeyword = "_MAIN_LIGHT_SHADOWS_SCREEN", OcclusionKeyword = "_SCREEN_SPACE_OCCLUSION";
        static readonly int ShadowMap = Shader.PropertyToID("_ScreenSpaceShadowmapTexture");
        static readonly int OcclusionMap = Shader.PropertyToID("_ScreenSpaceOcclusionTexture");
        static readonly int OcclusionParam = Shader.PropertyToID("_AmbientOcclusionParam");

        /// <summary>Gathers the level and everyone in it, traces the rays and smooths the result.</summary>
        sealed class TracePass : ScriptableRenderPass
        {
            static readonly int Level = Shader.PropertyToID("_Level"), DepthMap = Shader.PropertyToID("_DepthMap"),
                NormalMap = Shader.PropertyToID("_NormalMap"), LightOut = Shader.PropertyToID("_LightOut"),
                LightIn = Shader.PropertyToID("_LightIn"), SunOut = Shader.PropertyToID("_SunOut"),
                SkyOut = Shader.PropertyToID("_SkyOut"), ToWorld = Shader.PropertyToID("_ToWorld"),
                Size = Shader.PropertyToID("_Size"), Eye = Shader.PropertyToID("_Eye"), ToSun = Shader.PropertyToID("_ToSun"),
                Reach = Shader.PropertyToID("_Reach"), Rays = Shader.PropertyToID("_Rays");

            ComputeShader _shader;
            int _traceKernel, _smoothKernel;
            bool _failed;
            RayTracingAccelerationStructure _level;
            RayTracingInstanceCullingConfig _gather;

            /// <summary>Loads what it needs the first time. False, for good, where that cannot be done.</summary>
            public bool Ready(string shaderResource)
            {
                if (_failed) return false;
                if (_level != null) return true;

                _shader = Resources.Load<ComputeShader>(shaderResource);
                if (_shader != null)
                {
                    _traceKernel = _shader.FindKernel("Trace");
                    _smoothKernel = _shader.FindKernel("Smooth");
                }
                if (_shader == null || !_shader.IsSupported(_traceKernel) || !_shader.IsSupported(_smoothKernel))
                {
                    _failed = true;
                    Debug.LogWarning("Recoil: ray tracing could not start, so shadow maps are used instead.");
                    return false;
                }

                _level = new RayTracingAccelerationStructure(new RayTracingAccelerationStructure.Settings(
                    RayTracingAccelerationStructure.ManagementMode.Manual,
                    RayTracingAccelerationStructure.RayTracingModeMask.Everything, -1));

                _gather = new RayTracingInstanceCullingConfig { flags = RayTracingInstanceCullingFlags.None };
                _gather.subMeshFlagsConfig.opaqueMaterials = RayTracingSubMeshFlags.Enabled | RayTracingSubMeshFlags.ClosestHitOnly;
                _gather.subMeshFlagsConfig.alphaTestedMaterials = RayTracingSubMeshFlags.Enabled | RayTracingSubMeshFlags.ClosestHitOnly;
                _gather.subMeshFlagsConfig.transparentMaterials = RayTracingSubMeshFlags.Disabled;
                _gather.instanceTests = new[]
                {
                    // Seen and casting a shadow, then casting a shadow only: your own body, whose
                    // shadow you see but which must not darken the camera inside it.
                    Casting(0x01, (1 << (int)ShadowCastingMode.On) | (1 << (int)ShadowCastingMode.TwoSided)),
                    Casting(0x02, 1 << (int)ShadowCastingMode.ShadowsOnly),
                };
                return true;
            }

            static RayTracingInstanceCullingTest Casting(uint mask, int modes) => new RayTracingInstanceCullingTest
            {
                allowOpaqueMaterials = true,
                allowAlphaTestedMaterials = true,
                allowTransparentMaterials = false,
                layerMask = -1,
                shadowCastingModeMask = modes,
                instanceMask = mask,
            };

            public void Release()
            {
                _level?.Release();
                _level = null;
            }

            sealed class Data
            {
                public ComputeShader Shader;
                public int TraceKernel, SmoothKernel, GroupsX, GroupsY;
                public RayTracingAccelerationStructure Level;
                public TextureHandle Depth, Normals, Light, Sun, Sky;
                public Matrix4x4 ToWorld;
                public Vector4 Size, Eye, ToSun, Reach;
                public int SunRays, SkyRays;
            }

            public override void RecordRenderGraph(RenderGraph renderGraph, ContextContainer frameData)
            {
                var resources = frameData.Get<UniversalResourceData>();
                var camera = frameData.Get<UniversalCameraData>();
                if (!resources.cameraDepthTexture.IsValid() || !resources.cameraNormalsTexture.IsValid()) return;

                // Everything that is in the level this frame, where it is this frame.
                _level.ClearInstances();
                _level.CullInstances(ref _gather);

                RenderTextureDescriptor target = camera.cameraTargetDescriptor;
                int width = target.width, height = target.height;
                var picture = new RenderTextureDescriptor(width, height)
                {
                    graphicsFormat = GraphicsFormat.R16G16_SFloat,
                    depthStencilFormat = GraphicsFormat.None,
                    msaaSamples = 1,
                    enableRandomWrite = true,
                };

                using (IComputeRenderGraphBuilder builder = renderGraph.AddComputePass("Ray Traced Light", out Data data))
                {
                    data.Shader = _shader;
                    data.TraceKernel = _traceKernel;
                    data.SmoothKernel = _smoothKernel;
                    data.GroupsX = (width + 7) / 8;
                    data.GroupsY = (height + 7) / 8;
                    data.Level = _level;
                    data.Depth = resources.cameraDepthTexture;
                    data.Normals = resources.cameraNormalsTexture;
                    data.Light = UniversalRenderer.CreateRenderGraphTexture(renderGraph, picture, "_RayTracedLight", false);
                    picture.graphicsFormat = GraphicsFormat.R8_UNorm;
                    data.Sun = UniversalRenderer.CreateRenderGraphTexture(renderGraph, picture, "_RayTracedSun", false, FilterMode.Bilinear);
                    data.Sky = UniversalRenderer.CreateRenderGraphTexture(renderGraph, picture, "_RayTracedSky", false, FilterMode.Bilinear);

                    Matrix4x4 view = camera.GetViewMatrix();
                    data.ToWorld = (GL.GetGPUProjectionMatrix(camera.GetProjectionMatrix(), true) * view).inverse;
                    data.Size = new Vector4(width, height, 1f / width, 1f / height);
                    data.Eye = camera.worldSpaceCameraPos;
                    // The sun's disc, a little larger than life so that you can see shadows soften.
                    Vector3 toSun = -RenderSettings.sun.transform.forward;
                    data.ToSun = new Vector4(toSun.x, toSun.y, toSun.z, 0.011f);
                    data.Reach = new Vector4(250f, 6f, 0.18f, 0f);
                    GraphicsQuality quality = GameSettings.Quality;
                    data.SunRays = quality >= GraphicsQuality.Ultra ? 4 : quality == GraphicsQuality.High ? 2 : 1;
                    data.SkyRays = quality >= GraphicsQuality.Ultra ? 8 : quality == GraphicsQuality.High ? 4 : 2;

                    builder.UseTexture(data.Depth);
                    builder.UseTexture(data.Normals);
                    builder.UseTexture(data.Light, AccessFlags.ReadWrite);
                    builder.UseTexture(data.Sun, AccessFlags.Write);
                    builder.UseTexture(data.Sky, AccessFlags.Write);
                    builder.SetGlobalTextureAfterPass(data.Sun, ShadowMap);
                    builder.SetGlobalTextureAfterPass(data.Sky, OcclusionMap);
                    builder.AllowGlobalStateModification(true);
                    builder.AllowPassCulling(false);
                    builder.SetRenderFunc(static (Data d, ComputeGraphContext context) => Run(d, context.cmd));
                }
            }

            static void Run(Data d, ComputeCommandBuffer cmd)
            {
                cmd.BuildRayTracingAccelerationStructure(d.Level);

                cmd.SetComputeMatrixParam(d.Shader, ToWorld, d.ToWorld);
                cmd.SetComputeVectorParam(d.Shader, Size, d.Size);
                cmd.SetComputeVectorParam(d.Shader, Eye, d.Eye);
                cmd.SetComputeVectorParam(d.Shader, ToSun, d.ToSun);
                cmd.SetComputeVectorParam(d.Shader, Reach, d.Reach);
                cmd.SetComputeIntParams(d.Shader, Rays, d.SunRays, d.SkyRays, 0, 0);

                cmd.SetRayTracingAccelerationStructure(d.Shader, d.TraceKernel, Level, d.Level);
                cmd.SetComputeTextureParam(d.Shader, d.TraceKernel, DepthMap, d.Depth);
                cmd.SetComputeTextureParam(d.Shader, d.TraceKernel, NormalMap, d.Normals);
                cmd.SetComputeTextureParam(d.Shader, d.TraceKernel, LightOut, d.Light);
                cmd.DispatchCompute(d.Shader, d.TraceKernel, d.GroupsX, d.GroupsY, 1);

                cmd.SetComputeTextureParam(d.Shader, d.SmoothKernel, DepthMap, d.Depth);
                cmd.SetComputeTextureParam(d.Shader, d.SmoothKernel, NormalMap, d.Normals);
                cmd.SetComputeTextureParam(d.Shader, d.SmoothKernel, LightIn, d.Light);
                cmd.SetComputeTextureParam(d.Shader, d.SmoothKernel, SunOut, d.Sun);
                cmd.SetComputeTextureParam(d.Shader, d.SmoothKernel, SkyOut, d.Sky);
                cmd.DispatchCompute(d.Shader, d.SmoothKernel, d.GroupsX, d.GroupsY, 1);

                // What is solid now takes its shadows and occlusion from these pictures.
                cmd.DisableShaderKeyword(ShadowsKeyword);
                cmd.DisableShaderKeyword(CascadesKeyword);
                cmd.EnableShaderKeyword(ScreenShadowsKeyword);
                cmd.EnableShaderKeyword(OcclusionKeyword);
                cmd.SetGlobalVector(OcclusionParam, new Vector4(1f, 0f, 0f, 0f));
            }
        }

        /// <summary>
        /// Back to shadow maps before smoke, glass and other see-through things are drawn: the
        /// traced pictures are of the solid surface behind them.
        /// </summary>
        sealed class RestorePass : ScriptableRenderPass
        {
            sealed class Data
            {
                public bool Shadows, Cascades;
            }

            public override void RecordRenderGraph(RenderGraph renderGraph, ContextContainer frameData)
            {
                var shadows = frameData.Get<UniversalShadowData>();
                using (IComputeRenderGraphBuilder builder = renderGraph.AddComputePass("Ray Traced Light Off", out Data data))
                {
                    data.Shadows = shadows.supportsMainLightShadows && shadows.mainLightShadowCascadesCount == 1;
                    data.Cascades = shadows.supportsMainLightShadows && shadows.mainLightShadowCascadesCount > 1;
                    builder.AllowGlobalStateModification(true);
                    builder.AllowPassCulling(false);
                    builder.SetRenderFunc(static (Data d, ComputeGraphContext context) =>
                    {
                        ComputeCommandBuffer cmd = context.cmd;
                        cmd.DisableShaderKeyword(ScreenShadowsKeyword);
                        cmd.DisableShaderKeyword(OcclusionKeyword);
                        if (d.Shadows) cmd.EnableShaderKeyword(ShadowsKeyword);
                        if (d.Cascades) cmd.EnableShaderKeyword(CascadesKeyword);
                    });
                }
            }
        }
    }
}
#endif
