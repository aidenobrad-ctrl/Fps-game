using System.Collections.Generic;
using System.Threading.Tasks;
using UnityEngine;
using UnityEngine.Rendering;

namespace Recoil.Client.Visuals
{
    /// <summary>
    /// Where a soldier has been hit, for everyone to see: a torn hole in the cloth, the skin or the
    /// plate just where the bullet went in (and a bigger one where a heavy one came out), and blood
    /// that spreads through the uniform from it and runs down.
    ///
    /// A shot is found on the soldier as they are posed at that moment, then followed back to their
    /// rest pose. There the piece of the body, uniform and armor under the wound is taken as a
    /// small mesh of its own on the same bones, so from then on it bends and moves with them. It
    /// is only a picture: it has nothing to do with what was hit or how much it hurt.
    /// </summary>
    public sealed class Wounds
    {
        /// <summary>How many a soldier can show; after that the oldest goes for the newest.</summary>
        const int Most = 16;
        /// <summary>Where the wound is in the picture of the blood that comes from it.</summary>
        static readonly Vector2 Source = new Vector2(0.5f, 0.68f);
        /// <summary>How long blood goes on spreading, and running down, and how long it looks wet.</summary>
        const float SpreadTime = 5f, RunTime = 11f, WetTime = 45f;

        enum Kind : byte { Cloth, Skin, Plate, Blood }

        /// <summary>
        /// One mesh of the soldier's, as it is modelled, with its triangles sorted by the bone that
        /// moves them and then into small cells, so that only the few near a shot are looked at.
        /// </summary>
        sealed class Part
        {
            public ModelData Data;
            public int[] Triangles;
            /// <summary>What each triangle is made of.</summary>
            public ModelZone[] Zones;
            public Cell[] Cells;
            /// <summary>Where each bone's cells start; one more at the end.</summary>
            public int[] From;
            /// <summary>Which corners are already in the piece being taken, and where: valid where <see cref="Stamps"/> is this piece's number.</summary>
            public int[] Places, Stamps;
            public int Stamp;
        }

        struct Cell
        {
            public int From, To;
            public Vector3 Low, High;
        }

        /// <summary>The size of a cell, in metres.</summary>
        const float CellSize = 0.04f;

        struct Wound
        {
            public GameObject Object;
            public Mesh Mesh;
            public SkinnedMeshRenderer Renderer;
            public float Age;
            public bool Settled;
        }

        static readonly Dictionary<ModelData, Part> Parts = new Dictionary<ModelData, Part>();
        static readonly Material[] Materials = new Material[4];
        static bool _loaded;
        // The piece being taken.
        static readonly List<Vector3> Vertices = new List<Vector3>(), Normals = new List<Vector3>();
        static readonly List<Vector4> Tangents = new List<Vector4>();
        static readonly List<Vector2> Uvs = new List<Vector2>();
        static readonly List<BoneWeight> Weights = new List<BoneWeight>();
        static readonly List<int> Triangles = new List<int>();
        static readonly int BaseMapPlace = Shader.PropertyToID("_BaseMap_ST"), Smoothness = Shader.PropertyToID("_Smoothness");

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics()
        {
            lock (Parts) Parts.Clear();
            System.Array.Clear(Materials, 0, Materials.Length);
            _loaded = false;
        }

        readonly SoldierView _soldier;
        readonly List<Wound> _wounds = new List<Wound>();
        MaterialPropertyBlock _block;

        public Wounds(SoldierView soldier) => _soldier = soldier;

        static bool Load()
        {
            if (_loaded) return Materials[0] != null;
            _loaded = true;
            var asset = Resources.Load<Material>("Materials/WoundLit");
            if (asset == null || asset.shader == null || !asset.shader.isSupported) return false;
            for (int i = Materials.Length - 1; i >= 0; i--)
            {
                string name = "Decals/Wound" + (Kind)i;
                var color = Resources.Load<Texture2D>(name + "Color");
                if (color == null) return false;
                var material = new Material(asset) { name = "Wound " + (Kind)i };
                material.SetTexture("_BaseMap", color);
                material.SetTexture("_BumpMap", Resources.Load<Texture2D>(name + "Normal"));
                var mask = Resources.Load<Texture2D>(name + "Mask");
                material.SetTexture("_MetallicGlossMap", mask);
                material.SetTexture("_OcclusionMap", mask);
                // The hole lies over the blood round it.
                material.renderQueue = (Kind)i == Kind.Blood ? 2999 : 3001;
                Materials[i] = material;
            }
            return true;
        }

