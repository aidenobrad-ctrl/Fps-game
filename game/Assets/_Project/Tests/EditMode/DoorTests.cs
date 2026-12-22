using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using NUnit.Framework;
using Recoil.Shared.Net;

namespace Recoil.Tests
{
    /// <summary>
    /// Whether somebody with the code gets through, for every kind of home router, on an internet
    /// that lives inside the test.
    /// </summary>
    public class DoorTests
    {
        /// <summary>What a router lets in, once something has gone out from the same port.</summary>
        public enum Lets { Anyone, SameComputer, SamePort }

        sealed class Router
        {
            public uint Outside;
            public Lets Lets = Lets.SamePort;
            /// <summary>A new outside port for every place something is sent to: the strictest kind.</summary>
            public bool PortForEach;
            public bool TurnsBack;
            int _nextPort = 40000;
            readonly Dictionary<string, int> _ports = new Dictionary<string, int>();
            readonly Dictionary<int, NetAddress> _inside = new Dictionary<int, NetAddress>();
            readonly HashSet<string> _sent = new HashSet<string>();

            public NetAddress GoOut(NetAddress from, NetAddress to)
            {
                string key = from + (PortForEach ? " to " + to : "");
                if (!_ports.TryGetValue(key, out int port))
                {
                    _ports[key] = port = _nextPort++;
                    _inside[port] = from;
                }
                _sent.Add(port + " " + to.Host);
                _sent.Add(port + " " + to);
                return new NetAddress(Outside, port);
            }

            public bool ComeIn(NetAddress from, int port, out NetAddress inside)
            {
                if (!_inside.TryGetValue(port, out inside)) return false;
                return Lets == Lets.Anyone || _sent.Contains(port + " " + (Lets == Lets.SameComputer ? from.Host.ToString() : from.ToString()));
            }

            public void Forget()
            {
                _ports.Clear();
                _inside.Clear();
                _sent.Clear();
            }
        }

        sealed class Internet
        {
            public readonly NetAddress AddressServer = new NetAddress(0x01010101u, 3478);
            public bool Up = true;
            public double Now;
            readonly List<Socket> _sockets = new List<Socket>();
            uint _nextComputer = 0xC0A80110u;

            public uint Computer() => _nextComputer++;

            public Socket Open(Router router, uint computer, int port)
            {
                var socket = new Socket { Net = this, Router = router, Address = new NetAddress(computer, port) };
                _sockets.Add(socket);
                return socket;
            }

            public sealed class Socket : INetSocket
            {
                public Internet Net;
                public Router Router;
                public NetAddress Address;
                public readonly Queue<(NetAddress From, byte[] Data)> Inbox = new Queue<(NetAddress, byte[])>();
                public int Sent;

                public NetAddress LocalAddress => Address;

                public bool Receive(byte[] buffer, out int length, out NetAddress from)
                {
                    length = 0;
                    from = default;
                    if (Inbox.Count == 0) return false;
                    (NetAddress sender, byte[] data) = Inbox.Dequeue();
                    from = sender;
                    length = data.Length;
                    Buffer.BlockCopy(data, 0, buffer, 0, length);
                    return true;
                }

                public void Send(NetAddress to, byte[] data, int length)
                {
                    Sent++;
                    Net.Carry(this, to, data.Take(length).ToArray());
                }

                public void Dispose() => Net._sockets.Remove(this);
            }

