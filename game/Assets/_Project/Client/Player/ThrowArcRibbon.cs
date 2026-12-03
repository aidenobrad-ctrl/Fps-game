using UnityEngine;

namespace Recoil.Client.Player
{
    /// <summary>
    /// The throw arc's line as a strip of triangles facing the eye (<see cref="ThrowArc"/>), two
    /// vertices across it at each point of the path. Each pair is set apart by a fixed share of
    /// its own distance from the eye, so the line is exactly as thick on screen at the hand as
    /// where it lands, and at every point between; a line renderer's width curve only
    /// approximates that between a few keys. Plain geometry, so it can be checked outside Unity.
    /// </summary>
    public static class ThrowArcRibbon
    {
        /// <summary>The triangles of a strip of up to <paramref name="points"/> points: two for each stretch between them.</summary>
        public static int[] Triangles(int points)
        {
            var triangles = new int[Mathf.Max(0, points - 1) * 6];
            for (int i = 0, t = 0; i + 1 < points; i++)
            {
                int a = 2 * i, b = a + 1, c = a + 2, d = a + 3;
                triangles[t++] = a; triangles[t++] = b; triangles[t++] = c;
                triangles[t++] = b; triangles[t++] = d; triangles[t++] = c;
            }
            return triangles;
        }

        /// <param name="points">The line's points, in the world.</param>
        /// <param name="count">How many there are.</param>
        /// <param name="eye">Where it is seen from.</param>
        /// <param name="widthPerMetre">How thick it is for each metre from the eye: its thickness on screen, as an angle.</param>
        /// <param name="fadeIn">Over how many metres from its start it fades in.</param>
        /// <param name="vertices">Filled with two vertices for each point.</param>
        /// <param name="uvs">Filled to match: u along the line from 0 to 1, v across it from 0 to 1.</param>
        /// <param name="alpha">Filled to match: how strongly each vertex shows.</param>
        public static void Build(Vector3[] points, int count, Vector3 eye, float widthPerMetre, float fadeIn,
            Vector3[] vertices, Vector2[] uvs, float[] alpha)
        {
            if (count < 2) return;
            float length = 0f;
            for (int i = 1; i < count; i++) length += (points[i] - points[i - 1]).magnitude;
            if (length <= 0f) length = 1f;

            Vector3 side = Vector3.zero;
            float along = 0f;
            for (int i = 0; i < count; i++)
            {
                Vector3 p = points[i];
                if (i > 0) along += (p - points[i - 1]).magnitude;
                Vector3 tangent = points[Mathf.Min(i + 1, count - 1)] - points[Mathf.Max(i - 1, 0)];
                Vector3 toEye = eye - p;
                float distance = toEye.magnitude;

                // Across the line and across the view: the strip faces the eye, so it shows its full width.
                Vector3 across = Vector3.Cross(tangent, toEye);
                if (across.sqrMagnitude > 1e-12f)
                {
                    across = across.normalized;
                    // Kept the same way round all along, so the strip never twists to nothing where the line passes the eye's line of sight.
                    if (i > 0 && Vector3.Dot(across, side) < 0f) across = -across;
                    side = across;
                }
                else if (i == 0)
                {
                    // Seen exactly end on: any direction across the view will do.
                    side = Vector3.Cross(toEye, Mathf.Abs(toEye.y) < 0.99f * distance ? Vector3.up : Vector3.right).normalized;
                }

                float half = 0.5f * widthPerMetre * distance;
                vertices[2 * i] = p - side * half;
                vertices[2 * i + 1] = p + side * half;
                float u = along / length;
                uvs[2 * i] = new Vector2(u, 0f);
                uvs[2 * i + 1] = new Vector2(u, 1f);
                float a = fadeIn > 0f ? Mathf.Clamp01(along / fadeIn) : 1f;
                alpha[2 * i] = a;
                alpha[2 * i + 1] = a;
            }
        }
    }
}
