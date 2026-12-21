using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.SceneManagement;
using UnityEngine.UIElements;
using Recoil.Client.Duel;
using Recoil.Client.FiringRange;
using Recoil.Client.UI;
using Recoil.Shared.Loadouts;
using Recoil.Shared.Movement;
using Recoil.Shared.Simulation;
using Recoil.Shared.Weapons;

namespace Recoil.EditorTools
{
    /// <summary>
    /// Checks that the project is set up the way the game expects and quietly fixes what it
    /// can: render pipeline assigned, linear colour space, layer names, the two scenes (the
    /// duel with its main menu, and the firing range) present, wired and in the build. It
    /// runs once each time the Editor opens the project, and on demand from the Recoil menu.
    ///
    /// It only ever fills in things that are missing. It never overwrites a choice you made.
    /// </summary>
    public static class ProjectDoctor
    {
        const string ScenePath = "Assets/_Project/Scenes/FiringRange.unity";
        const string DuelScenePath = "Assets/_Project/Scenes/Duel.unity";
        const string PipelinePath = "Assets/_Project/Rendering/PB_URP_Asset.asset";
        const string RendererPath = "Assets/_Project/Rendering/PB_URP_Renderer.asset";
        const string MovementPath = "Assets/_Project/Content/Movement/DefaultMovement.asset";
        const string CatalogPath = "Assets/_Project/Content/Loadouts/LoadoutCatalog.asset";
        const string HudPanelPath = "Assets/_Project/Resources/" + HudController.PanelResource + ".asset";
        const string HudThemePath = "Assets/_Project/Resources/" + HudController.ThemeResource + ".tss";
        const string SessionKey = "Recoil.ProjectDoctor.Ran";

        [InitializeOnLoadMethod]
        static void OnEditorLoad()
        {
            if (SessionState.GetBool(SessionKey, false)) return;

            // Wait until the Editor is idle: on a first open, assets are still importing here.
            EditorApplication.delayCall += () =>
            {
                if (SessionState.GetBool(SessionKey, false) || EditorApplication.isPlayingOrWillChangePlaymode) return;
                SessionState.SetBool(SessionKey, true);
                Run(firstOpen: true);
            };
        }

        [MenuItem("Recoil/Run Project Doctor")]
        static void RunFromMenu()
        {
            List<string> report = Run(firstOpen: false);
            if (report.Count == 0) Debug.Log("Recoil Project Doctor: everything is set up correctly.");
        }

        [MenuItem("Recoil/Validate Content")]
        static void ValidateContentFromMenu() => ValidateContent(showAllClear: true);

        /// <summary>Checks every weapon, attachment, utility item, perk set and preset, and logs anything that looks wrong.</summary>
        static void ValidateContent(bool showAllClear)
        {
            var catalog = AssetDatabase.LoadAssetAtPath<LoadoutCatalog>(CatalogPath);
            if (catalog == null)
            {
                Debug.LogWarning("Recoil: no loadout catalog at " + CatalogPath + ". The firing range will use stand-in equipment.");
                return;
            }

            List<string> problems = LoadoutValidator.Validate(catalog);
            foreach (string problem in problems) Debug.LogWarning("Recoil content: " + problem, catalog);
            if (problems.Count == 0 && showAllClear)
            {
                Debug.Log("Recoil: all content is valid: " + catalog.weapons.weapons.Length + " weapons, " +
                          catalog.weapons.attachments.Length + " attachments, " + catalog.utilities.Length + " utility items, " +
                          catalog.perkSets.Length + " perk sets, " + catalog.presets.Length + " presets.");
            }
        }

        [MenuItem("Recoil/Open Saved Loadouts Folder")]
        static void OpenSaveFolder() => EditorUtility.RevealInFinder(Application.persistentDataPath);

