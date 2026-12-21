# Switching ray tracing on

Unity ignores folders whose names end in `~`, so nothing here is imported or built. The C# side
(`Client/Visuals/RayTracedLighting.cs`, `RayTracing.cs` and part of the Project Doctor) compiles
only with the scripting define `RECOIL_RAYTRACING`.

To switch it on:

1. Move `RayTracedLight.compute` and its `.meta` to `Resources/Shaders`.
2. Add `RECOIL_RAYTRACING` to Project Settings > Player > Windows > Scripting Define Symbols.
3. Run Recoil > Run Project Doctor: it adds the renderer features and makes Direct3D 12 the
   first graphics API. Restart Unity.
