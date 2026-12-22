using System;
using System.Collections.Generic;
using System.IO;
using System.Net.Http;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace Recoil.Shared.Net
{
    /// <summary>
    /// Somewhere two computers that cannot reach each other yet can both reach: one waits for
    /// notes there, the other leaves one. Only somebody with the join code knows where to look
    /// or can read what is there (see <see cref="JoinCode.Topic"/> and <see cref="SealedNote"/>).
    /// </summary>
    public interface IMeetingPoint : IDisposable
    {
        /// <summary>Starts waiting for notes. <see cref="TryTake"/> hands them over.</summary>
        void Listen(string topic);
        /// <summary>Whether it is there and listening, as far as is known.</summary>
        bool Listening { get; }
        bool TryTake(out string note);
        /// <summary>Leaves a note, without waiting for it to get there.</summary>
        void Post(string topic, string note);
        /// <summary>How many notes could not be left.</summary>
        int Failures { get; }
    }

    /// <summary>
    /// A meeting point on ntfy (https://ntfy.sh), a free public service for passing on short
    /// messages. A host keeps one connection open to it; somebody joining sends it one to three
    /// notes of 48 letters. No game traffic goes near it, notes are passed on without being
    /// stored, and it can be a server of one's own instead: any ntfy server will do.
    /// </summary>
    public sealed class NtfyMeetingPoint : IMeetingPoint
    {
        public const string PublicServer = "https://ntfy.sh";
        /// <summary>It says something every 45 seconds. Longer than this without a word means the line is dead.</summary>
        const double QuietSeconds = 100;
        const int MostWaiting = 64, LongestLine = 8192;

        readonly string _server;
        readonly HttpClient _http;
        readonly CancellationTokenSource _closed = new CancellationTokenSource();
        readonly Queue<string> _notes = new Queue<string>();
        volatile bool _listening;
        int _failures;

        public bool Listening => _listening;
        public int Failures => Volatile.Read(ref _failures);

        public NtfyMeetingPoint(string server = null)
        {
            _server = (string.IsNullOrEmpty(server) ? PublicServer : server).TrimEnd('/');
            _http = new HttpClient { Timeout = Timeout.InfiniteTimeSpan };
        }

        public bool TryTake(out string note)
        {
            lock (_notes)
            {
                note = _notes.Count > 0 ? _notes.Dequeue() : null;
                return note != null;
            }
        }

        public void Listen(string topic) => Task.Run(() => ListenAsync(topic, _closed.Token));

        async Task ListenAsync(string topic, CancellationToken closed)
        {
            double wait = 2;
            while (!closed.IsCancellationRequested)
            {
                try
                {
                    using (CancellationTokenSource quiet = CancellationTokenSource.CreateLinkedTokenSource(closed))
                    using (quiet.Token.Register(() => _listening = false))
                    {
                        quiet.CancelAfter(TimeSpan.FromSeconds(QuietSeconds));
                        using (HttpResponseMessage response = await _http.GetAsync(_server + "/" + topic + "/json", HttpCompletionOption.ResponseHeadersRead, quiet.Token).ConfigureAwait(false))
                        {
                            response.EnsureSuccessStatusCode();
                            using (Stream stream = await response.Content.ReadAsStreamAsync().ConfigureAwait(false))
                            // Closing the stream is what ends a read that is waiting for the next line.
                            using (quiet.Token.Register(stream.Dispose))
                            {
                                var line = new StringBuilder();
                                var buffer = new byte[1024];
                                while (true)
                                {
                                    int read = await stream.ReadAsync(buffer, 0, buffer.Length, quiet.Token).ConfigureAwait(false);
                                    if (read <= 0) break;
                                    quiet.CancelAfter(TimeSpan.FromSeconds(QuietSeconds));
                                    for (int i = 0; i < read; i++)
                                    {
                                        if (buffer[i] != '\n')
                                        {
                                            if (line.Length < LongestLine) line.Append((char)buffer[i]);
                                            continue;
                                        }
                                        Hear(line.ToString());
                                        line.Clear();
                                    }
                                    wait = 2;
                                }
                            }
                        }
                    }
                }
                catch (Exception)
                {
                    // No network, a server having a bad day, or nothing said for too long: try again in a while.
                }
                _listening = false;
                try
                {
                    await Task.Delay(TimeSpan.FromSeconds(wait), closed).ConfigureAwait(false);
                }
                catch (OperationCanceledException)
                {
                    return;
                }
                wait = Math.Min(wait * 2, 60);
            }
        }

        /// <summary>One line of what the server says: that it is listening, that it is still there, or a note.</summary>
        void Hear(string line)
        {
            string what = JsonText(line, "event");
            if (what == "open" || what == "keepalive") _listening = true;
            if (what != "message") return;
            string note = JsonText(line, "message");
            if (string.IsNullOrEmpty(note)) return;
            lock (_notes)
            {
                if (_notes.Count < MostWaiting) _notes.Enqueue(note);
            }
        }

        public void Post(string topic, string note) => Task.Run(async () =>
        {
            try
            {
                using (CancellationTokenSource late = CancellationTokenSource.CreateLinkedTokenSource(_closed.Token))
                using (var request = new HttpRequestMessage(HttpMethod.Post, _server + "/" + topic) { Content = new StringContent(note, Encoding.ASCII, "text/plain") })
                {
                    late.CancelAfter(TimeSpan.FromSeconds(10));
                    // Pass it on to whoever is listening, keep no copy, and send it to no phone.
                    request.Headers.Add("Cache", "no");
                    request.Headers.Add("Firebase", "no");
                    using (HttpResponseMessage response = await _http.SendAsync(request, late.Token).ConfigureAwait(false)) response.EnsureSuccessStatusCode();
                }
            }
            catch (Exception)
            {
                Interlocked.Increment(ref _failures);
            }
        });

        /// <summary>
        /// The text of one field of a one-line JSON object. Notes are plain letters, so a value
        /// with anything escaped in it is not one of ours. (Unity's own JSON reader only works on
        /// the main thread's say-so, and this is all that is needed.)
        /// </summary>
        static string JsonText(string line, string field)
        {
            string name = "\"" + field + "\"";
            for (int at = line.IndexOf(name, StringComparison.Ordinal); at >= 0; at = line.IndexOf(name, at + 1, StringComparison.Ordinal))
            {
                int k = at + name.Length;
                while (k < line.Length && line[k] == ' ') k++;
                if (k >= line.Length || line[k] != ':') continue;
                k++;
                while (k < line.Length && line[k] == ' ') k++;
                if (k >= line.Length || line[k] != '"') continue;
                int end = line.IndexOf('"', k + 1);
                if (end < 0) return null;
                string text = line.Substring(k + 1, end - k - 1);
                return text.IndexOf('\\') >= 0 ? null : text;
            }
            return null;
        }

        public void Dispose()
        {
            if (_closed.IsCancellationRequested) return;
            _closed.Cancel();
            _http.Dispose();
        }
    }
}