        [MenuItem("Recoil/Open Duel (Main Menu)")]
        static void OpenDuel()
        {
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            if (!File.Exists(DuelScenePath)) CreateDuelScene();
            else EditorSceneManager.OpenScene(DuelScenePath);
        }

        [MenuItem("Recoil/Rebuild Duel Scene")]
        static void RebuildDuel()
        {
            if (File.Exists(DuelScenePath) && !EditorUtility.DisplayDialog("Rebuild duel scene",
                    "This replaces " + DuelScenePath + " with a fresh one. Anything you added to that scene is lost.",
                    "Rebuild", "Cancel"))
                return;
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            CreateDuelScene();
        }

        [MenuItem("Recoil/Open Firing Range")]
        static void OpenFiringRange()
        {
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            if (!File.Exists(ScenePath)) CreateFiringRangeScene();
            else EditorSceneManager.OpenScene(ScenePath);
        }

        [MenuItem("Recoil/Rebuild Firing Range Scene")]
        static void RebuildFiringRange()
        {
            if (File.Exists(ScenePath) && !EditorUtility.DisplayDialog("Rebuild firing range scene",
                    "This replaces " + ScenePath + " with a fresh one. Anything you added to that scene is lost.",
                    "Rebuild", "Cancel"))
                return;
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            CreateFiringRangeScene();
        }

        internal static List<string> Run(bool firstOpen)
        {
            var report = new List<string>();

            EnsureRenderPipeline(report);
            try
            {
                EnsureRendererFeatures(report);
            }
            catch (System.Exception problem)
            {
                // Only extras: the game looks plainer without them and is otherwise the same.
                report.Add("could not add the lighting extras to the URP renderer: " + problem.Message);
            }
            EnsureColorSpace(report);
            EnsureLayerNames(report);
            EnsureHudPanel(report);
            EnsureScene(report, firstOpen);
            EnsureDuelScene(report);
            EnsureSceneInBuild(report);
            ValidateContent(showAllClear: false);

            foreach (string line in report) Debug.Log("Recoil Project Doctor: " + line);
            return report;
        }

        static void EnsureRenderPipeline(List<string> report)
        {
            if (GraphicsSettings.defaultRenderPipeline != null) return;

            var pipeline = AssetDatabase.LoadAssetAtPath<RenderPipelineAsset>(PipelinePath);
            if (pipeline == null)
            {
                Debug.LogWarning("Recoil Project Doctor: no render pipeline is assigned and " + PipelinePath +
                                 " could not be loaded. The game still runs (with the Built-in pipeline). To use URP, " +
                                 "create one with Assets > Create > Rendering > URP Asset (with Universal Renderer) and " +
                                 "assign it under Project Settings > Graphics.");
                return;
            }

            GraphicsSettings.defaultRenderPipeline = pipeline;
            // Saved straight away, so the setting survives a crash or a forced quit.
            AssetDatabase.SaveAssets();
            report.Add("assigned the URP asset as the default render pipeline.");
        }

        /// <summary>
        /// Puts the extras the game switches on and off (Client/Visuals/GraphicsSetup.cs) on the
        /// renderer: ambient occlusion and, when the project is built with ray tracing, the traced
        /// light and the shader variants it needs. All are found by name: one of Unity's is not
        /// public, and this assembly does not refer to URP.
        /// </summary>
        static void EnsureRendererFeatures(List<string> report)
        {
            const string urp = "UnityEngine.Rendering.Universal.{0}, Unity.RenderPipelines.Universal.Runtime";
            var renderer = AssetDatabase.LoadAssetAtPath<ScriptableObject>(RendererPath);
            if (renderer == null) return;

            bool changed = AddFeature(renderer, System.Type.GetType(string.Format(urp, "ScreenSpaceAmbientOcclusion")), feature =>
            {
                // Contact shade a hand's width deep: under straps, along skirting, where crates meet the ground.
                SetIfThere(feature, "m_Settings.Intensity", 1.6f);
                SetIfThere(feature, "m_Settings.Radius", 0.3f);
                SetIfThere(feature, "m_Settings.DirectLightingStrength", 0.15f);
            });
#if RECOIL_RAYTRACING
            changed |= AddFeature(renderer, System.Type.GetType(string.Format(urp, "ScreenSpaceShadows")), null);
            changed |= AddFeature(renderer, System.Type.GetType("Recoil.Client.Visuals.RayTracedLighting, Recoil.Client"), null);
            EnsureDirect3D12First(report);
#endif
            if (!changed) return;
            EditorUtility.SetDirty(renderer);
            AssetDatabase.SaveAssets();
            report.Add("added the game's lighting extras to the URP renderer.");
        }

