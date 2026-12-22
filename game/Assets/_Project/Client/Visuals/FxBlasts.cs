using UnityEngine;
using UnityEngine.Rendering;

namespace Recoil.Client.Visuals
{
    /// <summary>
    /// Explosions played from a sheet of frames: fire bursting out and turning to smoke (see
    /// Resources/Shaders/Explosion.shader). Each blast is three upright pictures that turn to face
    /// the camera, one behind another, each at its own size, moment and way round, so that it has some
    /// depth and no two look the same. Without the sheet or its shader nothing is drawn, and
    /// <see cref="Available"/> says so.
    /// </summary>
    public sealed class FxBlasts
    {
        const int Frames = 64;
        /// <summary>The sheet's own pace.</summary>
        const float FramesPerSecond = 40f;
        /// <summary>How much of a picture's height is under the point it stands on: the smoke there is cut soft.</summary>
        const float Sunk = 0.035f;

        struct Picture
        {
            public Transform Transform;
            public MeshRenderer Renderer;
            public Vector3 At;
            public float Size, Side, Age, Pace, Show;
            public bool Active;
        }

        static readonly int FrameId = Shader.PropertyToID("_Frame"), ShowId = Shader.PropertyToID("_Show");

        readonly Picture[] _pictures;
        MaterialPropertyBlock _block;
        int _next;

        public bool Available { get; }

        public FxBlasts(Transform parent, int blasts)
        {
            var shader = Resources.Load<Shader>("Shaders/Explosion");
            var sheet = Resources.Load<Texture2D>("Effects/Explosion");
            _pictures = new Picture[blasts * 3];
            if (shader == null || !shader.isSupported || sheet == null) return;
            var material = new Material(shader) { name = "Fx Explosion", mainTexture = sheet, renderQueue = (int)RenderQueue.Transparent + 5 };
            var mesh = new Mesh { name = "Fx Explosion" };
            mesh.vertices = new[] { new Vector3(-0.5f, 0f, 0f), new Vector3(-0.5f, 1f, 0f), new Vector3(0.5f, 1f, 0f), new Vector3(0.5f, 0f, 0f) };
            mesh.uv = new[] { new Vector2(0f, 0f), new Vector2(0f, 1f), new Vector2(1f, 1f), new Vector2(1f, 0f) };
            mesh.triangles = new[] { 0, 1, 2, 0, 2, 3 };
            mesh.RecalculateBounds();
            for (int i = 0; i < _pictures.Length; i++)
            {
                var go = new GameObject("Explosion");
                go.transform.SetParent(parent, false);
                go.AddComponent<MeshFilter>().sharedMesh = mesh;
                var renderer = go.AddComponent<MeshRenderer>();
                renderer.sharedMaterial = material;
                renderer.shadowCastingMode = ShadowCastingMode.Off;
                renderer.receiveShadows = false;
                go.SetActive(false);
                _pictures[i].Transform = go.transform;
                _pictures[i].Renderer = renderer;
            }
            Available = true;
        }

        /// <param name="foot">The middle of its foot, on the floor.</param>
        /// <param name="size">How wide the picture is, in metres; the smoke fills most of it.</param>
        public void Play(Vector3 foot, float size, Vector3 eye)
        {
            if (!Available) return;
            Vector3 away = foot - eye;
            away.y = 0f;
            away = away.sqrMagnitude > 0.01f ? away.normalized : Vector3.forward;
            Vector3 across = new Vector3(away.z, 0f, -away.x);
            float side = Random.value < 0.5f ? 1f : -1f;
            // The farthest first, as they are drawn one over another.
            Put(foot + away * size * 0.12f + across * side * size * 0.10f, size * 0.92f, -side, 0f, 0.92f, 0.9f);
            Put(foot + away * size * 0.05f - across * side * size * 0.12f, size * 0.74f, side, 1.5f / FramesPerSecond, 1.06f, 0.9f);
            Put(foot, size * Random.Range(0.96f, 1.06f), side, 0f, 1f, 1f);
        }

        void Put(Vector3 at, float size, float side, float age, float pace, float show)
        {
            ref Picture p = ref _pictures[_next];
            _next = (_next + 1) % _pictures.Length;
            p.At = at;
            p.Size = size;
            p.Side = side;
            p.Age = age;
            p.Pace = pace;
            p.Show = show;
            p.Active = true;
            p.Transform.gameObject.SetActive(true);
        }

        public void Update(float deltaTime, Vector3 eye)
        {
            if (!Available) return;
            for (int i = 0; i < _pictures.Length; i++)
            {
                ref Picture p = ref _pictures[i];
                if (!p.Active) continue;
                float frame = p.Age * p.Pace * FramesPerSecond;
                p.Age += deltaTime;
                if (frame >= Frames - 1)
                {
                    p.Active = false;
                    p.Transform.gameObject.SetActive(false);
                    continue;
                }
                Vector3 facing = p.At - eye;
                facing.y *= 0.35f;      // mostly upright, but not seen edge on from above
                p.Transform.SetPositionAndRotation(p.At - Vector3.up * (p.Size * Sunk), Quaternion.LookRotation(facing.sqrMagnitude > 0.01f ? facing : Vector3.forward));
                p.Transform.localScale = new Vector3(p.Size * p.Side, p.Size, p.Size);
                // Right beside the camera it thins out, rather than filling the view with one flat picture.
                float near = Mathf.Clamp01(((p.At - eye).magnitude - 0.4f) / 2f);
                _block ??= new MaterialPropertyBlock();
                _block.SetFloat(FrameId, frame);
                _block.SetFloat(ShowId, p.Show * near);
                p.Renderer.SetPropertyBlock(_block);
            }
        }

        public void HideAll()
        {
            if (!Available) return;
            for (int i = 0; i < _pictures.Length; i++)
            {
                _pictures[i].Active = false;
                _pictures[i].Transform.gameObject.SetActive(false);
            }
        }
    }
}
