# MakeHuman base data (CC0)

The realistic soldier's body and face start from the MakeHuman 1.x base mesh and data,
released by the MakeHuman team under CC0 1.0 (see LICENSE.md):

- `3dobjs/base.obj`: the base mesh (body, with helper geometry for eyes, eyelashes and more)
- `targets/macrodetails/...`: the macro targets for a young adult male of mixed ancestry,
  average to muscular build, a little taller than average (only the ones the soldier uses)
- `rigs/default.mhskel`, `rigs/default_weights.mhw`: the default skeleton and its skin weights
- `targets/face/...`: detail targets for the face (brow, eyes, cheeks, nose, mouth, chin, jaw),
  the ones `art/blender/face.py` mixes, and the two that say which vertices are the ears
- `eyes/high-poly.obj`, `eyes/high-poly.mhclo`: the eye model and how it fits the face (its
  texture is painted by `art/blender/paint_face.py`)

`art/blender/human.py` reads these to shape, pose and skin the body and build the head, with
`art/blender/face.py` for the face;
`art/blender/outfit.py` dresses it. Nothing here is loaded by the game itself: the game reads
what `art/blender/recoil_models.py` exports into `game/Assets/_Project/Resources/Models`.
