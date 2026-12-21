"""Fetches the level's surfaces and sky from Poly Haven (CC0) and packs them for the game.

    python3 art/surfaces/build_surfaces.py [--cache FOLDER] [--only Asphalt,Sky]

Needs Python 3 with numpy and Pillow, and curl. Each surface becomes three textures in
game/Assets/_Project/Resources/Surfaces:

    <Name>Color.jpg    the colour. "paint" surfaces are turned to neutral grey first, so the
                       game can paint them any colour and their scratches stay light
    <Name>Normal.jpg   the normal map (green up, as Unity wants it)
    <Name>Mask.png     red metalness, green ambient occlusion, alpha smoothness: the one
                       texture serves as URP Lit's metallic map and as its occlusion map

The sky becomes Resources/Sky/SkyClouds.jpg (what you see) and SkyLight.hdr (what shiny
things reflect). The size of each surface in metres is in Client/Visuals/LevelSurfaces.cs.
"""
import argparse
import hashlib
import json
import pathlib
import subprocess

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
HERE = pathlib.Path(__file__).resolve().parent
PROJECT = HERE.parent.parent / "game" / "Assets" / "_Project"

# name: (Poly Haven asset, texture size, paint?, mean brightness the colour is brought to or None)
SURFACES = {
    "Asphalt": ("asphalt_04", 2048, False, 0.50),
    "Pavers": ("large_square_pattern_01", 2048, False, 0.50),
    "WornConcrete": ("dirty_concrete", 2048, False, 0.56),
    "Concrete": ("concrete_layers_02", 2048, False, 0.56),
    "Plaster": ("plastered_wall", 2048, True, 0.74),
    "Brick": ("brick_wall_006", 2048, False, None),
    "Planks": ("wood_planks", 1024, False, 0.46),
    "PaintedMetal": ("blue_metal_plate", 1024, True, 0.70),
    "Corrugated": ("container_side", 1024, True, 0.72),
    "TreadPlate": ("metal_plate", 1024, True, 0.46),
}
SKY = "kloofendal_48d_partly_cloudy_puresky"


def curl(url, path=None):
    args = ["curl", "-sS", "--fail", "-A", "asset-fetch", url]
    if path is None:
        return subprocess.run(args, check=True, capture_output=True).stdout
    part = path.with_suffix(".part")
    subprocess.run(args + ["-o", str(part)], check=True)
    part.rename(path)
    return None


def files_of(asset, cache):
    index = cache / (asset + ".json")
    if not index.exists():
        index.write_bytes(curl("https://api.polyhaven.com/files/" + asset))
    return json.loads(index.read_text())


def picture(asset, kind, cache):
    path = cache / f"{asset}_{kind}_2k.jpg"
    if not path.exists():
        curl(files_of(asset, cache)[kind]["2k"]["jpg"]["url"], path)
    return Image.open(path).convert("RGB")


def linear(srgb):
    return np.where(srgb <= 0.04045, srgb / 12.92, ((srgb + 0.055) / 1.055) ** 2.4)


def encoded(lin):
    lin = np.clip(lin, 0, 1)
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - 0.055)


def color_map(asset, size, paint, brightness, cache):
    lin = linear(np.asarray(picture(asset, "Diffuse", cache).resize((size, size), Image.LANCZOS), np.float32) / 255)
    grey = (lin * (0.2126, 0.7152, 0.0722)).sum(2, keepdims=True)
    if paint:
        # Mostly grey, with a trace of the rust and dirt left in.
        cast = lin / np.maximum(lin.mean((0, 1), keepdims=True), 1e-4) * grey.mean()
        lin = grey * 0.75 + cast * 0.25
    if brightness is not None:
        target = float(linear(np.float32(brightness)))
        lin = lin * (target / float((lin * (0.2126, 0.7152, 0.0722)).sum(2).mean()))
        # Bring the few over-bright spots back softly instead of clipping them flat.
        lin = np.where(lin > 0.7, 0.7 + (1 - np.exp(-(lin - 0.7) / 0.3)) * 0.3, lin)
    return Image.fromarray((encoded(lin) * 255 + 0.5).astype(np.uint8))


def normal_map(asset, size, cache):
    n = np.asarray(picture(asset, "nor_gl", cache).resize((size, size), Image.LANCZOS), np.float32) / 127.5 - 1
    n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-4)
    return Image.fromarray(((n + 1) * 127.5 + 0.5).clip(0, 255).astype(np.uint8))


