# Level surfaces and sky

`build_surfaces.py` fetches ten photographed surfaces and one sky from
[Poly Haven](https://polyhaven.com) and packs them for the game: three textures a surface in
`game/Assets/_Project/Resources/Surfaces`, the sky in `Resources/Sky`.

    python3 art/surfaces/build_surfaces.py --cache SOME_FOLDER [--only Asphalt,Sky]

`build_props.py` makes the wood and painted steel that crates, chests, cabinets and containers are
made of, and `build_decals.py` the bullet holes, wounds and stencils (`Resources/Decals`), both
taking `--cache` too.

Everything here is CC0 (public domain), so no credit is required. It is credited anyway.

| In the game | Poly Haven asset | Made by |
| --- | --- | --- |
| Asphalt | [Asphalt 04](https://polyhaven.com/a/asphalt_04) | Jenelle van Heerden, Sergej Majboroda |
| Pavers | [Large Square Pattern 01](https://polyhaven.com/a/large_square_pattern_01) | Rob Tuytel |
| WornConcrete | [Dirty Concrete](https://polyhaven.com/a/dirty_concrete) | Rob Tuytel |
| Concrete | [Concrete Layers 02](https://polyhaven.com/a/concrete_layers_02) | Rob Tuytel |
| Plaster | [Plastered Wall](https://polyhaven.com/a/plastered_wall) | Amal Kumar |
| Brick | [Brick Wall 006](https://polyhaven.com/a/brick_wall_006) | Jan Burghardt |
| Planks | [Wood Planks](https://polyhaven.com/a/wood_planks) | Amal Kumar |
| PaintedMetal | [Blue Metal Plate](https://polyhaven.com/a/blue_metal_plate) | Rob Tuytel |
| Corrugated | [Container Side](https://polyhaven.com/a/container_side) | Dimitrios Savva |
| TreadPlate | [Metal Plate](https://polyhaven.com/a/metal_plate) | Rob Tuytel |
| Crate, CrateOlive | [Old Planks 02](https://polyhaven.com/a/old_planks_02), [Wood Planks Grey](https://polyhaven.com/a/wood_planks_grey), [Brown Planks 09](https://polyhaven.com/a/brown_planks_09) | Rob Tuytel |
| Crate, CrateOlive | [Raw Plank Wall](https://polyhaven.com/a/raw_plank_wall) | Dimitrios Savva |
| Steel (every colour) | [Green Metal Rust](https://polyhaven.com/a/green_metal_rust) | Rob Tuytel |
| Steel (every colour) | [Rusty Metal 04](https://polyhaven.com/a/rusty_metal_04) | Amal Kumar |
| Steel (every colour) | [Rust Coarse 01](https://polyhaven.com/a/rust_coarse_01) | Dimitrios Savva, Rico Cilliers |
| The sky | [Kloofendal 48d Partly Cloudy (Pure Sky)](https://polyhaven.com/a/kloofendal_48d_partly_cloudy_puresky) | Greg Zaal, Jarod Guest |