        /// <summary>How big a wound so much damage makes: 1 for a rifle's bullet, less for a pellet, more for a sniper's.</summary>
        public static float SizeOf(float damage) => Mathf.Clamp(0.74f + damage * 0.0095f, 0.78f, 1.45f);

        /// <summary>Whether a shot that did so much damage came out of the other side. A rifle's sometimes does, a heavy one always.</summary>
        public static bool Through(float damage) => damage >= 50f || (damage >= 22f && Random.value < 0.4f);

        /// <summary>
        /// Someone was shot here. <paramref name="point"/> is where the bullet met them (their
        /// hitboxes, which are not quite the shape they look) and <paramref name="along"/> the way
        /// it was going; <paramref name="size"/> is 1 for a rifle's bullet.
        /// </summary>
        /// <param name="armored">Armor took it: the plate is struck and there is less blood.</param>
        /// <param name="through">It went right through: there is a wound on the far side as well.</param>
        public void Add(Vector3 point, Vector3 along, float size, bool armored, bool through)
        {
            if (along.sqrMagnitude < 1e-6f || !Load()) return;
            along.Normalize();
            if (!Open(point - along * 0.45f, along, 0.95f, point, size, armored)) return;
            if (through && !armored) Open(point + along * 0.75f, -along, 0.75f, point + along * 0.3f, size * 1.35f, false);
        }

        /// <summary>One wound, where a line first meets the soldier; or if it just misses them, at the nearest place it passes.</summary>
        bool Open(Vector3 from, Vector3 along, float reach, Vector3 near, float size, bool armored)
        {
            int bone = -1;
            Vector3 point = default, normal = default;
            ModelZone zone = ModelZone.Primary;
            float best = reach;
            IReadOnlyList<SoldierView.Shape> shapes = _soldier.Shapes();
            for (int b = 0; b < _soldier.BoneCount; b++)
            {
                // The line in this bone's rest pose, where the models are as they were made.
                Transform t = _soldier.BoneAt(b);
                if (t.localScale.x < 0.5f) continue;             // folded away
                Vector3 pivot = _soldier.PivotAt(b), start = t.InverseTransformPoint(from) + pivot, way = t.InverseTransformDirection(along);
                foreach (SoldierView.Shape shape in shapes)
                {
                    if (shape.Bone >= 0 && shape.Bone != b) continue;
                    if (!Meet(PartOf(shape), shape.Bone >= 0 ? 0 : b, start - shape.Offset, way, ref best, out Vector3 at, out Vector3 facing, out ModelZone made)) continue;
                    bone = b;
                    point = at + shape.Offset;
                    normal = facing;
                    zone = made;
                }
            }
            if (bone < 0 && !Nearest(shapes, near, -along, out bone, out point, out normal, out zone)) return false;

            Transform hit = _soldier.BoneAt(bone);
            // Straight at the surface rather than along the bullet, which may only have grazed it; and blood runs down.
            Vector3 up = hit.InverseTransformDirection(Vector3.up);
            Kind kind = armored || zone == ModelZone.Helmet || zone == ModelZone.Metal || zone == ModelZone.Visor ? Kind.Plate
                : zone == ModelZone.Skin || zone == ModelZone.Lips || zone == ModelZone.Hair || zone == ModelZone.Eye || zone == ModelZone.Iris ? Kind.Skin : Kind.Cloth;
            float hole = (kind == Kind.Plate ? 0.105f : kind == Kind.Skin ? 0.062f : 0.080f) * size;
            float blood = (kind == Kind.Plate ? 0.17f : kind == Kind.Skin ? 0.15f : 0.27f) * Mathf.Lerp(size, 1f, 0.4f) * Random.Range(0.88f, 1.15f);
            Make(shapes, point, normal, up, hole, blood, kind);
            return true;
        }

