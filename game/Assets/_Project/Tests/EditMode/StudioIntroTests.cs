using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using NUnit.Framework;
using Recoil.Client.UI;

namespace Recoil.Tests
{
    /// <summary>The start-up film's code, shader and sound are made apart, and have to agree.</summary>
    public class StudioIntroTests
    {
        static string Resource(string path)
        {
            string root = Environment.GetEnvironmentVariable("RECOIL_PROJECT") ?? "";
            foreach (string candidate in new[] { root, "." })
            {
                string file = Path.Combine(candidate, "Assets/_Project/Resources", path);
                if (File.Exists(file)) return file;
            }
            Assert.Fail(path + " was not found under Resources");
            return null;
        }

        static float Number(string text, string name)
        {
            Match match = Regex.Match(text, @"#define " + name + @" (-?[0-9.]+)");
            Assert.That(match.Success, name + " is defined");
            return float.Parse(match.Groups[1].Value, CultureInfo.InvariantCulture);
        }

        [Test]
        public void TheMoments_AreTheShaders_InOrder()
        {
            string text = File.ReadAllText(Resource("Shaders/StudioIntroLetters.hlsl"));
            Assert.That(Number(text, "T_END"), Is.EqualTo(StudioIntro.Length).Within(1e-4f));
            Assert.That(Number(text, "T_FLY"), Is.EqualTo(StudioIntro.MenuFrom).Within(1e-4f));
            float[] moments = new[] { "T_RAKE", "T_SLAM", "T_LINE", "T_OUT", "T_DARK", "T_COCK", "T_ONE", "T_TWO", "T_THREE", "T_FOUR", "T_FIVE", "T_AIM", "T_HAMMER", "T_SHOT", "T_HOME", "T_FLY", "T_END" }.Select(n => Number(text, n)).ToArray();
            Assert.That(moments, Is.Ordered.Ascending);
        }

        /// <summary>The menu's title is this picture, and the film ends by laying the word exactly over it.</summary>
        [Test]
        public void ThePictures_AreTheShapeTheShaderTakesThemFor()
        {
            Match mark = Regex.Match(File.ReadAllText(Resource("Shaders/StudioIntro.hlsl")), @"MARK = float2\(([0-9.]+), ([0-9.]+)\)");
            Assert.That(mark.Success);
            float shape = float.Parse(mark.Groups[1].Value, CultureInfo.InvariantCulture) / float.Parse(mark.Groups[2].Value, CultureInfo.InvariantCulture);
            // A PNG says how big it is in bytes 16 to 23.
            byte[] png = File.ReadAllBytes(Resource(StudioIntro.TitleResource + ".png"));
            int wide = (png[16] << 24) | (png[17] << 16) | (png[18] << 8) | png[19], high = (png[20] << 24) | (png[21] << 16) | (png[22] << 8) | png[23];
            Assert.That(wide / (float)high, Is.EqualTo(shape).Within(1e-3f));
            // The guns are cut out of one picture by where they are in it, at its full size.
            Resource(StudioIntro.GunsResource + ".jpg");
            Assert.That(File.ReadAllText(Resource(StudioIntro.GunsResource + ".jpg.meta")), Does.Contain("maxTextureSize: 4096").And.Not.Contain("maxTextureSize: 2048"));
        }

        [Test]
        public void EveryLettersOutline_IsClosed()
        {
            string text = File.ReadAllText(Resource("Shaders/StudioIntroLetters.hlsl"));
            var edges = new List<float[]>();
            foreach (Match match in Regex.Matches(text, @"float4\((-?[0-9.]+), (-?[0-9.]+), (-?[0-9.]+), (-?[0-9.]+)\)"))
                edges.Add(Enumerable.Range(1, 4).Select(k => float.Parse(match.Groups[k].Value, CultureInfo.InvariantCulture)).ToArray());
            Assert.That(edges.Count, Is.EqualTo((int)Number(text, "EDGES_LINE")));
            for (int k = 0, from = 0; k < edges.Count; k++)
            {
                bool closes = Math.Abs(edges[k][2] - edges[from][0]) < 1e-5f && Math.Abs(edges[k][3] - edges[from][1]) < 1e-5f;
                if (closes) { from = k + 1; continue; }
                Assert.That(k + 1, Is.LessThan(edges.Count), "the last outline closes");
                Assert.That(edges[k + 1][0], Is.EqualTo(edges[k][2]).Within(1e-5f), "edge " + k + " leads to the next");
                Assert.That(edges[k + 1][1], Is.EqualTo(edges[k][3]).Within(1e-5f), "edge " + k + " leads to the next");
            }
        }

        [Test]
        public void TheSound_LastsAsLongAsThePicture()
        {
            byte[] ogg = File.ReadAllBytes(Resource("Audio/Intro.ogg"));
            // An Ogg page starts "OggS" and says at byte 6 how many samples have gone by its end; the first holds the rate.
            int first = Array.IndexOf(ogg, (byte)'v') - 1;
            int channels = ogg[first + 11], rate = BitConverter.ToInt32(ogg, first + 12);
            int page = ogg.Length - 27;
            while (page > 0 && !(ogg[page] == 'O' && ogg[page + 1] == 'g' && ogg[page + 2] == 'g' && ogg[page + 3] == 'S')) page--;
            double seconds = BitConverter.ToInt64(ogg, page + 6) / (double)rate;
            Assert.That(channels, Is.EqualTo(2));
            Assert.That(seconds, Is.InRange(StudioIntro.Length, StudioIntro.Length + 3.0));
        }
    }
}
