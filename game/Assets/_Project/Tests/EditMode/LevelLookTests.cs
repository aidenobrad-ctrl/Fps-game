using System.Collections.Generic;
using System.IO;
using NUnit.Framework;
using UnityEngine;
using Recoil.Client.Visuals;
using Recoil.Shared.Match;

namespace Recoil.Tests
{
    public class LevelLookTests
    {
        static readonly BlockShape[] Shapes = { BlockShape.Plain, BlockShape.Crate, BlockShape.Container, BlockShape.Deck, BlockShape.Panelled,
            BlockShape.Chests, BlockShape.Stack, BlockShape.Cabinet, BlockShape.Barrier };

        static readonly Vector3[] Sizes =
        {
            new Vector3(1.6f, 1.2f, 1.6f), new Vector3(6f, 2.6f, 2.6f), new Vector3(40f, 1f, 28f), new Vector3(0.4f, 0.5f, 4f),
            new Vector3(3f, 0.25f, 0.45f), new Vector3(16f, 1.2f, 5f), new Vector3(1.2f, 3f, 1.2f),
        };

        [Test]
        public void Blocks_NeverReachOutsideTheirCollision_AndFillItToTheEdge()
        {
            foreach (BlockShape shape in Shapes)
            {
                foreach (Vector3 size in Sizes)
                {
                    BlockMesh mesh = BlockMesh.Build(shape, size, new Vector3(3f, 1f, -7f));
                    float x = 0f, y = 0f, z = 0f;
                    foreach (Vector3 v in mesh.Vertices)
                    {
                        x = Mathf.Max(x, Mathf.Abs(v.x));
                        y = Mathf.Max(y, Mathf.Abs(v.y));
                        z = Mathf.Max(z, Mathf.Abs(v.z));
                    }
                    Assert.That(x, Is.EqualTo(size.x * 0.5f).Within(1e-4f), shape + " x");
                    Assert.That(y, Is.EqualTo(size.y * 0.5f).Within(1e-4f), shape + " y");
                    Assert.That(z, Is.EqualTo(size.z * 0.5f).Within(1e-4f), shape + " z");
                }
            }
        }

        [Test]
        public void Blocks_FaceOutwards_WithSquareTangents()
        {
            foreach (BlockShape shape in Shapes)
            {
                foreach (Vector3 size in Sizes)
                {
                    BlockMesh mesh = BlockMesh.Build(shape, size, Vector3.zero);
                    Assert.That(mesh.Normals.Count, Is.EqualTo(mesh.Vertices.Count));
                    Assert.That(mesh.Tangents.Count, Is.EqualTo(mesh.Vertices.Count));
                    Assert.That(mesh.Uvs.Count, Is.EqualTo(mesh.Vertices.Count));
                    for (int i = 0; i < mesh.Vertices.Count; i++)
                    {
                        Vector3 n = mesh.Normals[i];
                        Vector4 t = mesh.Tangents[i];
                        Assert.That(n.x * n.x + n.y * n.y + n.z * n.z, Is.EqualTo(1f).Within(1e-3f), shape + " normal length");
                        Assert.That(t.x * t.x + t.y * t.y + t.z * t.z, Is.EqualTo(1f).Within(1e-3f), shape + " tangent length");
                        Assert.That(n.x * t.x + n.y * t.y + n.z * t.z, Is.EqualTo(0f).Within(1e-3f), shape + " tangent square to normal");
                        Assert.That(Mathf.Abs(t.w), Is.EqualTo(1f));
                    }
                    foreach (List<int> part in mesh.Triangles)
                    {
                        Assert.That(part.Count % 3, Is.Zero);
                        for (int i = 0; i < part.Count; i += 3)
                        {
                            Vector3 a = mesh.Vertices[part[i]], b = mesh.Vertices[part[i + 1]] - a, c = mesh.Vertices[part[i + 2]] - a;
                            var face = new Vector3(b.y * c.z - b.z * c.y, b.z * c.x - b.x * c.z, b.x * c.y - b.y * c.x);
                            for (int k = 0; k < 3; k++)
                            {
                                Vector3 n = mesh.Normals[part[i + k]];
                                Assert.That(face.x * n.x + face.y * n.y + face.z * n.z, Is.GreaterThan(0f), shape + " " + size + " triangle " + i / 3);
                            }
                        }
                    }
                }
            }
        }

        [Test]
        public void EveryMapsBlocks_HaveALook_ThatIsTheSameEveryTime()
        {
            foreach (string id in ArenaLayout.Ids)
            {
                var shapes = new HashSet<BlockShape>();
                var surfaces = new HashSet<Surface>();
                foreach (ArenaBox box in ArenaLayout.Find(id).Boxes)
                {
                    BlockLook look = LevelLook.For(id, box), again = LevelLook.For(id, box);
                    Assert.That(again.Shape, Is.EqualTo(look.Shape));
                    Assert.That(again.Main.Tint.r, Is.EqualTo(look.Main.Tint.r));
                    shapes.Add(look.Shape);
                    surfaces.Add(look.Main.Surface);
                }
                Assert.That(shapes.Count, Is.GreaterThanOrEqualTo(3), id + ": too few kinds of block");
                Assert.That(surfaces.Count, Is.GreaterThanOrEqualTo(4), id + ": too few surfaces");
            }
        }

        [Test]
        public void EverySurface_HasItsThreeTextures()
        {
            foreach (Surface surface in System.Enum.GetValues(typeof(Surface)))
            {
                foreach (string file in new[] { LevelSurfaces.ColorResource(surface) + ".jpg", LevelSurfaces.NormalResource(surface) + ".jpg", LevelSurfaces.MaskResource(surface) + ".png" })
                {
                    string path = Path.Combine(Application.dataPath, "_Project/Resources", file);
                    Assert.That(File.Exists(path), Is.True, file + " is missing: run art/surfaces/build_surfaces.py");
                    Assert.That(File.Exists(path + ".meta"), Is.True, file + ".meta is missing");
                }
                Assert.That(LevelSurfaces.SizeInMetres(surface), Is.InRange(0.25f, 10f));
            }
            Assert.That(Resources.Load<Material>("Materials/SurfaceLit"), Is.Not.Null);
        }
    }
}