        /// <summary>The nearest a line comes to one bone's share of a mesh, from outside.</summary>
        static bool Meet(Part part, int bone, Vector3 from, Vector3 along, ref float best, out Vector3 point, out Vector3 normal, out ModelZone zone)
        {
            point = normal = default;
            zone = default;
            Vector3[] vertices = part.Data.Positions, normals = part.Data.Normals;
            int[] triangles = part.Triangles;
            bool any = false;
            for (int c = part.From[bone]; c < part.From[bone + 1]; c++)
            {
                Cell cell = part.Cells[c];
                if (!Crosses(from, along, best, cell.Low, cell.High)) continue;
                for (int i = cell.From; i < cell.To; i += 3)
                {
                    Vector3 a = vertices[triangles[i]], ab = vertices[triangles[i + 1]] - a, ac = vertices[triangles[i + 2]] - a;
                    Vector3 face = Vector3.Cross(ab, ac);
                    float into = Vector3.Dot(face, along);
                    if (into >= -1e-12f) continue;
                    Vector3 off = from - a;
                    float t = -Vector3.Dot(face, off) / into;
                    if (t < 0f || t >= best) continue;
                    Vector3 q = Vector3.Cross(along, off);
                    float u = -Vector3.Dot(ac, q) / into, v = Vector3.Dot(ab, q) / into;
                    if (u < 0f || v < 0f || u + v > 1f) continue;
                    best = t;
                    any = true;
                    point = from + along * t;
                    normal = (normals[triangles[i]] * (1f - u - v) + normals[triangles[i + 1]] * u + normals[triangles[i + 2]] * v).normalized;
                    zone = part.Zones[i / 3];
                }
            }
            return any;
        }

        static bool Crosses(Vector3 from, Vector3 along, float reach, Vector3 low, Vector3 high)
        {
            float enter = 0f, leave = reach;
            for (int axis = 0; axis < 3; axis++)
            {
                float o = from[axis], d = along[axis];
                if (Mathf.Abs(d) < 1e-7f)
                {
                    if (o < low[axis] || o > high[axis]) return false;
                    continue;
                }
                float a = (low[axis] - o) / d, b = (high[axis] - o) / d;
                enter = Mathf.Max(enter, Mathf.Min(a, b));
                leave = Mathf.Min(leave, Mathf.Max(a, b));
                if (enter > leave) return false;
            }
            return true;
        }

        /// <summary>
        /// The place on the soldier nearest a point, facing the shot: the hitboxes are simple shapes
        /// and stand out a little from the body, so a graze can miss what is drawn.
        /// </summary>
        bool Nearest(IReadOnlyList<SoldierView.Shape> shapes, Vector3 near, Vector3 toShooter, out int bone, out Vector3 point, out Vector3 normal, out ModelZone zone)
        {
            bone = -1;
            point = normal = default;
            zone = default;
            float best = 0.22f * 0.22f;
            for (int b = 0; b < _soldier.BoneCount; b++)
            {
                Transform t = _soldier.BoneAt(b);
                if (t.localScale.x < 0.5f) continue;
                Vector3 at = t.InverseTransformPoint(near) + _soldier.PivotAt(b), back = t.InverseTransformDirection(toShooter);
                foreach (SoldierView.Shape shape in shapes)
                {
                    if (shape.Bone >= 0 && shape.Bone != b) continue;
                    Part part = PartOf(shape);
                    int mine = shape.Bone >= 0 ? 0 : b;
                    Vector3 local = at - shape.Offset;
                    for (int c = part.From[mine]; c < part.From[mine + 1]; c++)
                    {
                        Cell cell = part.Cells[c];
                        if ((Vector3.Max(cell.Low, Vector3.Min(cell.High, local)) - local).sqrMagnitude >= best) continue;
                        for (int i = cell.From; i < cell.To; i += 3)
                        {
                            int corner = part.Triangles[i];
                            float far = (part.Data.Positions[corner] - local).sqrMagnitude;
                            if (far >= best || Vector3.Dot(part.Data.Normals[corner], back) < 0.15f) continue;
                            best = far;
                            bone = b;
                            point = part.Data.Positions[corner] + shape.Offset;
                            normal = part.Data.Normals[corner];
                            zone = part.Zones[i / 3];
                        }
                    }
                }
            }
            return bone >= 0;
        }

