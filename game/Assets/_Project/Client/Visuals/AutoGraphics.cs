using UnityEngine;
using Recoil.Client.Settings;

namespace Recoil.Client.Visuals
{
    /// <summary>
    /// The Auto choice in the video settings: tells the <see cref="GraphicsTuner"/> what computer
    /// this is and how long its frames take, puts what it chooses in the video settings, and
    /// remembers it on this computer. A new graphics card or screen starts it over.
    /// </summary>
    public static class AutoGraphics
    {
        static GraphicsTuner _tuner;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() => _tuner = null;

        static bool Working => GameSettings.AutoGraphics && !Application.isBatchMode;

        /// <summary>Fills in the settings Auto decides. Called before they are used.</summary>
        public static void Choose()
        {
            if (!Working) return;
            if (_tuner == null) _tuner = Remember();
            GraphicsStep step = _tuner.Current;
            GameSettings.Quality = step.Quality;
            GameSettings.RenderScale = step.RenderScale;
            GameSettings.RayTracing = step.RayTracing;
        }

        /// <summary>A match is about to be played: the time to look better, if the last one had time to spare.</summary>
        public static void MatchStarted()
        {
            if (!Working || _tuner == null) return;
            bool changed = _tuner.MatchStarted();
            Save();
            if (changed) GameSettings.Apply();
        }

        /// <summary>Call every frame the player is alive and playing.</summary>
        public static void Playing()
        {
            if (!Working || _tuner == null || !Application.isFocused) return;
            int cap = GameSettings.VSync ? 0 : GameSettings.FrameCap;
            if (!_tuner.Frame(Time.unscaledDeltaTime, ScreenRate, cap)) return;
            Save();
            GameSettings.Apply();
        }

        static GraphicsTuner Remember()
        {
            int highest = GraphicsTuner.Highest(RayTracing.Available);
            if (PlayerPrefs.GetString("pb.autoFor", "") == Computer())
                return new GraphicsTuner(highest, PlayerPrefs.GetInt("pb.autoStep", 0), PlayerPrefs.GetInt("pb.autoCeiling", highest), PlayerPrefs.GetInt("pb.autoWaited", 0));

            Resolution screen = Screen.currentResolution;
            int guess = GraphicsTuner.Guess(SystemInfo.graphicsDeviceName, SystemInfo.graphicsMemorySize, SystemInfo.processorCount,
                screen.width, screen.height, RayTracing.Available);
            Debug.Log($"Recoil: graphics chosen for {SystemInfo.graphicsDeviceName}, {SystemInfo.graphicsMemorySize} MB, " +
                      $"{screen.width}x{screen.height}: step {guess} of {highest}.");
            return new GraphicsTuner(highest, guess, highest);
        }

        static void Save()
        {
            PlayerPrefs.SetString("pb.autoFor", Computer());
            PlayerPrefs.SetInt("pb.autoStep", _tuner.Step);
            PlayerPrefs.SetInt("pb.autoCeiling", _tuner.Ceiling);
            PlayerPrefs.SetInt("pb.autoWaited", _tuner.Waited);
        }

#if UNITY_2022_2_OR_NEWER
        static float ScreenRate => (float)Screen.currentResolution.refreshRateRatio.value;
#else
        static float ScreenRate => Screen.currentResolution.refreshRate;
#endif

        static string Computer()
        {
            Resolution screen = Screen.currentResolution;
            return $"{SystemInfo.graphicsDeviceName}|{screen.width}x{screen.height}|{RayTracing.Available}";
        }
    }
}
