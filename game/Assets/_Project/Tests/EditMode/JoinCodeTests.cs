using System;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using NUnit.Framework;
using Recoil.Shared.Net;

namespace Recoil.Tests
{
    public class JoinCodeTests
    {
        static readonly NetAddress Somewhere = new NetAddress(0xCB007105u, 7777);

        static IEnumerable<NetAddress> Addresses(int count)
        {
            var random = new Random(7);
            for (int i = 0; i < count; i++) yield return new NetAddress((uint)random.Next(1, int.MaxValue) * 2u + (uint)random.Next(2), random.Next(1, 65536));
        }

        [Test]
        public void ACode_LeadsBackToTheAddress()
        {
            foreach (NetAddress address in Addresses(2000))
            {
                string code = JoinCode.Make(address);
                Assert.That(code, Does.Match("^[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}-[0-9A-HJKMNP-TV-Z]{4}$"));
                Assert.That(JoinCode.TryRead(code, out NetAddress read, out string same), code);
                Assert.That(read, Is.EqualTo(address));
                Assert.That(same, Is.EqualTo(code));
            }
        }

        [Test]
        public void ACode_CanBeTypedCarelessly_OrPastedWithTheMessageItCameIn()
        {
            foreach (NetAddress address in Addresses(300))
            {
                string code = JoinCode.Make(address), bare = code.Replace("-", "");
                foreach (string typed in new[]
                {
                    code.ToLowerInvariant(), bare, "  " + code + "\n", bare.Insert(6, " "), code.Replace('0', 'O').Replace('1', 'l'), code.Replace('-', '\u2013'),
                    "come play: " + code + " :)", "Join my game with the code " + code + ". It is on now!", "code " + code, "*" + code + "*",
                })
                {
                    Assert.That(JoinCode.TryRead(typed, out NetAddress read, out string same), typed);
                    Assert.That(read, Is.EqualTo(address), typed);
                    Assert.That(same, Is.EqualTo(code), typed);
                }
            }
        }

        [Test]
        public void ASlipInACode_IsNoticed()
        {
            const string alphabet = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
            int tried = 0, missed = 0;
            foreach (NetAddress address in Addresses(400))
            {
                char[] code = JoinCode.Make(address).Replace("-", "").ToCharArray();
                for (int at = 0; at < code.Length; at++)
                {
                    char right = code[at];
                    code[at] = alphabet[(alphabet.IndexOf(right) + 1 + at) % 32];
                    tried++;
                    if (JoinCode.TryRead(new string(code), out _, out _)) missed++;
                    code[at] = right;
                }
            }
            // One in 4096 gets past, which only means looking for a game that is not there.
            Assert.That(missed, Is.LessThan(tried / 500));
            foreach (string text in new[] { null, "", "hello", "127.0.0.1", "192.168.1.20:7777", "K7QF-2M9X", "my-friends-pc.example.com" })
                Assert.That(JoinCode.TryRead(text, out _, out _), Is.False, text);
            Assert.That(JoinCode.LooksLikeOne("K7QF-2M9X-4RT"), Is.True);
            Assert.That(JoinCode.LooksLikeOne("192.168.1.200"), Is.False);
        }

        [Test]
        public void NeighbouringAddresses_HaveCodesThatLookNothingAlike()
        {
            string a = JoinCode.Make(Somewhere), b = JoinCode.Make(new NetAddress(Somewhere.Host, Somewhere.Port + 1));
            int same = 0;
            for (int i = 0; i < a.Length; i++) if (a[i] == b[i] && a[i] != '-') same++;
            Assert.That(same, Is.LessThan(5));
            Assert.That(JoinCode.Topic(a), Is.Not.EqualTo(JoinCode.Topic(b)));
            Assert.That(JoinCode.Topic(a), Does.Match("^[a-z0-9]{33}$"));
        }

        [Test]
        public void ANote_CanBeReadWithTheCode_AndNotWithoutIt()
        {
            string code = JoinCode.Make(Somewhere), other = JoinCode.Make(new NetAddress(1, 1));
            NetAddress outside = new NetAddress(0xC6336409u, 51234), inside = new NetAddress(0xC0A80114u, 50000);
            string note = SealedNote.Write(code, outside, inside);
            Assert.That(note, Is.Not.EqualTo(SealedNote.Write(code, outside, inside)), "no two notes look alike");
            Assert.That(SealedNote.TryRead(note, code, out NetAddress o, out NetAddress i));
            Assert.That(o, Is.EqualTo(outside));
            Assert.That(i, Is.EqualTo(inside));
            Assert.That(SealedNote.TryRead(note, other, out _, out _), Is.False);
            Assert.That(SealedNote.TryRead("hello", code, out _, out _), Is.False);
            byte[] bytes = Convert.FromBase64String(note);
            for (int k = 0; k < bytes.Length; k++)
            {
                bytes[k] ^= 4;
                Assert.That(SealedNote.TryRead(Convert.ToBase64String(bytes), code, out _, out _), Is.False, "changed at " + k);
                bytes[k] ^= 4;
            }
        }

        [Test]
        public void AnAddressServersAnswer_IsUnderstood()
        {
            // The example answer from RFC 5769, section 2.2.
            byte[] answer = Hex("0101003c2112a442b7e7a701bc34d686fa87dfae8022000b7465737420766563746f7220002000080001a147e112a643000800142b91f599fd9e90c38c7489f92af9ba53f06be7d780280004c07d4c96");
            byte[] id = Hex("b7e7a701bc34d686fa87dfae");
            Assert.That(Stun.IsAnswer(answer, answer.Length, id, out NetAddress mine));
            Assert.That(mine.ToString(), Is.EqualTo("192.0.2.1:32853"));
            for (int length = 0; length < answer.Length; length++) Stun.IsAnswer(answer, length, id, out _);
            id[3]++;
            Assert.That(Stun.IsAnswer(answer, answer.Length, id, out _), Is.False, "the answer to somebody else's question");

            var question = new byte[Stun.QuestionSize];
            Assert.That(Stun.WriteQuestion(question, id), Is.EqualTo(20));
            Assert.That(BitConverter.ToString(question, 0, 8), Is.EqualTo("00-01-00-00-21-12-A4-42"));
        }

