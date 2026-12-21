using UnityEngine;

namespace Recoil.Client.Visuals
{
    /// <summary>
    /// Whether ray tracing can be used here. The game is built with it when RECOIL_RAYTRACING is
    /// among the project's scripting define symbols; it then needs Direct3D 12 and a graphics
    /// card that can trace rays from any shader (DirectX Raytracing 1.1: an RTX card, or a Radeon
    /// from the RX 6000 series on). Everywhere else shadow maps and screen-space ambient
    /// occlusion do the same jobs, and nothing about the game plays differently.
    /// </summary>
    public static class RayTracing
    {
#if RECOIL_RAYTRACING
        public static bool Available => SystemInfo.supportsInlineRayTracing && SystemInfo.supportsComputeShaders;
#else
        public static bool Available => false;
#endif

        /// <summary>On when it can be and the player has not turned it off.</summary>
        public static bool Active => Available && Settings.GameSettings.RayTracing;

        /// <summary>
        /// Says that a mesh changes shape every frame (a soldier's body), so rays must meet it as
        /// it is posed now, not as it was modelled.
        /// </summary>
        public static void ChangesShape(Renderer renderer)
        {
#if RECOIL_RAYTRACING
            renderer.rayTracingMode = UnityEngine.Experimental.Rendering.RayTracingMode.DynamicGeometry;
#endif
        }
    }
}
