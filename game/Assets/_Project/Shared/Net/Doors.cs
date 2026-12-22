using System;
using System.Collections.Generic;
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Threading.Tasks;

namespace Recoil.Shared.Net
{
    // How two computers behind two home routers come to talk, with nobody opening a port.
    //
    // A router lets a packet in only if it looks like the answer to one that went out. So both
    // sides send first: the host to whoever is joining, whoever is joining to the host. The
    // first packets each way are lost at the other's router, but they open the way for the ones
    // after them. For that each has to know the other's address as seen from outside. The host's
    // is in the join code; the other's is passed to the host as a sealed note through a public
    // meeting point. The game's own packets then go straight from one to the other.
    //
    // Both doors are wrapped around the game's socket, because it is that socket's way through
    // the router that has to be opened. Neither the server nor the client knows they are there.

    /// <summary>The small packets the two doors send each other. None can be taken for one of the game's.</summary>
    static class DoorPacket
    {
        /// <summary>From somebody joining: may I come in? Also shouted across their own network.</summary>
        public const byte Knock = 1;
        /// <summary>From the host, to a place somebody said they would be: try here.</summary>
        public const byte Here = 2;
        /// <summary>From the host, answering a knock: packets get through in both directions.</summary>
        public const byte Welcome = 3;

        // The game's packets begin with a PacketType (1 to 7), and STUN's with 0 or 1.
        const byte First = 0xF5, Second = (byte)'R', Third = (byte)'D';
        public const int Size = 12;

        public static void Write(byte[] packet, byte kind, ulong tag)
        {
            packet[0] = First;
            packet[1] = Second;
            packet[2] = Third;
            packet[3] = kind;
            for (int i = 0; i < 8; i++) packet[4 + i] = (byte)(tag >> (8 * i));
        }

        public static bool TryRead(byte[] packet, int length, out byte kind, out ulong tag)
        {
            kind = 0;
            tag = 0;
            if (length < 4 || packet[0] != First || packet[1] != Second || packet[2] != Third) return false;
            if (length != Size) return true;                   // one of ours, but nothing in it
            kind = packet[3];
            for (int i = 0; i < 8; i++) tag |= (ulong)packet[4 + i] << (8 * i);
            return true;
        }
    }

    /// <summary>Asks the public servers what our address is from outside, through the game's own socket, and goes on asking so the router keeps the way open.</summary>
    sealed class OutsideAddress
    {
        const double AskEvery = 0.5, KeepEvery = 20, LookUpEvery = 5;

        readonly INetSocket _socket;
        readonly string[] _names;
        readonly List<NetAddress> _servers = new List<NetAddress>();
        readonly List<Task<NetAddress>> _lookups = new List<Task<NetAddress>>();
        readonly byte[] _id = new byte[12], _packet = new byte[Stun.QuestionSize];
        double _next = double.MinValue, _nextLookUp = double.MaxValue;
        int _turn;

        /// <summary>Invalid until somebody has answered.</summary>
        public NetAddress Address { get; private set; }

        public OutsideAddress(INetSocket socket, string[] servers)
        {
            _socket = socket;
            _names = servers;
            using (var random = RandomNumberGenerator.Create()) random.GetBytes(_id);
            LookUp();
        }

        void LookUp()
        {
            // Looking a name up can take a while, and nothing here may wait.
            foreach (string server in _names)
                _lookups.Add(Task.Run(() => NetAddress.TryParse(server, 3478, out NetAddress found) ? found : default));
        }

        public void Update(double now)
        {
            for (int i = _lookups.Count - 1; i >= 0; i--)
            {
                if (!_lookups[i].IsCompleted) continue;
                if (_lookups[i].Status == TaskStatus.RanToCompletion && _lookups[i].Result.IsValid) _servers.Add(_lookups[i].Result);
                _lookups.RemoveAt(i);
                _next = double.MinValue;
                _nextLookUp = now + LookUpEvery;
            }
            // Without the internet no name is found: it may come back.
            if (_servers.Count == 0 && _lookups.Count == 0 && _names.Length > 0 && now >= _nextLookUp) LookUp();
            if (_servers.Count == 0 || now < _next) return;
            _next = now + (Address.IsValid ? KeepEvery : AskEvery);
            // Everybody at first, for whoever is quickest; then in turn.
            for (int i = 0; i < (Address.IsValid ? 1 : _servers.Count); i++)
                _socket.Send(_servers[_turn++ % _servers.Count], _packet, Stun.WriteQuestion(_packet, _id));
        }