        /// <summary>Takes the wound's piece of everything worn there, and hangs it on the same bones.</summary>
        void Make(IReadOnlyList<SoldierView.Shape> shapes, Vector3 point, Vector3 normal, Vector3 up, float hole, float blood, Kind kind)
        {
            // The blood's own place in its picture is not the middle; the frame is moved so that it lands on the wound.
            Quaternion lean = Quaternion.AngleAxis(Random.Range(-9f, 9f), normal);
            var spread = new DecalFrame(point, normal, lean * up, new Vector2(blood, blood) * 0.5f, 0.075f) { Raise = 0.0011f, Facing = 0.02f };
            spread.Point -= spread.Up * ((Source.y - 0.5f) * blood);
            var torn = new DecalFrame(point, normal, Quaternion.AngleAxis(Random.Range(0f, 360f), normal) * up, new Vector2(hole, hole) * 0.5f, 0.045f) { Raise = 0.0019f, Facing = 0.1f };

            Vertices.Clear();
            Normals.Clear();
            Tangents.Clear();
            Uvs.Clear();
            Weights.Clear();
            Triangles.Clear();
            TakeAll(shapes, spread);
            int bloodEnds = Triangles.Count;
            TakeAll(shapes, torn);
            if (Triangles.Count == 0) return;

            var mesh = new Mesh { name = "Wound" };
            if (Vertices.Count > 65000) mesh.indexFormat = IndexFormat.UInt32;
            mesh.SetVertices(Vertices);
            mesh.SetNormals(Normals);
            mesh.SetTangents(Tangents);
            mesh.SetUVs(0, Uvs);
            mesh.subMeshCount = 2;
            mesh.SetTriangles(Triangles.GetRange(0, bloodEnds), 0);
            mesh.SetTriangles(Triangles.GetRange(bloodEnds, Triangles.Count - bloodEnds), 1);
            mesh.boneWeights = Weights.ToArray();
            mesh.bindposes = _soldier.BindPoses();
            mesh.RecalculateBounds();

            var go = new GameObject("Wound") { layer = _soldier.Root.gameObject.layer };
            go.transform.SetParent(_soldier.Root, false);
            var renderer = go.AddComponent<SkinnedMeshRenderer>();
            renderer.sharedMesh = mesh;
            _soldier.Follow(renderer);
            renderer.sharedMaterials = new[] { Materials[(int)Kind.Blood], Materials[(int)kind] };
            renderer.shadowCastingMode = ShadowCastingMode.Off;

            var wound = new Wound { Object = go, Mesh = mesh, Renderer = renderer };
            Show(ref wound);
            if (_wounds.Count >= Most)
            {
                Remove(_wounds[0]);
                _wounds.RemoveAt(0);
            }
            _wounds.Add(wound);
        }