            void Carry(Socket sender, NetAddress to, byte[] data)
            {
                if (to.Host == 0x7F000001u)
                {
                    foreach (Socket s in _sockets.Where(s => s.Address.Host == sender.Address.Host && s.Address.Port == to.Port)) s.Inbox.Enqueue((new NetAddress(to.Host, sender.Address.Port), data));
                    return;
                }
                bool shout = to.Host == 0xFFFFFFFFu;
                if (shout || to.Host >> 16 == 0xC0A8u)
                {
                    foreach (Socket s in _sockets.Where(s => s.Router == sender.Router && s.Address.Port == to.Port && (shout || s.Address.Host == to.Host))) s.Inbox.Enqueue((sender.Address, data));
                    return;
                }
                if (!Up) return;
                NetAddress from = sender.Router.GoOut(sender.Address, to);
                if (to == AddressServer)
                {
                    sender.Inbox.Enqueue((to, Answer(data, from)));
                    return;
                }
                foreach (Router router in _sockets.Select(s => s.Router).Distinct().ToArray())
                {
                    if (router.Outside != to.Host || (router == sender.Router && !router.TurnsBack) || !router.ComeIn(from, to.Port, out NetAddress inside)) continue;
                    foreach (Socket s in _sockets.Where(s => s.Router == router && s.Address == inside)) s.Inbox.Enqueue((from, data));
                }
            }

            static byte[] Answer(byte[] question, NetAddress from)
            {
                var a = new byte[32];
                Buffer.BlockCopy(question, 0, a, 0, 20);
                a[0] = a[1] = 1;
                a[3] = 12;
                a[21] = 0x20;
                a[23] = 8;
                a[25] = 1;
                int port = from.Port ^ 0x2112;
                uint host = from.Host ^ 0x2112A442u;
                a[26] = (byte)(port >> 8);
                a[27] = (byte)port;
                for (int i = 0; i < 4; i++) a[28 + i] = (byte)(host >> (24 - 8 * i));
                return a;
            }
        }

        /// <summary>One board that everybody's notes go up on.</summary>
        sealed class Board
        {
            public bool Up = true;
            public int Posts;
            readonly List<Point> _points = new List<Point>();

            public IMeetingPoint Join()
            {
                var point = new Point { Board = this };
                _points.Add(point);
                return point;
            }

            sealed class Point : IMeetingPoint
            {
                public Board Board;
                string _topic;
                readonly Queue<string> _notes = new Queue<string>();

                public bool Listening => _topic != null && Board.Up;
                public int Failures { get; private set; }
                public void Listen(string topic) => _topic = topic;

                public bool TryTake(out string note)
                {
                    note = _notes.Count > 0 ? _notes.Dequeue() : null;
                    return note != null;
                }

                public void Post(string topic, string note)
                {
                    Board.Posts++;
                    if (!Board.Up)
                    {
                        Failures++;
                        return;
                    }
                    foreach (Point point in Board._points.Where(p => p._topic == topic)) point._notes.Enqueue(note);
                }

                public void Dispose() => Board._points.Remove(this);
            }
        }

        sealed class Scene
        {
            public readonly Internet Net = new Internet();
            public readonly Board Board = new Board();
            public Internet.Socket HostSocket;
            public HostDoor Host;
            public GuestDoor Guest;
            public NetAddress Target;
            readonly byte[] _buffer = new byte[2048];
            public readonly List<string> HostHeard = new List<string>(), GuestHeard = new List<string>();
            /// <summary>Where the server has to send its answers.</summary>
            public NetAddress GuestAsSeen;

            public void OpenHost(Router router, uint computer, int port = 7777)
            {
                HostSocket = Net.Open(router, computer, port);
                Host = new HostDoor(HostSocket, HostSocket.Address, Board.Join(), () => Net.Now, Net.AddressServer.ToString());
                // Names are looked up on another thread, in real time.
                for (int i = 0; i < 200 && Host.Reach == HostReach.Asking && Net.Up; i++)
                {
                    Step();
                    Thread.Sleep(2);
                }
                if (Net.Up) return;
                Thread.Sleep(50);
                Step();
                Run(6);
            }

            public void OpenGuest(Router router, uint computer, string typed = null)
            {
                Assert.That(JoinCode.TryRead(typed ?? Host.Code, out Target, out string code));
                Internet.Socket socket = Net.Open(router, computer, 50123);
                Guest = new GuestDoor(socket, Target, code, socket.Address, Board.Join(), () => Net.Now, Net.AddressServer.ToString());
                for (int i = 0; i < 20; i++)
                {
                    Step();
                    Thread.Sleep(2);
                }
            }

