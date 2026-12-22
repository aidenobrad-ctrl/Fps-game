using System;
using System.Collections.Generic;
using System.IO;
using NUnit.Framework;
using Recoil.Client.UI;

namespace Recoil.Tests
{
    /// <summary>The list of versions, which the menu and Update.bat both read.</summary>
    public class GameVersionTests
    {
        static string List()
        {
            foreach (string root in new[] { Environment.GetEnvironmentVariable("RECOIL_PROJECT") ?? "", "." })
            {
                string file = Path.Combine(root, "Assets/_Project/Resources", GameVersion.Resource + ".txt");
                if (File.Exists(file)) return File.ReadAllText(file);
            }
            Assert.Fail("the list of versions was not found");
            return "";
        }

        [Test]
        public void EveryLine_IsAVersionOrItsNews_NewestFirst()
        {
            string text = List();
            List<GameVersion> all = GameVersion.Read(text);
            int headings = 0, news = 0;
            foreach (string line in text.Split('\n'))
            {
                string t = line.Trim();
                if (t.StartsWith("- ")) news++;
                else if (t.Length > 0 && t[0] != '#') headings++;
            }
            Assert.That(all.Count, Is.EqualTo(headings), "every heading was understood");
            int told = 0;
            for (int i = 0; i < all.Count; i++)
            {
                told += all[i].News.Count;
                Assert.That(all[i].Number, Is.EqualTo(all.Count - i));
                Assert.That(all[i].Title, Is.Not.Empty.And.Not.EndWith("."));
                Assert.That(all[i].Title.Length, Is.LessThan(56), "it has to fit on a line of the menu");
                if (i > 0) Assert.That(all[i].Date, Is.LessThanOrEqualTo(all[i - 1].Date));
            }
            Assert.That(told, Is.EqualTo(news));
            // The Windows window Update.bat runs in shows only plain letters reliably.
            foreach (char c in text) Assert.That((int)c, Is.LessThan(127));
        }
    }
}