        /// <summary>
        /// Every triangle that has a corner near the wound and faces it. Whole triangles, not cut to
        /// its edges: the pictures fade out before their edges and carry on as nothing past them.
        /// </summary>
        static void TakeAll(IReadOnlyList<SoldierView.Shape> shapes, in DecalFrame frame)
        {
            float reach = frame.Reach;
            Vector3 normal = frame.Normal, across = frame.Across, up = frame.Up;
            foreach (SoldierView.Shape shape in shapes)
            {
                Part part = PartOf(shape);
                part.Stamp++;
                Vector3[] positions = part.Data.Positions, normals = part.Data.Normals;
                int[] triangles = part.Triangles;
                Vector3 p = frame.Point - shape.Offset;
                foreach (Cell cell in part.Cells)
                {
                    if (p.x + reach < cell.Low.x || p.x - reach > cell.High.x || p.y + reach < cell.Low.y || p.y - reach > cell.High.y || p.z + reach < cell.Low.z || p.z - reach > cell.High.z) continue;
                    for (int i = cell.From; i < cell.To; i += 3)
                    {
                        int ia = triangles[i], ib = triangles[i + 1], ic = triangles[i + 2];
                        Vector3 a = positions[ia] - p, b = positions[ib] - p, c = positions[ic] - p;
                        float ax = Vector3.Dot(a, across), bx = Vector3.Dot(b, across), cx = Vector3.Dot(c, across);
                        if (Mathf.Min(ax, Mathf.Min(bx, cx)) > frame.Half.x || Mathf.Max(ax, Mathf.Max(bx, cx)) < -frame.Half.x) continue;
                        float ay = Vector3.Dot(a, up), by = Vector3.Dot(b, up), cy = Vector3.Dot(c, up);
                        if (Mathf.Min(ay, Mathf.Min(by, cy)) > frame.Half.y || Mathf.Max(ay, Mathf.Max(by, cy)) < -frame.Half.y) continue;
                        if (Mathf.Abs(Vector3.Dot(a, normal) + Vector3.Dot(b, normal) + Vector3.Dot(c, normal)) > frame.Depth * 3f) continue;
                        Vector3 face = Vector3.Cross(b - a, c - a);
                        float facing = Vector3.Dot(face, normal);
                        if (facing <= 0f || facing * facing < frame.Facing * frame.Facing * face.sqrMagnitude) continue;
                        Triangles.Add(Take(part, shape, ia, a, ax, ay, normals[ia], frame));
                        Triangles.Add(Take(part, shape, ib, b, bx, by, normals[ib], frame));
                        Triangles.Add(Take(part, shape, ic, c, cx, cy, normals[ic], frame));
                    }
                }
            }
        }

        /// <summary>A corner's place in the piece: a new one, unless a triangle beside this one brought it.</summary>
        static int Take(Part part, in SoldierView.Shape shape, int corner, Vector3 offset, float x, float y, Vector3 n, in DecalFrame frame)
        {
            if (part.Stamps[corner] == part.Stamp) return part.Places[corner];
            int place = Vertices.Count;
            part.Stamps[corner] = part.Stamp;
            part.Places[corner] = place;
            Vector3 t = frame.Across - n * Vector3.Dot(frame.Across, n);
            float length = t.magnitude;
            t = length > 1e-4f ? t * (1f / length) : frame.Up;
            Vertices.Add(frame.Point + offset + n * frame.Raise);
            Normals.Add(n);
            Tangents.Add(new Vector4(t.x, t.y, t.z, Vector3.Dot(Vector3.Cross(n, t), frame.Up) < 0f ? -1f : 1f));
            Uvs.Add(new Vector2(x / frame.Half.x * 0.5f + 0.5f, y / frame.Half.y * 0.5f + 0.5f));
            ModelData data = part.Data;
            Weights.Add(shape.Bone >= 0 ? new BoneWeight { boneIndex0 = shape.Bone, weight0 = 1f }
                : new BoneWeight { boneIndex0 = data.Bone0[corner], weight0 = 1f - data.Weight1[corner], boneIndex1 = data.Bone1[corner], weight1 = data.Weight1[corner] });
            return place;
        }

        /// <summary>
        /// Sorts everything the soldier has on, in the background, so that it is ready before the
        /// first shot lands. Each model is only ever done once.
        /// </summary>
        public void Prepare()
        {
            foreach (SoldierView.Shape shape in _soldier.Shapes())
            {
                bool ready;
                lock (Parts) ready = Parts.ContainsKey(shape.Data);
                if (ready) continue;
                SoldierView.Shape next = shape;
                Task.Run(() => PartOf(next));
            }
        }

        static Part PartOf(in SoldierView.Shape shape)
        {
            lock (Parts)
            {
                if (Parts.TryGetValue(shape.Data, out Part part)) return part;
                part = Sort(shape.Data, shape.Data.Skinned ? shape.Bones : 1);
                Parts[shape.Data] = part;
                return part;
            }
        }

