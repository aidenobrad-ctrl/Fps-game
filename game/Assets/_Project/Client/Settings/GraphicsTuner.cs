using System;

namespace Recoil.Client.Settings
{
    /// <summary>One rung of the ladder Auto climbs: everything about the picture that costs time.</summary>
    public readonly struct GraphicsStep
    {
        public readonly GraphicsQuality Quality;
        public readonly float RenderScale;
        public readonly bool RayTracing;

        public GraphicsStep(GraphicsQuality quality, float renderScale, bool rayTracing = false)
        {
            Quality = quality;
            RenderScale = renderScale;
            RayTracing = rayTracing;
        }
    }

    /// <summary>
    /// Chooses the graphics settings for the player. It begins with a guess from the computer's
    /// parts, then goes by how long the frames of a match really take: one rung down as soon as it
    /// runs slower than it should, one rung up at the start of a match if the last had plenty to
    /// spare. A rung that was too much is left alone for a good many matches before it gets another
    /// chance. If stepping down changes nothing, the graphics are not what holds the game back, and
    /// it puts them back as they were.
    ///
    /// Only arithmetic: <see cref="Visuals.AutoGraphics"/> feeds it frames and applies the result.
    /// </summary>
    public sealed class GraphicsTuner
    {
        /// <summary>From the fastest to the best looking.</summary>
        public static readonly GraphicsStep[] Ladder =
        {
            new GraphicsStep(GraphicsQuality.Low, 0.6f),
            new GraphicsStep(GraphicsQuality.Low, 0.8f),
            new GraphicsStep(GraphicsQuality.Low, 1f),
            new GraphicsStep(GraphicsQuality.Medium, 0.85f),
            new GraphicsStep(GraphicsQuality.Medium, 1f),
            new GraphicsStep(GraphicsQuality.High, 1f),
            new GraphicsStep(GraphicsQuality.Ultra, 1f),
            new GraphicsStep(GraphicsQuality.High, 1f, true),
            new GraphicsStep(GraphicsQuality.Ultra, 1f, true),
        };

        const int MediumStep = 4, FirstExtra = 6, LastWithoutRays = 6;

        /// <summary>Seconds of play judged at a time, and left out after anything changes.</summary>
        const float Window = 5f, Settle = 2f;
        /// <summary>Seconds of play it takes to believe that a computer has time to spare.</summary>
        const float Proof = 40f;
        /// <summary>Everything must stay smooth at this; the extras above High must also keep up with a faster screen, this far.</summary>
        const float Smooth = 60f, Fast = 100f;
        /// <summary>How much faster than it needs to be a match must run before the next one looks better.</summary>
        const float Spare = 1.7f;
        /// <summary>Matches with time to spare before a rung that was too much is tried again.</summary>
        const int Patience = 8;

        public int Step { get; private set; }
        /// <summary>The highest rung not found too slow yet.</summary>
        public int Ceiling { get; private set; }
        /// <summary>Matches with time to spare since the ceiling was hit.</summary>
        public int Waited { get; private set; }
        public GraphicsStep Current => Ladder[Step];

        readonly int _highest;

        float _settle = Settle, _time, _good;
        int _frames, _slow;
        // Where it stood before the first of the steps down it is still judging, and how fast that was.
        int _from = -1;
        float _fromSeconds;
        bool _notGraphics;

        public GraphicsTuner(int highest, int step, int ceiling, int waited = 0)
        {
            _highest = Math.Max(0, Math.Min(Ladder.Length - 1, highest));
            Ceiling = Math.Max(0, Math.Min(_highest, ceiling));
            Step = Math.Max(0, Math.Min(Ceiling, step));
            Waited = waited;
        }

        /// <summary>The highest rung this computer may ever use.</summary>
        public static int Highest(bool rayTracing) => rayTracing ? Ladder.Length - 1 : LastWithoutRays;

