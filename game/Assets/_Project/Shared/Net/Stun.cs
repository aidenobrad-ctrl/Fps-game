using System;

namespace Recoil.Shared.Net
{
    /// <summary>
    /// The question "what address do my packets come from?", as public servers on the internet
    /// answer it (STUN, RFC 8489). A router gives a game a different address on the outside than
    /// it has at home, and only somebody outside can see what that is.
    /// </summary>
    public static class Stun
    {
        /// <summary>Two companies' servers, free for anyone to ask.</summary>
        public static readonly string[] PublicServers = { "stun.l.google.com:19302", "stun.cloudflare.com:3478" };

        public const int QuestionSize = 20;
        const uint Cookie = 0x2112A442u;

        /// <param name="id">Twelve bytes made up for this question. The answer carries them.</param>
        public static int WriteQuestion(byte[] packet, byte[] id)
        {
            Array.Clear(packet, 0, QuestionSize);
            packet[1] = 1;                                     // a binding request, with nothing more in it
            for (int i = 0; i < 4; i++) packet[4 + i] = (byte)(Cookie >> (24 - 8 * i));
            Buffer.BlockCopy(id, 0, packet, 8, 12);
            return QuestionSize;
        }

        /// <summary>Whether a packet is the answer to our question. <paramref name="mine"/> is invalid if it says nothing useful.</summary>
        public static bool IsAnswer(byte[] packet, int length, byte[] id, out NetAddress mine)
        {
            mine = default;
            if (length < QuestionSize || (packet[0] & 0xC0) != 0 || Read32(packet, 4) != Cookie) return false;
            for (int i = 0; i < 12; i++) if (packet[8 + i] != id[i]) return false;
            // From here on it is ours, whatever it says.
            if (packet[0] != 1 || packet[1] != 1) return true;

            int end = Math.Min(length, QuestionSize + Read16(packet, 2));
            for (int at = QuestionSize; at + 4 <= end;)
            {
                int type = Read16(packet, at), size = Read16(packet, at + 2), value = at + 4;
                if (value + size > end) break;
                // Our address and port, IPv4: plain, or crossed with the cookie so that no router on the way "corrects" it.
                if ((type == 0x0001 || type == 0x0020) && size >= 8 && packet[value + 1] == 1)
                {
                    uint host = Read32(packet, value + 4);
                    int port = Read16(packet, value + 2);
                    if (type == 0x0020)
                    {
                        host ^= Cookie;
                        port ^= (int)(Cookie >> 16);
                    }
                    if (port != 0) mine = new NetAddress(host, port);
                    if (type == 0x0020) return true;
                }
                at = value + ((size + 3) & ~3);
            }
            return true;
        }

        static int Read16(byte[] data, int at) => (data[at] << 8) | data[at + 1];
        static uint Read32(byte[] data, int at) => ((uint)data[at] << 24) | ((uint)data[at + 1] << 16) | ((uint)data[at + 2] << 8) | data[at + 3];
    }
}
