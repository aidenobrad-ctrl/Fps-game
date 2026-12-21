using System;
using UnityEngine;
using Recoil.Shared.Progression;

namespace Recoil.Client.Online
{
    /// <summary>
    /// The level someone has earned on this computer, for the matches an account does not
    /// count: games with friends, games against bots, and anything played without signing in.
    /// It opens armor, which has to be earned everywhere (weapons are all open in those games).
    ///
    /// It never leaves this computer and is taken at its word, which is why matches found
    /// through Find match go by the account's level instead: the server checks that one.
    /// </summary>
    public static class DeviceProgress
    {
        const string Key = "pb.deviceXp";

        static int _xp = -1;

        /// <summary>XP was earned, or put back to nothing.</summary>
        public static event Action Changed;

        /// <summary>All the XP earned here so far.</summary>
        public static int Xp
        {
            get
            {
                if (_xp < 0) _xp = Mathf.Max(0, PlayerPrefs.GetInt(Key, 0));
                return _xp;
            }
        }

        public static int Level => Levels.LevelFor(Xp);

        /// <summary>
        /// Counts a finished match, by the same rules the account server uses. Returns what it
        /// was worth.
        /// </summary>
        public static int Award(PlayerReport match)
        {
            int earned = MatchXp.For(match, ranked: false);
            if (earned <= 0) return 0;
            _xp = (int)Math.Min((long)Xp + earned, int.MaxValue);
            PlayerPrefs.SetInt(Key, _xp);
            PlayerPrefs.Save();
            Changed?.Invoke();
            return earned;
        }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics()
        {
            _xp = -1;
            Changed = null;
        }
    }
}
