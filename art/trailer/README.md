# The trailer

The start-up film just as the game shows it, up to RECOIL on the wall; then the wall behind the O burns
through, the camera goes in through the letter, and there is a battle on the other side. At the end it
comes out through the O again.

It is made from the game's own maps, soldiers, armor, guns, gloves and sounds, but it is **rendered in
Blender, not recorded from the game**: the game has no such ruins, burning smoke columns or slow motion.
Nobody is seen hit, and there is no blood. Nothing here is part of the game, and Unity does not read it.

| File | What it does |
| --- | --- |
| `maps/` | writes the five maps out as triangles, with the game's own `LevelLook` and `BlockMesh` |
| `grips.py` | writes down how the hands close on each weapon (`holds.json`) |
| `fetch.py` | fetches the barrels, crates, stones, tyre and sky |
| `smoke.py` | makes the smoke, the flames and the explosion |
| `battle.py` | the battlefield: maps, soldiers, fires, flashes, tracers, cases, the camera |
| `shots.py` | what happens in each shot |
| `develop.py` | takes the grain out of the renders and prints them like film |
| `push.py` | the way in through the O and out again, with the film's own shader |
| `events.py` | lists every round, blast and footstep, with its place and moment |
| `noise.py` | the sound, cut to that list; every sound in it is a recording |
| `cut.py` | the edit, the words, and the finished video |

## Making it again

Needs Blender 4.0, .NET 8, ffmpeg, node with Playwright, Python with numpy, scipy, opencv, Pillow,
OpenEXR and numba, and Intel's Open Image Denoise (`oidnDenoise`). FILES and WORK are any two empty folders.

```
cd maps && dotnet run -- FILES/maps && cd ..
python3 fetch.py FILES/ph
for k in plume flames blast puffs; do python3 smoke.py $k FILES/fx; done

# each shot named in cut.py, and "throw" (how the grenade comes in), 0 to its last picture: about 8 seconds a picture on four cores
BOUNCES=3,1,2,1,24 blender -b --python shots.py -- FILES RAW over 0 156 1120x470 10 4
python3 develop.py clean RAW/over oidnDenoise
python3 develop.py print RAW/over WORK/shots/over

# the film, untouched, a picture for each sixtieth of a second up to 12.70
python3 -c "import sys; sys.path.insert(0, '../intro'); import preview; preview.frames('WORK/film', [k / 60 for k in range(762)], 1920, 1080)"
python3 push.py in  WORK/shots/over       WORK/in
python3 push.py out WORK/shots/final_push WORK/out

blender -b --python events.py -- FILES events.json over gunner sniper heavy squad map_relay map_kiln map_salt map_cross map_lattice firefight grenade final_push
python3 noise.py events.json WORK/sound.wav
python3 cut.py video WORK WORK/sound.wav trailer.mp4
```

## Not ours

From [Poly Haven](https://polyhaven.com), CC0: the models `Barrel_01`, `barrel_03`, `old_tyre`,
`moon_rock_01`, `_03`, `_05`, `_07` (as rubble), `old_military_crate`, `wooden_military_crate`, and the sky
`belfast_sunset_puresky`. The recordings are credited where they are kept, in
`art/intro/recordings` and with the game's own sounds.