        static Part Sort(ModelData data, int bones)
        {
            int count = 0;
            foreach (int[] triangles in data.Indices) count += triangles.Length / 3;
            var corners = new int[count * 3];
            var made = new ModelZone[count];
            var keys = new long[count];
            var order = new int[count];
            int n = 0;
            for (int s = 0; s < data.Indices.Length; s++)
            {
                int[] triangles = data.Indices[s];
                for (int i = 0; i + 2 < triangles.Length; i += 3, n++)
                {
                    int v = triangles[i], bone = 0;
                    if (data.Skinned)
                    {
                        // The bone that moves it most.
                        bone = data.Weight1[v] > 0.5f ? data.Bone1[v] : data.Bone0[v];
                        if (bone >= bones) bone = 0;
                    }
                    corners[n * 3] = v;
                    corners[n * 3 + 1] = triangles[i + 1];
                    corners[n * 3 + 2] = triangles[i + 2];
                    made[n] = data.Zones[s];
                    order[n] = n;
                    Vector3 at = data.Positions[v];
                    // By bone, then by cell (each axis from -10 m to 10 m, far more than anyone is).
                    keys[n] = ((long)bone << 48) | ((long)Step(at.x) << 32) | ((long)Step(at.y) << 16) | (long)Step(at.z);
                }
            }
            System.Array.Sort(keys, order);

            var part = new Part
            {
                Data = data, Triangles = new int[count * 3], Zones = new ModelZone[count], From = new int[bones + 1],
                Places = new int[data.Positions.Length], Stamps = new int[data.Positions.Length],
            };
            var cells = new List<Cell>();
            int filled = 0;
            for (int i = 0; i < count; i++)
            {
                int bone = (int)(keys[i] >> 48);
                bool first = i == 0 || keys[i] != keys[i - 1];
                if (first)
                {
                    while (filled <= bone) part.From[filled++] = cells.Count;
                    cells.Add(new Cell { From = i * 3, To = i * 3, Low = Vector3.one * 100f, High = Vector3.one * -100f });
                }
                Cell cell = cells[cells.Count - 1];
                for (int k = 0; k < 3; k++)
                {
                    int corner = corners[order[i] * 3 + k];
                    part.Triangles[i * 3 + k] = corner;
                    cell.Low = Vector3.Min(cell.Low, data.Positions[corner]);
                    cell.High = Vector3.Max(cell.High, data.Positions[corner]);
                }
                part.Zones[i] = made[order[i]];
                cell.To = i * 3 + 3;
                cells[cells.Count - 1] = cell;
            }
            while (filled <= bones) part.From[filled++] = cells.Count;
            part.Cells = cells.ToArray();
            return part;
        }

        static int Step(float metres) => Mathf.Clamp(Mathf.FloorToInt((metres + 10f) / CellSize), 0, 0xFFFF);

        // ------------------------------------------------------------------ afterwards

        /// <summary>The blood spreads and runs, and dulls as it dries.</summary>
        public void Tick(float deltaTime)
        {
            for (int i = 0; i < _wounds.Count; i++)
            {
                Wound wound = _wounds[i];
                if (wound.Settled) continue;
                wound.Age += deltaTime;
                wound.Settled = wound.Age >= WetTime;
                Show(ref wound);
                _wounds[i] = wound;
            }
        }

        void Show(ref Wound wound)
        {
            // Its picture is stretched to begin with, so that only the middle of it shows, and drawn
            // in to its true size: quickly at first across, slower down.
            float across = 1f + 2.4f * Mathf.Pow(1f - Mathf.Clamp01(wound.Age / SpreadTime), 2.6f);
            float down = 1f + 3.2f * Mathf.Pow(1f - Mathf.Clamp01(wound.Age / RunTime), 2.2f);
            _block ??= new MaterialPropertyBlock();
            _block.Clear();
            _block.SetVector(BaseMapPlace, new Vector4(across, down, Source.x * (1f - across), Source.y * (1f - down)));
            _block.SetFloat(Smoothness, Mathf.Lerp(1f, 0.55f, wound.Age / WetTime));
            wound.Renderer.SetPropertyBlock(_block, 0);
        }

        /// <summary>As good as new: a new life.</summary>
        public void Clear()
        {
            foreach (Wound wound in _wounds) Remove(wound);
            _wounds.Clear();
        }

        static void Remove(in Wound wound)
        {
            if (wound.Object != null) Object.Destroy(wound.Object);
            if (wound.Mesh != null) Object.Destroy(wound.Mesh);
        }
    }
}