        /// <summary>A first guess from the parts. Memory is the graphics card's, in megabytes.</summary>
        public static int Guess(string card, int memory, int threads, int width, int height, bool rayTracing)
        {
            int step = memory >= 10000 ? 7 : memory >= 7500 ? 6 : memory >= 5500 ? 5 : memory >= 3500 ? 4 : memory >= 1800 ? 2 : 1;
            // Graphics built into the processor borrow the computer's own memory, so how much says nothing.
            if (BuiltIn(card)) step = 1;
            if (threads > 0 && threads <= 4) step = Math.Min(step, MediumStep);

            // Twice the pixels of a full HD screen is about a rung's worth of work, and 4K is two.
            float screens = width * (float)height / (1920f * 1080f);
            if (screens > 3f) step -= memory >= 14000 ? 1 : 2;
            else if (screens > 1.5f && memory < 10000) step -= 1;
            return Math.Max(0, Math.Min(Highest(rayTracing), step));
        }

        static bool BuiltIn(string card)
        {
            string name = (card ?? "").ToLowerInvariant();
            if (name.Contains("intel")) return !name.Contains("arc");
            if (name.Contains("radeon")) return !name.Contains(" rx") && !name.Contains(" pro") && !name.Contains("radeon vii");
            return name.Contains("basic render") || name.Contains("llvmpipe") || name.Contains("swiftshader");
        }

        /// <summary>Frames a second a rung has to keep up. Screen and cap are 0 when unknown or not set.</summary>
        public static float Goal(int step, float screen, int cap)
        {
            float goal = step >= FirstExtra && screen > Smooth ? Math.Min(screen, Fast) : Smooth;
            if (screen > 0f) goal = Math.Min(goal, screen);
            return cap > 0 ? Math.Min(goal, cap) : goal;
        }

        /// <summary>A match is starting. True if it is to look better than the last.</summary>
        public bool MatchStarted()
        {
            bool climb = _good >= Proof && !_notGraphics && Step < _highest;
            if (climb && Step >= Ceiling)
            {
                climb = ++Waited >= Patience;
                if (climb) Ceiling = Step + 1;
            }
            if (climb)
            {
                Step++;
                Waited = 0;
            }
            _good = 0f;
            _slow = 0;
            _from = -1;
            Restart();
            return climb;
        }

        /// <summary>One frame of play, <paramref name="seconds"/> long. True if the settings have to change now.</summary>
        public bool Frame(float seconds, float screen, int cap)
        {
            if (seconds <= 0f || seconds > 0.5f) return false;
            if (_settle > 0f)
            {
                _settle -= seconds;
                return false;
            }
            _time += seconds;
            _frames++;
            if (_time < Window) return false;

            float each = _time / _frames, goal = Goal(Step, screen, cap);
            _time = 0f;
            _frames = 0;

            // A little under is still smooth: screens and caps never come out exactly even.
            if (each * goal <= 1.08f)
            {
                _slow = 0;
                // Down here it is smooth, so what was above was too much.
                if (_from > Step) Ceiling = Step;
                _from = -1;
                // At a rung's own goal, so that the next has the room it needs.
                if (each * Goal(Step + 1, screen, cap) * Spare <= 1f) _good += Window;
                return false;
            }
            _good = 0f;
            if (_notGraphics || Step == 0) return false;
            if (++_slow < 2) return false; // one bad moment is not a slow computer

            if (_from < 0)
            {
                _from = Step;
                _fromSeconds = each;
            }
            else if (_from - Step >= 2 && each > _fromSeconds * 0.92f)
            {
                // Two rungs down and no faster: it was the processor, or something else that is running.
                Step = _from;
                _notGraphics = true;
                _from = -1;
                Restart();
                return true;
            }
            _slow = 1; // already known to be slow: the next window decides
            Step--;
            Restart();
            return true;
        }

        void Restart()
        {
            _settle = Settle;
            _time = 0f;
            _frames = 0;
        }
    }
}