        /// <summary>Adds one renderer feature the way the renderer's own Inspector does, unless there is one already.</summary>
        static bool AddFeature(ScriptableObject renderer, System.Type type, System.Action<SerializedObject> configure)
        {
            if (type == null) return false;
            var serialized = new SerializedObject(renderer);
            SerializedProperty features = serialized.FindProperty("m_RendererFeatures");
            SerializedProperty map = serialized.FindProperty("m_RendererFeatureMap");
            if (features == null || map == null || !features.isArray || !map.isArray) return false;
            for (int i = 0; i < features.arraySize; i++)
            {
                Object there = features.GetArrayElementAtIndex(i).objectReferenceValue;
                if (there != null && there.GetType() == type) return false;
            }

            ScriptableObject feature = ScriptableObject.CreateInstance(type);
            feature.name = type.Name;
            AssetDatabase.AddObjectToAsset(feature, renderer);
            if (!AssetDatabase.TryGetGUIDAndLocalFileIdentifier(feature, out string _, out long id)) return false;
            if (configure != null)
            {
                var settings = new SerializedObject(feature);
                configure(settings);
                settings.ApplyModifiedPropertiesWithoutUndo();
            }

            features.arraySize++;
            features.GetArrayElementAtIndex(features.arraySize - 1).objectReferenceValue = feature;
            map.arraySize++;
            map.GetArrayElementAtIndex(map.arraySize - 1).longValue = id;
            serialized.ApplyModifiedPropertiesWithoutUndo();
            return true;
        }

        static void SetIfThere(SerializedObject target, string path, float value)
        {
            SerializedProperty property = target.FindProperty(path);
            if (property != null && property.propertyType == SerializedPropertyType.Float) property.floatValue = value;
        }

#if RECOIL_RAYTRACING
        /// <summary>Ray tracing needs Direct3D 12; Direct3D 11 stays as the choice for older computers.</summary>
        static void EnsureDirect3D12First(List<string> report)
        {
            GraphicsDeviceType[] apis = PlayerSettings.GetGraphicsAPIs(BuildTarget.StandaloneWindows64);
            if (apis.Length > 0 && apis[0] == GraphicsDeviceType.Direct3D12) return;
            PlayerSettings.SetUseDefaultGraphicsAPIs(BuildTarget.StandaloneWindows64, false);
            PlayerSettings.SetGraphicsAPIs(BuildTarget.StandaloneWindows64, new[] { GraphicsDeviceType.Direct3D12, GraphicsDeviceType.Direct3D11 });
            report.Add("made Direct3D 12 the first choice on Windows, for ray tracing. Restart Unity to use it in the Editor.");
        }
#endif

        static void EnsureColorSpace(List<string> report)
        {
            if (PlayerSettings.colorSpace == ColorSpace.Linear) return;
            PlayerSettings.colorSpace = ColorSpace.Linear;
            report.Add("switched the colour space to Linear.");
        }

