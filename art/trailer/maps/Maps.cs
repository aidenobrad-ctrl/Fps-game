using System;
using System.Collections.Generic;
using System.IO;
using Recoil.Client.Visuals;
using Recoil.Shared.Match;
using UnityEngine;

/// <summary>
/// Every map as LevelLook and BlockMesh build it, one file each: runs of triangles, each run with its
/// surface (or -1 for painted marks), its tint, how many corners, and for each corner its place, the
/// way it faces and its place on the picture. battle.py reads them.
/// To run: dotnet run -- FOLDER
/// </summary>
static class Maps
{
    static void Run(BinaryWriter w, int surface, Color tint, List<int> corners, IList<Vector3> places, IList<Vector3> faces, IList<Vector2> uvs, Vector3 middle)
    {
        w.Write(surface);
        w.Write(tint.r); w.Write(tint.g); w.Write(tint.b);
        w.Write(corners.Count);
        foreach (int i in corners)
        {
            Vector3 v = places[i] + middle, n = faces[i];
            w.Write(v.x); w.Write(v.y); w.Write(v.z);
            w.Write(n.x); w.Write(n.y); w.Write(n.z);
            w.Write(uvs[i].x); w.Write(uvs[i].y);
        }
    }

    static void Main(string[] args)
    {
        Directory.CreateDirectory(args[0]);
        foreach (string id in ArenaLayout.Ids)
        {
            ArenaLayout layout = ArenaLayout.Find(id);
            using var w = new BinaryWriter(File.Create(Path.Combine(args[0], id + ".blk")));
            foreach (var box in layout.Boxes)
            {
                var look = LevelLook.For(id, box);
                BlockMesh mesh = BlockMesh.Build(look.Shape, box.Size, box.Center);
                for (int part = 0; part < 4; part++)
                {
                    if (mesh.Triangles[part].Count == 0) continue;
                    var paint = part == 0 ? look.Main : part == 1 ? look.Trim : part == 2 ? LevelLook.Hardware : LevelLook.Shadow;
                    Run(w, (int)paint.Surface, paint.Tint, mesh.Triangles[part], mesh.Vertices, mesh.Normals, mesh.Uvs, box.Center);
                }
                foreach (var mark in mesh.Marks)
                {
                    var shape = new DecalShape();
                    mesh.Cut(Marks.Frame(mark), shape);
                    if (shape.Triangles.Count > 0) Run(w, -1, mark.Ink, shape.Triangles, shape.Vertices, shape.Normals, shape.Uvs, box.Center);
                }
            }
            Console.WriteLine(id + ": " + layout.Boxes.Length + " blocks");
        }
    }
}
