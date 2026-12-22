using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using UnityEngine;
using Recoil.Shared.Loadouts;
using Recoil.Shared.Match;
using Recoil.Shared.Net;
using Debug = UnityEngine.Debug;

namespace Recoil.Server
{
    /// <summary>
    /// Lets the Host Server window (game/Tools/host-server.ps1) run a server that has no window
    /// of its own. The server keeps a small file up to date for it: the join code, who is playing
    /// and what. The window asks for a stop by making another file, and the server also stops by
    /// itself if the window is gone, so a server is never left running unseen.
    ///
    /// Command line: -code-file PATH, -stop-file PATH, -parent PROCESS_ID.
    /// </summary>
    public sealed class HostStatus : MonoBehaviour
    {
        [Serializable]
        sealed class Report
        {
            /// <summary>"starting", "ready", "stopped" or "failed".</summary>
            public string state = "starting";
            public string code = "";
            /// <summary>"anywhere" or "network": who can use the code.</summary>
            public string reach = "";
            public string problem = "";
            public int port;
            public string mode = "", map = "";
            public int bots;
            public List<string> players = new List<string>();
        }

        const float Every = 0.5f;

        readonly Report _report = new Report();
        ServerHost _host;
        string _file, _stopFile, _written = "";
        Process _parent;
        float _wait;

        /// <summary>Starts reporting on a server. <paramref name="host"/> may be null, with <paramref name="problem"/> saying why it did not start.</summary>
        public void Begin(ServerHost host, string file, string stopFile, int parent, string problem = "")
        {
            _host = host;
            _file = file;
            _stopFile = stopFile;
            if (parent > 0)
            {
                try
                {
                    _parent = Process.GetProcessById(parent);
                }
                catch (Exception)
                {
                    Debug.LogWarning("[Server] The window that started this server is already gone.");
                }
            }
            if (host == null)
            {
                _report.state = "failed";
                _report.problem = problem;
            }
            Write();
        }

        void Update()
        {
            _wait -= Time.unscaledDeltaTime;
            if (_wait > 0f) return;
            _wait = Every;

            if ((_stopFile != null && File.Exists(_stopFile)) || ParentGone())
            {
                Debug.Log("[Server] Asked to stop.");
                _host?.End();
                _report.state = "stopped";
                _report.players.Clear();
                Write();
                Application.Quit();
                enabled = false;
                return;
            }
            if (_host == null || !_host.Running) return;

            _report.port = _host.Port;
            _report.code = _host.Door != null && _host.Door.Code != null ? _host.Door.Code : "";
            _report.reach = _host.Door == null || _host.Door.Reach == HostReach.SameNetwork ? "network" : "anywhere";
            _report.state = _host.Door == null || _host.Door.Reach != HostReach.Asking ? "ready" : "starting";
            _report.mode = MatchSettings.Title(_host.Server.Settings.mode);
            _report.map = _host.Server.Arena.DisplayName;
            _report.players.Clear();
            _report.bots = 0;
            foreach (ServerPlayer player in _host.Server.Players)
            {
                if (player == null) continue;
                if (player.IsBot) _report.bots++;
                else _report.players.Add(string.IsNullOrEmpty(player.Name) ? "Somebody joining" : player.Name);
            }
            Write();
        }

        bool ParentGone()
        {
            try
            {
                return _parent != null && _parent.HasExited;
            }
            catch (Exception)
            {
                return false;
            }
        }

        void Write()
        {
            if (string.IsNullOrEmpty(_file)) return;
            string text = JsonUtility.ToJson(_report);
            if (text == _written) return;
            try
            {
                // Written beside it first, so the window never reads half a report.
                string fresh = _file + ".new";
                File.WriteAllText(fresh, text);
                if (File.Exists(_file)) File.Delete(_file);
                File.Move(fresh, _file);
                _written = text;
            }
            catch (Exception)
            {
                // The window is reading it this very moment: next time.
            }
        }

        void OnDestroy()
        {
            _parent?.Dispose();
        }
    }
}