        static byte[] Hex(string text)
        {
            var bytes = new byte[text.Length / 2];
            for (int i = 0; i < bytes.Length; i++) bytes[i] = Convert.ToByte(text.Substring(2 * i, 2), 16);
            return bytes;
        }

        /// <summary>Against a stand-in for ntfy that answers the way the real one does.</summary>
        [Test]
        public void NotesPassThroughNtfy()
        {
            using (var server = new FakeNtfy())
            using (var host = new NtfyMeetingPoint(server.Url))
            using (var guest = new NtfyMeetingPoint(server.Url))
            {
                host.Listen("m0123");
                Wait(() => host.Listening, "listening");
                guest.Post("m0123", "abc+/=");
                string note = null;
                Wait(() => host.TryTake(out note), "a note");
                Assert.That(note, Is.EqualTo("abc+/="));
                Assert.That(server.LastPost, Does.StartWith("POST /m0123 HTTP/1.1").And.Contain("Cache: no").And.Contain("Firebase: no"));

                // The line goes dead: it comes back by itself, and notes get through again.
                server.HangUp();
                Wait(() => !host.Listening, "the line is dead");
                Wait(() => host.Listening, "listening again");
                guest.Post("m0123", "second");
                Wait(() => host.TryTake(out note), "a note after that");
                Assert.That(note, Is.EqualTo("second"));
                Assert.That(guest.Failures, Is.EqualTo(0));
            }

            using (var nowhere = new NtfyMeetingPoint("http://127.0.0.1:9"))
            {
                nowhere.Post("m0123", "abc");
                Wait(() => nowhere.Failures == 1, "a failure is counted");
            }
        }

        static void Wait(Func<bool> done, string what)
        {
            for (int i = 0; i < 800; i++)
            {
                if (done()) return;
                Thread.Sleep(10);
            }
            Assert.Fail("waited too long for: " + what);
        }

        sealed class FakeNtfy : IDisposable
        {
            readonly TcpListener _listener = new TcpListener(IPAddress.Loopback, 0);
            readonly List<TcpClient> _listeners = new List<TcpClient>();
            volatile bool _closed;
            public volatile string LastPost = "";

            public string Url => "http://127.0.0.1:" + ((IPEndPoint)_listener.LocalEndpoint).Port;

            public FakeNtfy()
            {
                _listener.Start();
                new Thread(Run) { IsBackground = true }.Start();
            }

            void Run()
            {
                while (!_closed)
                {
                    TcpClient client;
                    try { client = _listener.AcceptTcpClient(); }
                    catch (Exception) { return; }
                    new Thread(() => { try { Serve(client); } catch (Exception) { client.Close(); } }) { IsBackground = true }.Start();
                }
            }

            void Serve(TcpClient client)
            {
                NetworkStream stream = client.GetStream();
                while (true)
                {
                    var head = new StringBuilder();
                    while (!head.ToString().EndsWith("\r\n\r\n"))
                    {
                        int b = stream.ReadByte();
                        if (b < 0) return;
                        head.Append((char)b);
                    }
                    string request = head.ToString();
                    if (request.StartsWith("GET "))
                    {
                        Write(stream, "HTTP/1.1 200 OK\r\nContent-Type: application/x-ndjson; charset=utf-8\r\nTransfer-Encoding: chunked\r\n\r\n");
                        Chunk(stream, "{\"id\":\"a\",\"time\":1,\"event\":\"open\",\"topic\":\"m0123\"}\n");
                        lock (_listeners) _listeners.Add(client);
                        return;
                    }
                    int size = 0;
                    foreach (string line in request.Split('\n'))
                        if (line.StartsWith("Content-Length:", StringComparison.OrdinalIgnoreCase)) size = int.Parse(line.Substring(15));
                    var body = new byte[size];
                    for (int got = 0; got < size;) got += stream.Read(body, got, size - got);
                    LastPost = request;
                    lock (_listeners)
                    {
                        // In two pieces, the way a slow line would bring it.
                        string line = "{\"id\":\"b\",\"time\":2,\"expires\":3,\"event\":\"message\",\"topic\":\"m0123\",\"message\":\"" + Encoding.ASCII.GetString(body) + "\"}\n";
                        foreach (TcpClient listener in _listeners)
                        {
                            Chunk(listener.GetStream(), line.Substring(0, 30));
                            Chunk(listener.GetStream(), line.Substring(30));
                        }
                    }
                    Write(stream, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 2\r\n\r\n{}");
                }
            }

            static void Chunk(Stream stream, string text) => Write(stream, text.Length.ToString("x") + "\r\n" + text + "\r\n");

            static void Write(Stream stream, string text)
            {
                byte[] bytes = Encoding.ASCII.GetBytes(text);
                stream.Write(bytes, 0, bytes.Length);
                stream.Flush();
            }

            public void HangUp()
            {
                lock (_listeners)
                {
                    foreach (TcpClient listener in _listeners) listener.Close();
                    _listeners.Clear();
                }
            }

            public void Dispose()
            {
                _closed = true;
                _listener.Stop();
                HangUp();
            }
        }
    }
}
