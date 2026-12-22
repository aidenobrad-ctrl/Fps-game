using System;
using System.Security.Cryptography;
using System.Text;

namespace Recoil.Shared.Net
{
    /// <summary>
    /// The code a host reads out to their friends: twelve letters and digits, shown as
    /// K7QF-2M9X-4RTP. It is the address of the host's game (48 bits) and 12 bits that show it
    /// was typed right, stirred together so that it looks like nothing in particular and two
    /// games never have codes that look alike.
    ///
    /// There are no letters I, L, O or U in a code, and it can be typed with those in place of 1
    /// and 0, in small letters, with or without the dashes, or pasted with the rest of the
    /// message it came in.
    ///
    /// Everything else two computers need to agree on before they have spoken is worked out from
    /// the code: where to leave a note (<see cref="Topic"/>), how to seal it
    /// (<see cref="SealedNote"/>), and how to know each other's knock (<see cref="Tag"/>).
    /// </summary>
    public static class JoinCode
    {
        /// <summary>How many letters and digits a code has, without its dashes.</summary>
        public const int Length = 12;

        // Crockford's alphabet: nothing in it is easily taken for something else.
        const string Alphabet = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
        const ulong HalfMask = (1ul << 30) - 1;
        const int Rounds = 4;

        /// <summary>The code for a game at this address.</summary>
        public static string Make(NetAddress address)
        {
            ulong plain = ((ulong)address.Host << 16) | address.Port;
            ulong value = Stir((plain << 12) | Check(plain));
            var text = new StringBuilder(Length + 2);
            for (int i = 0; i < Length; i++)
            {
                if (i == 4 || i == 8) text.Append('-');
                text.Append(Alphabet[(int)(value >> (55 - 5 * i)) & 31]);
            }
            return text.ToString();
        }

        /// <summary>
        /// Finds a code in what somebody typed or pasted. <paramref name="code"/> is it, written
        /// the proper way. False if there is none, or if it has a slip in it.
        /// </summary>
        public static bool TryRead(string text, out NetAddress address, out string code)
        {
            address = default;
            code = null;
            if (string.IsNullOrEmpty(text)) return false;

            for (int start = 0; start < text.Length; start++)
            {
                // A code starts where a word does: not in the middle of a longer one.
                if (Value(text[start]) < 0 || (start > 0 && char.IsLetterOrDigit(text[start - 1]))) continue;
                ulong value = 0;
                int found = 0, at = start;
                for (; at < text.Length && found < Length; at++)
                {
                    int digit = Value(text[at]);
                    if (digit >= 0)
                    {
                        value = (value << 5) | (uint)digit;
                        found++;
                    }
                    else if (!Between(text[at])) break;
                }
                if (found < Length || (at < text.Length && char.IsLetterOrDigit(text[at]))) continue;

                value = Unstir(value);
                ulong plain = value >> 12;
                if ((value & 0xFFF) != Check(plain)) continue;
                var read = new NetAddress((uint)(plain >> 16), (int)(plain & 0xFFFF));
                if (!read.IsValid || read.Host == 0) continue;
                address = read;
                code = Make(read);
                return true;
            }
            return false;
        }

        /// <summary>Whether this could be meant as a code, right or wrong: for telling a slip in a code from an address.</summary>
        public static bool LooksLikeOne(string text)
        {
            if (string.IsNullOrEmpty(text) || text.IndexOf('.') >= 0 || text.IndexOf(':') >= 0) return false;
            int letters = 0;
            foreach (char c in text)
            {
                if (char.IsLetterOrDigit(c)) letters++;
                else if (!Between(c)) return false;
            }
            return letters >= Length - 2 && letters <= Length + 2;
        }

        /// <summary>The name of the place where notes for this code are left. Says nothing about the code or the game.</summary>
        /// <param name="toGuest">For the host's notes to whoever is joining, rather than theirs to the host.</param>
        public static string Topic(string code, bool toGuest = false)
        {
            byte[] hash = Hash(toGuest ? "reply" : "topic", code);
            var name = new StringBuilder(33);
            name.Append('m');
            for (int i = 0; i < 16; i++) name.Append(hash[i].ToString("x2"));
            return name.ToString();
        }

        /// <summary>Eight bytes that show a packet comes from somebody who has the code.</summary>
        public static ulong Tag(string code) => BitConverter.ToUInt64(Hash("tag", code), 0);

        internal static byte[] Hash(string what, string code)
        {
            using (var sha = SHA256.Create()) return sha.ComputeHash(Encoding.ASCII.GetBytes("recoil " + what + " " + code));
        }

        static int Value(char c)
        {
            c = char.ToUpperInvariant(c);
            if (c == 'O') c = '0';
            else if (c == 'I' || c == 'L') c = '1';
            return Alphabet.IndexOf(c);
        }

        /// <summary>What may stand between the letters of a code: spaces, and every kind of dash a chat app makes of one.</summary>
        static bool Between(char c) => c == ' ' || c == '-' || c == '_' || c == '\u00A0' || (c >= '\u2010' && c <= '\u2015') || c == '\u2212';