def mask_map(asset, cache, size=1024):
    arm = np.asarray(picture(asset, "arm", cache).resize((size, size), Image.LANCZOS), np.uint8)
    out = np.zeros((size, size, 4), np.uint8)
    out[..., 0] = arm[..., 2]
    # Fewer steps than 256 cannot be seen in either and make the file far smaller.
    out[..., 1] = np.minimum(arm[..., 0] // 4 * 4 + 2, 255)
    out[..., 3] = np.minimum((255 - arm[..., 1]) // 4 * 4 + 2, 255)
    return Image.fromarray(out, "RGBA")


META = """fileFormatVersion: 2
guid: {guid}
TextureImporter:
  externalObjects: {{}}
  serializedVersion: 13
  mipmaps:
    mipMapMode: 1
    enableMipMap: 1
    sRGBTexture: {srgb}
  bumpmap:
    convertToNormalMap: 0
  isReadable: 0
  generateCubemap: 6
  cubemapConvolution: {convolution}
  maxTextureSize: {size}
  textureSettings:
    serializedVersion: 2
    filterMode: 2
    aniso: 8
    mipBias: 0
    wrapU: {wrap_u}
    wrapV: {wrap_v}
    wrapW: 0
  nPOTScale: 1
  alphaUsage: 1
  alphaIsTransparency: 0
  textureType: {kind}
  textureShape: {shape}
  platformSettings:
  - serializedVersion: 4
    buildTarget: DefaultTexturePlatform
    maxTextureSize: {size}
    resizeAlgorithm: 0
    textureFormat: -1
    textureCompression: {compression}
    compressionQuality: 50
    crunchedCompression: 0
    allowsAlphaSplitting: 0
    overridden: 0
    ignorePlatformSupport: 0
    androidETC2FallbackOverride: 0
    forceMaximumCompressionQuality_BC6H_BC7: 0
  userData: 
  assetBundleName: 
  assetBundleVariant: 
"""
FOLDER_META = "fileFormatVersion: 2\nguid: {guid}\nfolderAsset: yes\nDefaultImporter:\n  externalObjects: {{}}\n  userData: \n  assetBundleName: \n  assetBundleVariant: \n"


def guid(path):
    return hashlib.md5(("pulsebreak:Assets/_Project/" + path.relative_to(PROJECT).as_posix()).encode()).hexdigest()


def meta(path, srgb=1, kind=0, size=2048, shape=1, convolution=0, wrap_u=0, wrap_v=0, compression=2):
    pathlib.Path(str(path) + ".meta").write_text(META.format(
        guid=guid(path), srgb=srgb, kind=kind, size=size, shape=shape, convolution=convolution,
        wrap_u=wrap_u, wrap_v=wrap_v, compression=compression), newline="\n")


def folder(name):
    path = PROJECT / "Resources" / name
    path.mkdir(parents=True, exist_ok=True)
    pathlib.Path(str(path) + ".meta").write_text(FOLDER_META.format(guid=guid(path)), newline="\n")
    return path


def read_hdr(path):
    """A Radiance picture as linear colour."""
    data = path.read_bytes()
    at = data.index(b"\n\n") + 2
    end = data.index(b"\n", at)
    _, height, _, width = data[at:end].split()
    height, width, at = int(height), int(width), end + 1
    rgbe = np.zeros((height, width, 4), np.uint8)
    for y in range(height):
        assert data[at] == 2 and data[at + 1] == 2, "not run-length encoded"
        at += 4
        for c in range(4):
            x = 0
            while x < width:
                n = data[at]
                if n > 128:
                    rgbe[y, x:x + n - 128, c] = data[at + 1]
                    x, at = x + n - 128, at + 2
                else:
                    rgbe[y, x:x + n, c] = np.frombuffer(data, np.uint8, n, at + 1)
                    x, at = x + n, at + 1 + n
    e = rgbe[..., 3].astype(np.int32)
    return rgbe[..., :3] * np.where(e > 0, np.exp2(e - 136.0), 0)[..., None]


def write_hdr(path, rgb):
    """Radiance, without run-length encoding: any reader takes it when no line looks encoded."""
    peak = rgb.max(2)
    mantissa, exponent = np.frexp(np.maximum(peak, 1e-32))
    scale = np.where(peak > 1e-30, mantissa * 256 / np.maximum(peak, 1e-32), 0)[..., None]
    out = np.concatenate([(rgb * scale).clip(0, 255), (exponent + 128)[..., None]], 2).astype(np.uint8)
    out[out[:, 0, 0] == 2, 0, 0] = 3
    h, w = peak.shape
    path.write_bytes(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y %d +X %d\n" % (h, w) + out.tobytes())


def build_sky(cache):
    out = folder("Sky")
    index = files_of(SKY, cache)
    seen = cache / (SKY + ".jpg")
    if not seen.exists():
        curl(index["tonemapped"]["url"].replace(" ", "%20"), seen)
    Image.open(seen).convert("RGB").resize((4096, 2048), Image.LANCZOS).save(out / "SkyClouds.jpg", quality=90, subsampling=0)
    meta(out / "SkyClouds.jpg", size=4096, wrap_v=1)

    light = cache / (SKY + "_1k.hdr")
    if not light.exists():
        curl(index["hdri"]["1k"]["hdr"]["url"], light)
    # The sun itself is the game's own light, so it is taken out of the reflection: left in, it
    # would light shiny things twice, and through walls. Half size is plenty for a blurry reflection.
    sky = np.minimum(read_hdr(light), 6.0)
    h, w, _ = sky.shape
    write_hdr(out / "SkyLight.hdr", sky.reshape(h // 2, 2, w // 2, 2, 3).mean((1, 3)))
    meta(out / "SkyLight.hdr", srgb=0, size=256, shape=2, convolution=1, wrap_u=1, wrap_v=1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", default=str(HERE / "cache"))
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    cache = pathlib.Path(args.cache)
    cache.mkdir(parents=True, exist_ok=True)
    only = set(filter(None, args.only.split(",")))

    out = folder("Surfaces")
    for name, (asset, size, paint, brightness) in SURFACES.items():
        if only and name not in only:
            continue
        color = color_map(asset, size, paint, brightness, cache)
        color.save(out / f"{name}Color.jpg", quality=86)
        meta(out / f"{name}Color.jpg", size=size)
        normal_map(asset, size, cache).save(out / f"{name}Normal.jpg", quality=86, subsampling=0)
        meta(out / f"{name}Normal.jpg", srgb=0, kind=1, size=size, compression=1)
        mask_map(asset, cache).save(out / f"{name}Mask.png", optimize=True)
        meta(out / f"{name}Mask.png", srgb=0, size=1024)
        print(name, [round((out / f"{name}{k}").stat().st_size / 1e6, 2) for k in ("Color.jpg", "Normal.jpg", "Mask.png")], "MB", flush=True)
    if not only or "Sky" in only:
        build_sky(cache)
        print("Sky done")


if __name__ == "__main__":
    main()
