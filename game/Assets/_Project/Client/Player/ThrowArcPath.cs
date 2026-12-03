using UnityEngine;

namespace Recoil.Client.Player
{
    /// <summary>
    /// Lays a predicted throw out for drawing (<see cref="ThrowArc"/>): from the point a set
    /// distance from the eye, so it never starts in the player's face, to where it ends, in
    /// evenly spaced points, so a line's texture and its width fall evenly along it.
    ///
    /// The throw starts at the eye, so a throw straight ahead is seen end on, a single stroke
    /// up the middle of the screen. So the drawn line can start from the hand instead: moved
    /// by an offset at its start that eases away to nothing along its first stretch, so it
    /// sweeps up from the hand into the true path and ends exactly where the throw does.
    /// Plain geometry, so it can be checked outside Unity.
    /// </summary>
    public static class ThrowArcPath
    {
        /// <param name="path">The predicted positions, tick by tick (<c>ProjectileSystem.Predict</c>).</param>
        /// <param name="count">How many of them there are.</param>
        /// <param name="end">Where it ends; it takes the place of the last position.</param>
        /// <param name="skip">How far from <paramref name="eye"/> the drawn path starts.</param>
        /// <param name="spacing">The gap wanted between points; wider if <paramref name="into"/> runs out.</param>
        /// <param name="into">Filled from the start with the points.</param>
        /// <param name="length">The length of the drawn path.</param>
        /// <param name="fromHand">How far the start of the line is moved (towards the hand).</param>
        /// <param name="easeOver">Along how much of the line that eases away (never more than all of it).</param>
        /// <returns>How many points were filled; 0 if there is nothing worth drawing.</returns>
        public static int Even(Vector3[] path, int count, Vector3 end, Vector3 eye, float skip, float spacing,
            Vector3[] into, out float length, Vector3 fromHand = default, float easeOver = 0f)
        {
            int filled = Lay(path, count, end, eye, skip, spacing, into, out length);
            Ease(into, filled, length, fromHand, easeOver);
            return filled;
        }

        /// <summary>
        /// Moves the start of an evenly laid out line by <paramref name="offset"/>, easing to
        /// nothing over its first <paramref name="over"/> metres (never more than all of it),
        /// so it starts somewhere else (the hand) and still ends exactly where it did.
        /// </summary>
        public static void Ease(Vector3[] points, int count, float length, Vector3 offset, float over)
        {
            if (count < 2 || offset.sqrMagnitude <= 0f || over <= 0f) return;
            over = Mathf.Min(over, length);
            float step = length / (count - 1);
            for (int i = 0; i < count; i++)
            {
                float t = Mathf.Clamp01(i * step / over);
                points[i] += offset * (1f - t * t * (3f - 2f * t));
            }
        }

        static int Lay(Vector3[] path, int count, Vector3 end, Vector3 eye, float skip, float spacing,
            Vector3[] into, out float length)
        {
            length = 0f;
            if (count < 2 || into.Length < 2) return 0;

            // The first point at least skip from the eye, and where the path crosses that distance.
            int first = 0;
            while (first < count && (At(path, count, end, first) - eye).sqrMagnitude < skip * skip) first++;
            if (first >= count) return 0;
            Vector3 start = At(path, count, end, first);
            if (first > 0)
            {
                Vector3 before = At(path, count, end, first - 1);
                float near = (before - eye).magnitude, far = (start - eye).magnitude;
                start = far > near ? Vector3.Lerp(before, start, Mathf.Clamp01((skip - near) / (far - near))) : start;
            }

            length = (At(path, count, end, first) - start).magnitude;
            for (int i = first + 1; i < count; i++) length += (At(path, count, end, i) - At(path, count, end, i - 1)).magnitude;
            if (length < 0.05f)
            {
                length = 0f;
                return 0;
            }

            int points = Mathf.Clamp(Mathf.CeilToInt(length / Mathf.Max(spacing, 0.001f)) + 1, 2, into.Length);
            float step = length / (points - 1);

            // Walk the path, putting down a point every step.
            into[0] = start;
            int filled = 1;
            Vector3 from = start;
            int next = first;
            float travelled = 0f, wanted = step;
            while (filled < points - 1 && next < count)
            {
                Vector3 to = At(path, count, end, next);
                float segment = (to - from).magnitude;
                if (travelled + segment >= wanted && segment > 0f)
                {
                    from = Vector3.Lerp(from, to, (wanted - travelled) / segment);
                    into[filled++] = from;
                    travelled = wanted;
                    wanted += step;
                    continue;
                }
                travelled += segment;
                from = to;
                next++;
            }
            into[filled++] = end;
            return filled;
        }

        static Vector3 At(Vector3[] path, int count, Vector3 end, int i) => i == count - 1 ? end : path[i];
    }
}