        static ulong Check(ulong plain) => Mix((uint)(plain >> 24) ^ 0x5EC0A11u, (uint)plain & 0xFFFFFF) & 0xFFF;

        // Two halves, each stirred with the other in turn: it can be undone exactly, and changing
        // any one bit of the address changes about half the code.
        static ulong Stir(ulong value)
        {
            ulong left = value >> 30, right = value & HalfMask;
            for (uint round = 0; round < Rounds; round++)
            {
                ulong next = left ^ (Mix((uint)right, round + 1) & HalfMask);
                left = right;
                right = next;
            }
            return (left << 30) | right;
        }

        static ulong Unstir(ulong value)
        {
            ulong left = value >> 30, right = value & HalfMask;
            for (uint round = Rounds; round-- > 0;)
            {
                ulong before = right ^ (Mix((uint)left, round + 1) & HalfMask);
                right = left;
                left = before;
            }
            return (left << 30) | right;
        }

        static uint Mix(uint x, uint with)
        {
            unchecked
            {
                x ^= with * 0x9E3779B9u;
                x = (x ^ (x >> 16)) * 0x85EBCA6Bu;
                x = (x ^ (x >> 13)) * 0xC2B2AE35u;
                return x ^ (x >> 16);
            }
        }
    }

    /// <summary>
    /// What somebody joining tells the host before the two have spoken: where they can be
    /// reached. The host answers with one of its own if it has moved since it gave out the code.
    /// It passes through a public message service, so it is sealed with the code:
    /// without the code it cannot be read, or changed, or made.
    /// </summary>
    public static class SealedNote
    {
        const byte Kind = 1;
        const int NonceSize = 12, SealSize = 10, PlainSize = 13;

        /// <param name="outside">Where they appear to be from the internet. Invalid if not known.</param>
        /// <param name="inside">Their address on their own network.</param>
        public static string Write(string code, NetAddress outside, NetAddress inside)
        {
            var note = new byte[NonceSize + PlainSize + SealSize];
            var nonce = new byte[NonceSize];
            using (var random = RandomNumberGenerator.Create()) random.GetBytes(nonce);
            Buffer.BlockCopy(nonce, 0, note, 0, NonceSize);
            note[NonceSize] = Kind;
            Put(note, NonceSize + 1, outside);
            Put(note, NonceSize + 7, inside);
            byte[] key = JoinCode.Hash("note", code);
            Cover(note, key);
            Buffer.BlockCopy(Seal(note, key), 0, note, NonceSize + PlainSize, SealSize);
            return Convert.ToBase64String(note);
        }

        public static bool TryRead(string text, string code, out NetAddress outside, out NetAddress inside)
        {
            outside = inside = default;
            byte[] note;
            try
            {
                note = Convert.FromBase64String(text ?? "");
            }
            catch (FormatException)
            {
                return false;
            }
            if (note.Length != NonceSize + PlainSize + SealSize) return false;

            byte[] key = JoinCode.Hash("note", code), seal = Seal(note, key);
            int wrong = 0;
            for (int i = 0; i < SealSize; i++) wrong |= seal[i] ^ note[NonceSize + PlainSize + i];
            if (wrong != 0) return false;
            Cover(note, key);
            if (note[NonceSize] != Kind) return false;
            outside = Get(note, NonceSize + 1);
            inside = Get(note, NonceSize + 7);
            return true;
        }

        /// <summary>Hides what is between the nonce and the seal, or shows it again.</summary>
        static void Cover(byte[] note, byte[] key)
        {
            using (var mac = new HMACSHA256(key))
            {
                var from = new byte[NonceSize + 1];
                Buffer.BlockCopy(note, 0, from, 0, NonceSize);
                from[NonceSize] = (byte)'c';
                byte[] stream = mac.ComputeHash(from);
                for (int i = 0; i < PlainSize; i++) note[NonceSize + i] ^= stream[i];
            }
        }

        static byte[] Seal(byte[] note, byte[] key)
        {
            using (var mac = new HMACSHA256(key))
            {
                var over = new byte[NonceSize + PlainSize + 1];
                Buffer.BlockCopy(note, 0, over, 0, NonceSize + PlainSize);
                over[NonceSize + PlainSize] = (byte)'s';
                return mac.ComputeHash(over);
            }
        }

        static void Put(byte[] data, int at, NetAddress address)
        {
            for (int i = 0; i < 4; i++) data[at + i] = (byte)(address.Host >> (24 - 8 * i));
            data[at + 4] = (byte)(address.Port >> 8);
            data[at + 5] = (byte)address.Port;
        }

        static NetAddress Get(byte[] data, int at) =>
            new NetAddress(((uint)data[at] << 24) | ((uint)data[at + 1] << 16) | ((uint)data[at + 2] << 8) | data[at + 3], (data[at + 4] << 8) | data[at + 5]);
    }
}