            public void Run(double seconds)
            {
                for (double end = Net.Now + seconds; Net.Now < end;) Step();
            }

            public void Step()
            {
                Net.Now += 1 / 60.0;
                while (Host != null && Host.Receive(_buffer, out int length, out NetAddress from))
                {
                    HostHeard.Add(length + ":" + _buffer[0]);
                    GuestAsSeen = from;
                }
                while (Guest != null && Guest.Receive(_buffer, out int length, out NetAddress from))
                {
                    Assert.That(from, Is.EqualTo(Target), "the client is told its packets come from where it sent its own");
                    GuestHeard.Add(length + ":" + _buffer[0]);
                }
            }

            /// <summary>Whether a packet of the game's gets there, and another back.</summary>
            public bool Talks()
            {
                HostHeard.Clear();
                GuestHeard.Clear();
                Guest.Send(Target, new byte[] { 1, 2, 3 }, 3);
                Step();
                if (!HostHeard.SequenceEqual(new[] { "3:1" })) return false;
                Host.Send(GuestAsSeen, new byte[] { 6, 7 }, 2);
                Step();
                return GuestHeard.SequenceEqual(new[] { "2:6" });
            }
        }

        static Router Home(uint outside, Lets lets, bool portForEach = false, bool turnsBack = false) =>
            new Router { Outside = outside, Lets = lets, PortForEach = portForEach, TurnsBack = turnsBack };

        [Test]
        public void TwoHomes_WithAnyOrdinaryRouters([Values] Lets host, [Values] Lets guest)
        {
            var scene = new Scene();
            scene.OpenHost(Home(0x50000001u, host), scene.Net.Computer());
            Assert.That(scene.Host.Reach, Is.EqualTo(HostReach.Anywhere));
            Assert.That(scene.Host.MeetingPointWorks);
            scene.Run(300);
            scene.OpenGuest(Home(0x60000001u, guest), scene.Net.Computer());
            scene.Run(2);
            Assert.That(scene.Guest.Open);
            Assert.That(scene.Talks());
            Assert.That(scene.Board.Posts, Is.LessThanOrEqualTo(1), "one note is enough");
        }

        [Test]
        public void AStrictRouterOnOneSide_StillGetsThroughAnEasierOne()
        {
            var scene = new Scene();
            scene.OpenHost(Home(0x50000001u, Lets.SameComputer), scene.Net.Computer());
            scene.OpenGuest(Home(0x60000001u, Lets.SamePort, portForEach: true), scene.Net.Computer());
            scene.Run(3);
            Assert.That(scene.Talks(), "a strict guest");

            scene = new Scene();
            scene.OpenHost(Home(0x50000001u, Lets.SamePort, portForEach: true), scene.Net.Computer());
            scene.OpenGuest(Home(0x60000001u, Lets.SameComputer), scene.Net.Computer());
            scene.Run(3);
            Assert.That(scene.Talks(), "a strict host");
        }

        [Test]
        public void WithTheMeetingPointDown_AnOpenRouterStillLetsPeopleIn()
        {
            var scene = new Scene();
            scene.Board.Up = false;
            scene.OpenHost(Home(0x50000001u, Lets.Anyone), scene.Net.Computer());
            scene.OpenGuest(Home(0x60000001u, Lets.SamePort), scene.Net.Computer());
            scene.Run(2);
            Assert.That(scene.Talks());
        }