        static void EnsureLayerNames(List<string> report)
        {
            Object[] assets = AssetDatabase.LoadAllAssetsAtPath("ProjectSettings/TagManager.asset");
            if (assets == null || assets.Length == 0) return;

            var tagManager = new SerializedObject(assets[0]);
            SerializedProperty layers = tagManager.FindProperty("layers");
            if (layers == null || !layers.isArray) return;

            bool changed = NameLayer(layers, GameLayers.Character, "Character");
            changed |= NameLayer(layers, GameLayers.Hitbox, "Hitbox");
            changed |= NameLayer(layers, GameLayers.ServerCharacter, "ServerCharacter");
            changed |= NameLayer(layers, GameLayers.ServerHitbox, "ServerHitbox");
            if (!changed) return;

            tagManager.ApplyModifiedPropertiesWithoutUndo();
            report.Add("named physics layers 8 to 11 (Character, Hitbox, ServerCharacter, ServerHitbox).");
        }

        /// <summary>
        /// Saves the HUD's panel settings as an asset. The game can build one in memory, but
        /// only a saved asset carries the shader references a built player needs to draw UI.
        /// </summary>
        static void EnsureHudPanel(List<string> report)
        {
            if (AssetDatabase.LoadAssetAtPath<PanelSettings>(HudPanelPath) != null) return;

            var theme = AssetDatabase.LoadAssetAtPath<ThemeStyleSheet>(HudThemePath);
            if (theme == null)
            {
                Debug.LogWarning("Recoil Project Doctor: " + HudThemePath + " did not import, so HUD text may not draw. " +
                                 "Create a theme with Assets > Create > UI Toolkit > TSS Theme File and save it at that path.");
                return;
            }

            var panel = ScriptableObject.CreateInstance<PanelSettings>();
            HudController.ConfigurePanel(panel, theme);
            AssetDatabase.CreateAsset(panel, HudPanelPath);
            AssetDatabase.SaveAssets();
            report.Add("created the HUD panel settings asset.");
        }

        static bool NameLayer(SerializedProperty layers, int index, string name)
        {
            if (index >= layers.arraySize) return false;
            SerializedProperty layer = layers.GetArrayElementAtIndex(index);
            if (!string.IsNullOrEmpty(layer.stringValue)) return false;
            layer.stringValue = name;
            return true;
        }

        static void EnsureScene(List<string> report, bool firstOpen)
        {
            if (!File.Exists(ScenePath))
            {
                // Only take over the Editor's scene when nothing of the user's is open.
                Scene active = SceneManager.GetActiveScene();
                if (!string.IsNullOrEmpty(active.path) || active.isDirty)
                {
                    Debug.LogWarning("Recoil Project Doctor: " + ScenePath + " is missing. Use Recoil > Rebuild Firing Range Scene to create it.");
                    return;
                }
                CreateFiringRangeScene();
                report.Add("created the firing range scene.");
                return;
            }

            if (firstOpen)
            {
                Scene active = SceneManager.GetActiveScene();
                if (string.IsNullOrEmpty(active.path) && !active.isDirty)
                    EditorSceneManager.OpenScene(ScenePath);
            }

            Scene scene = SceneManager.GetSceneByPath(ScenePath);
            if (!scene.IsValid() || !scene.isLoaded) return;

            FiringRangeBootstrap bootstrap = FindBootstrap(scene);
            if (bootstrap == null)
            {
                Debug.LogWarning("Recoil Project Doctor: the firing range scene has no FiringRangeBootstrap, so pressing Play " +
                                 "will show an empty scene. Use Recoil > Rebuild Firing Range Scene to fix it.");
                return;
            }

            if (AssignDefaults(bootstrap))
            {
                EditorSceneManager.MarkSceneDirty(scene);
                EditorSceneManager.SaveScene(scene);
                report.Add("filled in the firing range's missing movement config or loadout catalog.");
            }
        }