        public bool Take(byte[] packet, int length)
        {
            if (!Stun.IsAnswer(packet, length, _id, out NetAddress mine)) return false;
            if (mine.IsValid) Address = mine;
            return true;
        }
    }

    public enum HostReach
    {
        /// <summary>Still finding out: there is no code yet.</summary>
        Asking,
        /// <summary>Friends can join from anywhere.</summary>
        Anywhere,
        /// <summary>No way to the internet was found: only computers on the same network can join.</summary>
        SameNetwork,
    }

    /// <summary>
    /// The host's side. Wrap it around the server's socket: it finds the code to give out, and
    /// lets in everyone who has it.
    /// </summary>
    public sealed class HostDoor : INetSocket
    {
        /// <summary>With no answer from outside for this long, the code is for this network only.</summary>
        const double GiveUpAsking = 5;
        /// <summary>How long, and how often, packets are sent to where somebody says they are.</summary>
        const double BeckonFor = 12, BeckonEvery = 0.2;
        const int MostCallers = 24;

        struct Caller
        {
            public NetAddress Outside, Inside;
            public double Until;
        }

        readonly INetSocket _inner;
        readonly NetAddress _inside;
        readonly IMeetingPoint _meeting;
        readonly Func<double> _clock;
        readonly OutsideAddress _outside;
        readonly List<Caller> _callers = new List<Caller>();
        // Every code given out since the start: normally one, two if the internet came late.
        readonly List<string> _codes = new List<string>();
        readonly List<NetAddress> _promised = new List<NetAddress>();
        readonly List<ulong> _tags = new List<ulong>();
        readonly byte[] _packet = new byte[DoorPacket.Size];
        readonly double _began;
        double _nextBeckon;

        public NetAddress LocalAddress => _inner.LocalAddress;
        /// <summary>What friends type to join. Null while <see cref="Reach"/> is <see cref="HostReach.Asking"/>.</summary>
        public string Code { get; private set; }
        public HostReach Reach { get; private set; }
        /// <summary>Whether somebody whose router and ours both keep strangers out could still be let in.</summary>
        public bool MeetingPointWorks => _meeting != null && _meeting.Listening;

        /// <param name="inside">This computer on its own network, and the server's port.</param>
        /// <param name="meeting">Where to look for notes. Disposed with this. Null to do without.</param>
        /// <param name="clock">The current time in seconds.</param>
        /// <param name="servers">Whom to ask for our address: <see cref="Stun.PublicServers"/>.</param>
        public HostDoor(INetSocket inner, NetAddress inside, IMeetingPoint meeting, Func<double> clock, params string[] servers)
        {
            _inner = inner;
            _inside = inside;
            _meeting = meeting;
            _clock = clock;
            _outside = new OutsideAddress(inner, servers);
            _began = clock();
        }

        public bool Receive(byte[] buffer, out int length, out NetAddress from)
        {
            Tend(_clock());
            while (_inner.Receive(buffer, out length, out from))
            {
                if (_outside.Take(buffer, length)) continue;
                if (!DoorPacket.TryRead(buffer, length, out byte kind, out ulong tag)) return true;
                if (kind != DoorPacket.Knock || !_tags.Contains(tag)) continue;
                DoorPacket.Write(_packet, DoorPacket.Welcome, tag);
                _inner.Send(from, _packet, DoorPacket.Size);
            }
            return false;
        }

        void Tend(double now)
        {
            _outside.Update(now);
            if (Reach != HostReach.Anywhere && _outside.Address.IsValid) GiveOut(_outside.Address, HostReach.Anywhere);
            else if (Reach == HostReach.Asking && now - _began > GiveUpAsking) GiveOut(_inside, HostReach.SameNetwork);

            while (_meeting != null && _meeting.TryTake(out string note))
            {
                for (int i = 0; i < _codes.Count; i++)
                {
                    if (!SealedNote.TryRead(note, _codes[i], out NetAddress outside, out NetAddress inside)) continue;
                    // The router has started afresh, or been given another address, since the code was
                    // made. Their router will only let us in once they have tried us where we are now.
                    if (_outside.Address != _promised[i]) _meeting.Post(JoinCode.Topic(_codes[i], toGuest: true), SealedNote.Write(_codes[i], _outside.Address, _inside));
                    if (_callers.Count >= MostCallers) _callers.RemoveAt(0);
                    _callers.RemoveAll(c => c.Outside == outside && c.Inside == inside);
                    _callers.Add(new Caller { Outside = outside, Inside = inside, Until = now + BeckonFor });
                    _nextBeckon = now;
                    break;
                }
            }

            if (_callers.Count == 0 || now < _nextBeckon) return;
            _nextBeckon = now + BeckonEvery;
            _callers.RemoveAll(c => now > c.Until);
            foreach (Caller caller in _callers)
            {
                foreach (ulong tag in _tags)
                {
                    DoorPacket.Write(_packet, DoorPacket.Here, tag);
                    if (caller.Outside.IsValid) _inner.Send(caller.Outside, _packet, DoorPacket.Size);
                    if (caller.Inside.IsValid) _inner.Send(caller.Inside, _packet, DoorPacket.Size);
                }
            }
        }