        [Test]
        public void WhenNobodyAnswers_ItSaysWhatToCheck()
        {
            var scene = new Scene();
            scene.OpenHost(Home(0x50000001u, Lets.SamePort), scene.Net.Computer());
            string code = scene.Host.Code;
            scene.Host.Dispose();
            scene.Host = null;
            scene.OpenGuest(Home(0x60000001u, Lets.SamePort), scene.Net.Computer(), code);
            scene.Run(GuestDoor.Patience);
            Assert.That(scene.Guest.Open, Is.False);
            Assert.That(scene.Board.Posts, Is.EqualTo(3));
            Assert.That(scene.Guest.WhatWentWrong(), Does.Contain("Check the code"));

            scene = new Scene();
            scene.Net.Up = scene.Board.Up = false;
            scene.OpenGuest(Home(0x60000001u, Lets.SamePort), scene.Net.Computer(), code);
            scene.Run(GuestDoor.Patience);
            Assert.That(scene.Guest.WhatWentWrong(), Does.Contain("online"));
        }

        [Test]
        public void TheSameHome_AndTheSameComputer([Values] bool internet)
        {
            // With the internet, the code is for the outside of a router that will not turn packets back in.
            var scene = new Scene();
            scene.Net.Up = scene.Board.Up = internet;
            Router home = Home(0x50000001u, Lets.SamePort);
            uint computer = scene.Net.Computer();
            scene.OpenHost(home, computer);
            Assert.That(scene.Host.Reach, Is.EqualTo(internet ? HostReach.Anywhere : HostReach.SameNetwork));
            scene.OpenGuest(home, scene.Net.Computer());
            scene.Run(1);
            Assert.That(scene.Talks(), "another computer at home");

            scene.OpenGuest(home, computer);
            scene.Run(1);
            Assert.That(scene.Talks(), "the same computer");
        }

        [Test]
        public void OnceTheInternetIsBack_TheCodeIsForEverybody_AndTheOldOneStillWorks()
        {
            var scene = new Scene();
            scene.Net.Up = false;
            Router home = Home(0x50000001u, Lets.SamePort);
            scene.OpenHost(home, scene.Net.Computer());
            string first = scene.Host.Code;
            scene.Net.Up = true;
            scene.Run(2);
            Assert.That(scene.Host.Reach, Is.EqualTo(HostReach.Anywhere));
            Assert.That(scene.Host.Code, Is.Not.EqualTo(first));
            scene.OpenGuest(Home(0x60000001u, Lets.SamePort), scene.Net.Computer());
            scene.Run(2);
            Assert.That(scene.Talks(), "from outside");
            scene.OpenGuest(home, scene.Net.Computer(), first);
            scene.Run(1);
            Assert.That(scene.Talks(), "from home, with the first code");
        }

        [Test]
        public void WhenTheHostsRouterStartsAfresh_TheCodeGoesOnWorking()
        {
            var scene = new Scene();
            Router router = Home(0x50000001u, Lets.SamePort);
            scene.OpenHost(router, scene.Net.Computer());
            string code = scene.Host.Code;
            // Every way out is forgotten, and the next one has another port than the code says.
            router.Forget();
            scene.Run(25);
            Assert.That(scene.Host.Code, Is.EqualTo(code));
            scene.OpenGuest(Home(0x60000001u, Lets.SamePort), scene.Net.Computer());
            scene.Run(2);
            Assert.That(scene.Talks());
        }

        [Test]
        public void SomebodyWithoutTheCode_IsNotAnswered()
        {
            var scene = new Scene();
            scene.OpenHost(Home(0x50000001u, Lets.Anyone), scene.Net.Computer());
            int before = scene.HostSocket.Sent;
            Internet.Socket stranger = scene.Net.Open(scene.HostSocket.Router, scene.Net.Computer(), 50001);
            var knock = new byte[] { 0xF5, (byte)'R', (byte)'D', 1, 9, 9, 9, 9, 9, 9, 9, 9 };
            for (int length = 3; length <= knock.Length; length++) stranger.Send(scene.HostSocket.Address, knock, length);
            scene.Step();
            Assert.That(scene.HostSocket.Sent, Is.EqualTo(before));
            // Three bytes are too few to be a door's packet: they go to the server, which knows what to do with nonsense.
            Assert.That(scene.HostHeard, Is.EqualTo(new[] { "3:245" }));
        }
    }
}
