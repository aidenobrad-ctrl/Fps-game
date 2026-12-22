using System;
using System.Collections.Generic;
using System.Globalization;
using UnityEngine;

namespace Recoil.Client.UI
{
    /// <summary>
    /// Which version of the game this is: the newest in Resources/Updates.txt, which lists them
    /// all with what each one brought. Update.bat reads the same file.
    /// </summary>
    public sealed class GameVersion
    {
        public const string Resource = "Updates";

        public int Number { get; private set; }
        public DateTime Date { get; private set; }
        public string Title { get; private set; }
        public IReadOnlyList<string> News => _news;

        readonly List<string> _news = new List<string>();
        static GameVersion _current;

        /// <summary>This copy's version. Its number is 0 if the list is missing.</summary>
        public static GameVersion Current
        {
            get
            {
                if (_current != null) return _current;
                var list = Resources.Load<TextAsset>(Resource);
                List<GameVersion> all = Read(list != null ? list.text : "");
                return _current = all.Count > 0 ? all[0] : new GameVersion { Title = "" };
            }
        }

        /// <summary>For the corner of a screen: "version 21  ·  Three things to click".</summary>
        public static string Line => Current.Number > 0 ? "version " + Current.Number + "  ·  " + Current.Title : "version " + Application.version;

        /// <summary>Every version in the list, newest first. Lines it cannot make sense of are passed over.</summary>
        public static List<GameVersion> Read(string text)
        {
            var all = new List<GameVersion>();
            foreach (string raw in text.Split('\n'))
            {
                string line = raw.Trim();
                if (line.Length == 0 || line[0] == '#') continue;
                if (line.StartsWith("- "))
                {
                    if (all.Count > 0) all[all.Count - 1]._news.Add(line.Substring(2).Trim());
                    continue;
                }
                string[] parts = line.Split(new[] { '|' }, 3);
                if (parts.Length < 3 || !int.TryParse(parts[0].Trim(), out int number) ||
                    !DateTime.TryParseExact(parts[1].Trim(), "d MMM yyyy", CultureInfo.InvariantCulture, DateTimeStyles.None, out DateTime date)) continue;
                all.Add(new GameVersion { Number = number, Date = date, Title = parts[2].Trim() });
            }
            return all;
        }
    }
}