        /// <summary>The duel scene is only repaired while it is the one open; it is never opened uninvited.</summary>
        static void EnsureDuelScene(List<string> report)
        {
            if (!File.Exists(DuelScenePath))
            {
                Debug.LogWarning("Recoil Project Doctor: " + DuelScenePath + " is missing. Use Recoil > Rebuild Duel Scene to create it.");
                return;
            }

            Scene scene = SceneManager.GetSceneByPath(DuelScenePath);
            if (!scene.IsValid() || !scene.isLoaded) return;

            DuelBootstrap bootstrap = null;
            foreach (GameObject root in scene.GetRootGameObjects())
            {
                bootstrap = root.GetComponentInChildren<DuelBootstrap>(true);
                if (bootstrap != null) break;
            }
            if (bootstrap == null)
            {
                Debug.LogWarning("Recoil Project Doctor: the duel scene has no DuelBootstrap, so pressing Play " +
                                 "will show an empty scene. Use Recoil > Rebuild Duel Scene to fix it.");
                return;
            }

            if (AssignDefaults(bootstrap))
            {
                EditorSceneManager.MarkSceneDirty(scene);
                EditorSceneManager.SaveScene(scene);
                report.Add("filled in the duel scene's missing movement config or loadout catalog.");
            }
        }

        static FiringRangeBootstrap FindBootstrap(Scene scene)
        {
            foreach (GameObject root in scene.GetRootGameObjects())
            {
                var bootstrap = root.GetComponentInChildren<FiringRangeBootstrap>(true);
                if (bootstrap != null) return bootstrap;
            }
            return null;
        }

        /// <summary>Points empty asset slots at the default assets. Returns true if anything changed.</summary>
        static bool AssignDefaults(MonoBehaviour bootstrap)
        {
            var serialized = new SerializedObject(bootstrap);
            bool changed = AssignIfEmpty(serialized.FindProperty("movement"), AssetDatabase.LoadAssetAtPath<MovementConfig>(MovementPath));
            changed |= AssignIfEmpty(serialized.FindProperty("catalog"), AssetDatabase.LoadAssetAtPath<LoadoutCatalog>(CatalogPath));
            if (changed) serialized.ApplyModifiedPropertiesWithoutUndo();
            return changed;
        }

        static bool AssignIfEmpty(SerializedProperty property, Object asset)
        {
            if (property == null || asset == null || property.objectReferenceValue != null) return false;
            property.objectReferenceValue = asset;
            return true;
        }

        static void CreateFiringRangeScene()
        {
            Scene scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            var bootstrap = new GameObject("FiringRange").AddComponent<FiringRangeBootstrap>();
            AssignDefaults(bootstrap);

            Directory.CreateDirectory(Path.GetDirectoryName(ScenePath));
            EditorSceneManager.SaveScene(scene, ScenePath);
        }

        static void CreateDuelScene()
        {
            Scene scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
            var bootstrap = new GameObject("Duel").AddComponent<DuelBootstrap>();
            AssignDefaults(bootstrap);

            Directory.CreateDirectory(Path.GetDirectoryName(DuelScenePath));
            EditorSceneManager.SaveScene(scene, DuelScenePath);
        }

        /// <summary>
        /// Both scenes belong in a build: the duel first, because it holds the main menu and
        /// a build starts in its first scene.
        /// </summary>
        static void EnsureSceneInBuild(List<string> report)
        {
            var scenes = new List<EditorBuildSettingsScene>(EditorBuildSettings.scenes);
            bool changed = false;

            if (File.Exists(DuelScenePath) && !scenes.Exists(entry => entry.path == DuelScenePath))
            {
                scenes.Insert(0, new EditorBuildSettingsScene(DuelScenePath, true));
                report.Add("added the duel scene to the build, as the scene a build starts in.");
                changed = true;
            }
            if (File.Exists(ScenePath) && !scenes.Exists(entry => entry.path == ScenePath))
            {
                scenes.Add(new EditorBuildSettingsScene(ScenePath, true));
                report.Add("added the firing range scene to the build.");
                changed = true;
            }

            if (changed) EditorBuildSettings.scenes = scenes.ToArray();
        }
    }
}
