using NUnit.Framework;
using Recoil.Client.Settings;

namespace Recoil.Tests
{
    public class GraphicsTunerTests
    {
        static readonly int Top = GraphicsTuner.Highest(true);

        /// <summary>Plays a match on a computer that takes this long over a frame at each rung.</summary>
        static int Play(GraphicsTuner tuner, System.Func<int, float> frame, float seconds, float screen = 60f, int cap = 240)
        {
            int changes = 0;
            for (float t = 0f; t < seconds;)
            {
                float each = System.Math.Max(frame(tuner.Step), 1f / cap);
                t += each;
                if (tuner.Frame(each, screen, cap)) changes++;
            }
            return changes;
        }

        [Test]
        public void TheFirstGuess_FitsTheParts()
        {
            GraphicsStep Pick(string card, int memory, int width = 1920, int height = 1080, bool rays = false) =>
                GraphicsTuner.Ladder[GraphicsTuner.Guess(card, memory, 12, width, height, rays)];

            Assert.That(Pick("Intel(R) UHD Graphics 620", 8000).Quality, Is.EqualTo(GraphicsQuality.Low), "built in, whatever memory it claims");
            Assert.That(Pick("AMD Radeon(TM) Graphics", 8000).Quality, Is.EqualTo(GraphicsQuality.Low));
            Assert.That(Pick("AMD Radeon RX 6600", 8000).Quality, Is.EqualTo(GraphicsQuality.Ultra));
            Assert.That(Pick("NVIDIA GeForce GTX 1650", 4000).Quality, Is.EqualTo(GraphicsQuality.Medium));
            Assert.That(Pick("NVIDIA GeForce GTX 1660", 6000).Quality, Is.EqualTo(GraphicsQuality.High));
            Assert.That(Pick("NVIDIA GeForce RTX 4070", 12000, rays: true).RayTracing, Is.True);
            Assert.That(Pick("NVIDIA GeForce RTX 4070", 12000).RayTracing, Is.False, "not in a build without it");
            Assert.That(Pick("NVIDIA GeForce GTX 1660", 6000, 3840, 2160).Quality, Is.LessThan(GraphicsQuality.High), "four times the pixels");
        }

        [Test]
        public void TooSlow_StepsDownUntilItIsSmooth_AndStaysThere()
        {
            var tuner = new GraphicsTuner(Top, 6, Top);
            float Frame(int step) => 0.006f + step * 0.003f;
            Play(tuner, Frame, 90f);
            Assert.That(1f / Frame(tuner.Step), Is.GreaterThan(55f));
            int settled = tuner.Step;

            for (int match = 0; match < 5; match++)
            {
                tuner.MatchStarted();
                Assert.That(Play(tuner, Frame, 120f), Is.Zero, "no going up and down");
            }
            Assert.That(tuner.Step, Is.EqualTo(settled));
        }

        [Test]
        public void TimeToSpare_LooksBetterNextMatch_NotDuringOne()
        {
            var tuner = new GraphicsTuner(Top, 2, Top);
            Assert.That(Play(tuner, _ => 0.005f, 120f), Is.Zero);
            Assert.That(tuner.MatchStarted(), Is.True);
            Assert.That(tuner.Step, Is.EqualTo(3));
            Assert.That(tuner.MatchStarted(), Is.False, "nothing has been played since");
        }

        [Test]
        public void SlowBecauseOfSomethingElse_KeepsItsLooks()
        {
            var tuner = new GraphicsTuner(Top, 5, Top);
            Play(tuner, _ => 0.03f, 90f);
            Assert.That(tuner.Step, Is.EqualTo(5), "the graphics were not to blame");
            Assert.That(tuner.Ceiling, Is.EqualTo(Top));
        }

        [Test]
        public void OneHitch_ChangesNothing()
        {
            var tuner = new GraphicsTuner(Top, 5, Top);
            int n = 0;
            Assert.That(Play(tuner, _ => ++n % 900 < 40 ? 0.05f : 0.012f, 60f), Is.Zero);
        }

        [Test]
        public void ACapOrASlowScreen_IsNotSlow()
        {
            var tuner = new GraphicsTuner(Top, 6, Top);
            Assert.That(Play(tuner, _ => 1f / 60f, 60f, 60f, 60), Is.Zero);
            Assert.That(Play(tuner, _ => 1f / 30f, 60f, 144f, 30), Is.Zero);
        }
    }
}