        void GiveOut(NetAddress address, HostReach reach)
        {
            Reach = reach;
            if (!address.IsValid || address.Host == 0) return;
            Code = JoinCode.Make(address);
            _codes.Add(Code);
            _promised.Add(address);
            _tags.Add(JoinCode.Tag(Code));
            // Only with the internet is there anybody to leave us a note.
            if (reach == HostReach.Anywhere) _meeting?.Listen(JoinCode.Topic(Code));
        }

        public void Send(NetAddress to, byte[] data, int length) => _inner.Send(to, data, length);

        public void Dispose()
        {
            _meeting?.Dispose();
            _inner.Dispose();
        }
    }

    /// <summary>
    /// The side of whoever is joining. Wrap it around the client's socket and connect to the
    /// address in the code: it tries every way there is to that host at once (straight, across
    /// this network, and through both routers), and sends the game's packets by whichever is
    /// first to work. To the client it always looks as if the host is at that address.
    /// </summary>
    public sealed class GuestDoor : INetSocket
    {
        /// <summary>How long it is worth trying for: the client's patience, in seconds.</summary>
        public const float Patience = 16f;

        const double KnockEvery = 0.25;
        /// <summary>When to leave the host a note: the first as soon as we know what to say, the others in case it was missed.</summary>
        static readonly double[] NoteTimes = { 0, 4, 9 };
        const double LongestWaitForAddress = 2;
        const uint Everyone = 0xFFFFFFFFu, ThisComputer = 0x7F000001u;
        /// <summary>The ports a host tries, beginning with <see cref="NetProtocol.DefaultPort"/>.</summary>
        public const int HostPorts = 3;

        readonly INetSocket _inner;
        readonly NetAddress _target, _inside;
        readonly string _code;
        readonly ulong _tag;
        readonly IMeetingPoint _meeting;
        readonly Func<double> _clock;
        readonly OutsideAddress _outside;
        readonly List<NetAddress> _places = new List<NetAddress>();
        readonly byte[] _packet = new byte[DoorPacket.Size];
        readonly double _began;
        NetAddress _way;
        double _nextKnock, _notesFrom = -1;
        int _notes;

        public NetAddress LocalAddress => _inner.LocalAddress;
        /// <summary>Whether a way has been found.</summary>
        public bool Open => _way.IsValid;
        /// <summary>Which it was. Invalid until then.</summary>
        public NetAddress Way => _way;

        /// <param name="target">The address in the code.</param>
        /// <param name="inside">This computer on its own network, and the port of <paramref name="inner"/>.</param>
        /// <param name="meeting">Where to leave the note. Disposed with this. Null to do without.</param>
        public GuestDoor(INetSocket inner, NetAddress target, string code, NetAddress inside, IMeetingPoint meeting, Func<double> clock, params string[] servers)
        {
            _inner = inner;
            _target = target;
            _code = code;
            _tag = JoinCode.Tag(code);
            _inside = inside;
            _meeting = meeting;
            _clock = clock;
            _outside = new OutsideAddress(inner, servers);
            _began = clock();
            _meeting?.Listen(JoinCode.Topic(code, toGuest: true));

            _places.Add(target);
            for (int port = NetProtocol.DefaultPort; port < NetProtocol.DefaultPort + HostPorts; port++)
            {
                _places.Add(new NetAddress(Everyone, port));
                _places.Add(new NetAddress(ThisComputer, port));
            }
            if (target.Port < NetProtocol.DefaultPort || target.Port >= NetProtocol.DefaultPort + HostPorts)
            {
                _places.Add(new NetAddress(Everyone, target.Port));
                _places.Add(new NetAddress(ThisComputer, target.Port));
            }
        }

