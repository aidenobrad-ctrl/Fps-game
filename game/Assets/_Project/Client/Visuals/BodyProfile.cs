using System.Collections.Generic;
using UnityEngine;

namespace Recoil.Client.Visuals
{
    /// <summary>
    /// How far a body sticks out in front, height by height, for the part of it one bone moves:
    /// the front-most point of that part in its rest pose, in each <see cref="Band"/> from its
    /// lowest point to its highest, counting only what is within <see cref="HalfWidth"/> of the
    /// middle. Measured from the model file as it loads, so it fits whatever the model is
    /// (chest, vest, pouches and all). The player's own body uses it to keep the camera out of
    /// its chest (see <c>LocalBodyView</c>).
    /// </summary>
    public sealed class BodyProfile
    {
        public const float Band = 0.02f;
        /// <summary>Only what is this near the middle, left to right, counts: it is where the camera is.</summary>
        public const float HalfWidth = 0.16f;

        readonly float _bottom;
        // The front-most z in each band; negative infinity where there is nothing.
        readonly float[] _front;

        BodyProfile(float bottom, float[] front)
        {
            _bottom = bottom;
            _front = front;
        }

        public float Bottom => _bottom;
        public float Top => _bottom + _front.Length * Band;

        /// <summary>The front-most point of the part between two heights, or negative infinity if none of it is.</summary>
        public float FrontBetween(float low, float high)
        {
            int first = Mathf.Max(0, Mathf.FloorToInt((low - _bottom) / Band));
            int last = Mathf.Min(_front.Length - 1, Mathf.FloorToInt((high - _bottom) / Band));
            float front = float.NegativeInfinity;
            for (int i = first; i <= last; i++) front = Mathf.Max(front, _front[i]);
            return front;
        }

        /// <summary>
        /// How far <paramref name="point"/> (in the rest pose's frame) is short of being at least
        /// <paramref name="margin"/> in front of this part, counting all of it within the margin
        /// above and below: how far the part has to move back to clear it. 0 when it is clear
        /// already, in front of it, above it, below it or off to the side.
        /// </summary>
        public float ShortBy(Vector3 point, float margin)
        {
            if (Mathf.Abs(point.x) > HalfWidth + margin) return 0f;
            float front = FrontBetween(point.y - margin, point.y + margin);
            return float.IsNegativeInfinity(front) ? 0f : Mathf.Max(0f, front + margin - point.z);
        }

        /// <summary>
        /// The profile of what each bone moves in a skinned set, by bone name: each vertex counts
        /// for the bone that moves the most of it. Bones that move nothing near the middle are left out.
        /// </summary>
        /// <param name="only">Measure just the model of this name, rather than everything in the set.</param>
        public static Dictionary<string, BodyProfile> Measure(ModelSet set, string only = null)
        {
            int bones = set.Bones.Count;
            var parts = new List<Vector3>[bones];
            foreach (ModelData model in set.Models)
            {
                if (!model.Skinned || only != null && model.Name != only) continue;
                for (int v = 0; v < model.Positions.Length; v++)
                {
                    Vector3 p = model.Positions[v];
                    if (Mathf.Abs(p.x) > HalfWidth) continue;
                    int bone = model.Bone1[v] != model.Bone0[v] && model.Weight1[v] > 0.5f ? model.Bone1[v] : model.Bone0[v];
                    if (bone >= bones) continue;
                    (parts[bone] ??= new List<Vector3>()).Add(p);
                }
            }

            var profiles = new Dictionary<string, BodyProfile>();
            for (int b = 0; b < bones; b++)
            {
                List<Vector3> part = parts[b];
                if (part == null) continue;
                float low = float.PositiveInfinity, high = float.NegativeInfinity;
                foreach (Vector3 p in part)
                {
                    low = Mathf.Min(low, p.y);
                    high = Mathf.Max(high, p.y);
                }
                var front = new float[Mathf.FloorToInt((high - low) / Band) + 1];
                for (int i = 0; i < front.Length; i++) front[i] = float.NegativeInfinity;
                foreach (Vector3 p in part)
                {
                    int i = Mathf.Min(front.Length - 1, Mathf.FloorToInt((p.y - low) / Band));
                    front[i] = Mathf.Max(front[i], p.z);
                }
                profiles[set.Bones[b].Name] = new BodyProfile(low, front);
            }
            return profiles;
        }
    }
}