        public bool Receive(byte[] buffer, out int length, out NetAddress from)
        {
            if (!Open) Try(_clock());
            while (_inner.Receive(buffer, out length, out from))
            {
                if (_outside.Take(buffer, length)) continue;
                if (DoorPacket.TryRead(buffer, length, out byte kind, out ulong tag))
                {
                    if (Open || tag != _tag) continue;
                    if (kind == DoorPacket.Welcome) _way = from;
                    else if (kind == DoorPacket.Here)
                    {
                        // They can reach us from there. Whether we can reach them, a knock will tell.
                        AddPlace(from);
                        DoorPacket.Write(_packet, DoorPacket.Knock, _tag);
                        _inner.Send(from, _packet, DoorPacket.Size);
                    }
                    continue;
                }
                if (Open && from == _way) from = _target;
                return true;
            }
            return false;
        }

        void Try(double now)
        {
            _outside.Update(now);
            if (now >= _nextKnock)
            {
                _nextKnock = now + KnockEvery;
                DoorPacket.Write(_packet, DoorPacket.Knock, _tag);
                foreach (NetAddress place in _places) _inner.Send(place, _packet, DoorPacket.Size);
            }

            while (_meeting != null && _meeting.TryTake(out string reply))
            {
                if (!SealedNote.TryRead(reply, _code, out NetAddress outside, out NetAddress inside)) continue;
                AddPlace(outside);
                AddPlace(inside);
            }

            if (_meeting == null || _notes >= NoteTimes.Length) return;
            if (_notesFrom < 0 && (_outside.Address.IsValid || now - _began > LongestWaitForAddress)) _notesFrom = now;
            if (_notesFrom < 0 || now - _notesFrom < NoteTimes[_notes]) return;
            _notes++;
            _meeting.Post(JoinCode.Topic(_code), SealedNote.Write(_code, _outside.Address, _inside));
        }

        void AddPlace(NetAddress place)
        {
            if (place.IsValid && !_places.Contains(place) && _places.Count < 24) _places.Add(place);
        }

        /// <summary>Why nobody answered, as far as can be told, for the player.</summary>
        public string WhatWentWrong()
        {
            if (Open) return "Your friend's server was found, but it did not let you in. Try again in a moment.";
            if (!_outside.Address.IsValid && (_meeting == null || _meeting.Failures > 0))
                return "Nobody answered, and this computer does not seem to be online. Check your internet connection and try again.";
            return "Nobody answered. Check the code with your friend, and that their server is still running.";
        }

        public void Send(NetAddress to, byte[] data, int length)
        {
            // Until there is a way there is no sense in sending: the client goes on asking until it is answered.
            if (to != _target) _inner.Send(to, data, length);
            else if (Open) _inner.Send(_way, data, length);
        }

        public void Dispose()
        {
            _meeting?.Dispose();
            _inner.Dispose();
        }
    }

    public static class LocalNetwork
    {
        /// <summary>
        /// This computer's address on its own network: the one packets to the internet leave
        /// from, so not that of a virtual machine or a VPN nobody is using. 127.0.0.1 if there
        /// is no network at all.
        /// </summary>
        public static uint Address()
        {
            try
            {
                using (var socket = new Socket(AddressFamily.InterNetwork, SocketType.Dgram, ProtocolType.Udp))
                {
                    // Nothing is sent: this only makes the system choose the way it would go.
                    socket.Connect(new IPEndPoint(new IPAddress(new byte[] { 8, 8, 8, 8 }), 53));
                    if (Of(((IPEndPoint)socket.LocalEndPoint).Address, out uint chosen)) return chosen;
                }
            }
            catch (SocketException)
            {
                // No way to the internet. There may still be a network.
            }
            try
            {
                foreach (IPAddress address in Dns.GetHostAddresses(Dns.GetHostName()))
                    if (Of(address, out uint found)) return found;
            }
            catch (SocketException)
            {
            }
            return 0x7F000001u;
        }

        static bool Of(IPAddress address, out uint host)
        {
            host = 0;
            if (address.AddressFamily != AddressFamily.InterNetwork || IPAddress.IsLoopback(address)) return false;
            byte[] b = address.GetAddressBytes();
            host = ((uint)b[0] << 24) | ((uint)b[1] << 16) | ((uint)b[2] << 8) | b[3];
            return host != 0;
        }
    }
}
