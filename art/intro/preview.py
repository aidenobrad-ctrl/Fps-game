"""
Runs the start-up film's own shader code, and the menu's room's, in a browser and saves frames of
it, or a video with its sound, to look at without Unity. Needs node with Playwright, and ffmpeg.

  python3 preview.py OUT.png 0.5 1.2 1.45 2.4        a sheet of those moments
  python3 preview.py OUT.png 99 [WIDTH HEIGHT]       the menu, once the film is over (99 + seconds)
  python3 preview.py OUT.mp4 [WIDTH HEIGHT [FPS [FROM TO]]]    the whole film, or a piece of it

The menu's words and buttons here are a stand-in, art/menu/menu.html.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
RESOURCES = os.path.join(HERE, "..", "..", "game", "Assets", "_Project", "Resources")

HEAD = """#version 300 es
precision highp float;
precision highp int;
#define float2 vec2
#define float3 vec3
#define float4 vec4
#define lerp mix
#define frac fract
#define atan2(y, x) atan(y, x)
#define LOOP
#define SDF(at) textureLod(_Letters, at, 0.0)
#define GUNS(at, lod) textureLod(_Guns, at, lod)
#define GUNS2(at, lod) textureLod(_Guns2, at, lod)
#define MARKS(at, lod) textureLod(_Mark, at, lod)
#define DOCK _Dock
uniform sampler2D _Letters;
uniform sampler2D _Guns;
uniform sampler2D _Guns2;
uniform sampler2D _Mark;
uniform sampler2D _Menu;
uniform vec4 _Dock;
uniform float _T;
uniform vec2 _Size;
in vec2 uv;
out vec4 result;
"""


ROOM = """
#define ROOM0(at, lod) textureLod(_Room0, at, lod).rgb
#define ROOM1(at, lod) textureLod(_Room1, at, lod).rgb
#define ROOM2(at, lod) textureLod(_Room2, at, lod).rgb
#define ROOM3(at, lod) textureLod(_Room3, at, lod).rgb
#define PAIRS(at, lod) textureLod(_Pair, at, lod).rgb
#define LEADERS(at, lod) textureLod(_Leader, at, lod).rgb
#define MASK(at, lod) textureLod(_Mask, at, lod).rgb
#define CAMERA _Camera
#define SWAY _Sway
uniform sampler2D _Room0;
uniform sampler2D _Room1;
uniform sampler2D _Room2;
uniform sampler2D _Room3;
uniform sampler2D _Pair;
uniform sampler2D _Leader;
uniform sampler2D _Mask;
uniform vec4 _Camera;
uniform vec4 _Sway;
"""


def shader(name):
    """One of the game's shader files, with what it includes, as GLSL."""
    text = open(os.path.join(RESOURCES, "Shaders", name)).read()
    text = re.sub(r'#include "(\w+\.hlsl)"', lambda m: shader(m.group(1)), text)
    text = re.sub(r"static const float(\d) (\w+)\[(\d+)\] =\s*\{(.*?)\};", r"const vec\1 \2[\3] = vec\1[\3](\4);", text, flags=re.S)
    return re.sub(r"\bstatic const\b", "const", text)


PAGE = r"""
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const job = JSON.parse(fs.readFileSync(process.argv[2]));
  const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const page = await browser.newPage({ viewport: { width: job.width, height: job.height } });
  page.on('console', m => { if (!m.text().includes('GPU stall')) console.error(m.text()); });
  const url = (path, kind) => path && fs.existsSync(path) ? 'data:' + kind + ';base64,' + fs.readFileSync(path).toString('base64') : '';
  const faces = [['BarlowCondensed', 700, 'BarlowCondensed-Bold'], ['BarlowCondensed', 600, 'BarlowCondensed-SemiBold'], ['Barlow', 500, 'Barlow-Medium']]
    .map(([name, weight, file]) => `@font-face { font-family: ${name}; font-weight: ${weight}; src: url(${url(job.fonts + '/' + file + '.ttf', 'font/ttf')}) }`).join('\n');
  await page.setContent(`<style>${faces} body { margin: 0; background: #000; overflow: hidden } canvas { display: block }</style><canvas id=c></canvas>` + fs.readFileSync(job.menu, 'utf8'));
  await page.evaluate(() => document.fonts.ready);
  const pictures = {};
  for (const [name, path] of Object.entries(job.pictures)) pictures[name] = url(path, path.endsWith('png') ? 'image/png' : 'image/jpeg');
  const problem = await page.evaluate(async ({ film, room, width, height, pictures, title, offstage, end }) => {
    const ui = document.getElementById('ui'), scale = height / 1080;
    ui.style.width = width / scale + 'px'; ui.style.transform = `scale(${scale})`;
    const word = document.getElementById('m').getBoundingClientRect();
    if (pictures._Mark) document.getElementById('m').style.background = `url(${pictures._Mark}) 0 0 / 100% 100%`;
    const dock = title ? [0, 0, 1, 0] : [(word.x + word.width / 2) / width, 1 - (word.y + word.height / 2) / height, word.width / width, 1];
    // What slides in as the film lands, and what the film itself puts there.
    window.ui = t => {
      document.getElementById('m').style.visibility = t < end ? 'hidden' : 'visible';
      const ease = x => 1 - (1 - x) ** 3;
      document.querySelectorAll('#ui .go').forEach((e, k) => { e.style.transform = `translateX(${-820 * (1 - ease(Math.min(1, Math.max(0, (t - offstage - k * 0.06) / 0.45))))}px)`; });
      for (const [name, by] of [['.top', -120], ['.side', 420], ['.foot', 80]]) {
        const away = by * (1 - ease(Math.min(1, Math.max(0, (t - offstage - 0.25) / 0.45))));
        document.querySelector('#ui ' + name).style.transform = name === '.side' ? `translateX(${away}px)` : `translateY(${away}px)`;
      }
    };
    const canvas = document.getElementById('c'); canvas.width = width; canvas.height = height;
    const gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: false, preserveDrawingBuffer: true });
    if (!gl) return 'no webgl2';
    gl.getExtension('EXT_color_buffer_float'); gl.getExtension('OES_texture_float_linear');
    const vertex = '#version 300 es\nout vec2 uv; void main() { uv = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(uv * 2.0 - 1.0, 0.0, 1.0); }';
    const make = text => {
      const program = gl.createProgram();
      for (const [kind, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, text]]) {
        const s = gl.createShader(kind); gl.shaderSource(s, source); gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
        gl.attachShader(program, s);
      }
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program));
      return program;
    };
    const wrapped = (min, mag) => {
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, min); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, mag);
      for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE);
    };
    const target = (w, h) => {
      const texture = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA16F, w, h); wrapped(gl.LINEAR, gl.LINEAR);
      const frame = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, frame);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0); gl.bindTexture(gl.TEXTURE_2D, null);
      return { texture, frame, w, h };
    };
    try {
      // The screen's own curve, over the menu.
      const curve = 'vec3 Screen(vec3 c) { return mix(c * 12.92, 1.055 * pow(max(c, 0.0001), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }\n';
      const bake = make(film + 'void main() { result = Bake(uv); }');
      const draw = make(film + curve + (title ? 'void main() { vec4 c = Title(uv, _Size.y); result = vec4(Screen(c.rgb), c.a); }'
        : `void main() { vec3 m = textureLod(_Menu, uv, 0.0).rgb; if (_T >= ${end.toFixed(4)}) { result = vec4(Screen(m), 1.0); return; } vec4 c = Film(uv, _Size, _T); result = vec4(Screen(mix(m, c.rgb, c.a)), 1.0); }`));
      const behind = title ? null : make(room + 'void main() { result = vec4(Room(uv, _Size, _T, _Clock), 1.0); }');
      gl.bindVertexArray(gl.createVertexArray());
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
      const names = Object.keys(pictures);
      const sharpest = gl.getExtension('EXT_texture_filter_anisotropic');
      for (let k = 0; k < names.length; k++) {
        gl.activeTexture(gl.TEXTURE2 + k); gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
        if (pictures[names[k]]) {
          const image = new Image(); image.src = pictures[names[k]]; await image.decode();
          gl.texImage2D(gl.TEXTURE_2D, 0, names[k] === '_Mask' ? gl.RGBA : gl.SRGB8_ALPHA8, gl.RGBA, gl.UNSIGNED_BYTE, image);
        } else gl.texImage2D(gl.TEXTURE_2D, 0, gl.SRGB8_ALPHA8, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([0, 0, 0, 255]));
        gl.generateMipmap(gl.TEXTURE_2D); wrapped(gl.LINEAR_MIPMAP_LINEAR, gl.LINEAR);
      }
      gl.activeTexture(gl.TEXTURE0);
      const letters = target(2048, 512), menu = target(width, height);
      const set = program => {
        gl.useProgram(program);
        const at = name => gl.getUniformLocation(program, name);
        names.forEach((name, k) => gl.uniform1i(at(name), k + 2));
        gl.uniform1i(at('_Letters'), 0); gl.uniform1i(at('_Menu'), 1);
        gl.uniform4f(at('_Dock'), ...dock); gl.uniform2f(at('_Size'), width, height);
        return at;
      };
      gl.bindFramebuffer(gl.FRAMEBUFFER, letters.frame); gl.viewport(0, 0, 2048, 512); set(bake); gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.viewport(0, 0, width, height);
      window.draw = (time, camera, sway) => {
        if (behind && time > end - 3) {
          gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, null);
          gl.bindFramebuffer(gl.FRAMEBUFFER, menu.frame);
          const at = set(behind);
          gl.uniform1f(at('_T'), time); gl.uniform1f(at('_Clock'), time);
          gl.uniform4f(at('_Camera'), ...camera); gl.uniform4f(at('_Sway'), ...sway);
          gl.drawArrays(gl.TRIANGLES, 0, 3);
        }
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, letters.texture);
        gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, menu.texture);
        const at = set(draw); gl.uniform1f(at('_T'), time);
        gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.drawArrays(gl.TRIANGLES, 0, 3);
      };
    } catch (e) { return String(e); }
    return '';
  }, { ...job, pictures });
  if (problem) { console.error(problem); process.exit(1); }
  const from = job.part || 0, of = job.parts || 1;
  for (let k = from; k < job.times.length; k += of) {
    const t = job.times[k], file = job.folder + '/' + String(k).padStart(4, '0') + '.png';
    await page.evaluate(([t, camera, sway]) => { window.ui(t); window.draw(t, camera, sway); }, [t, job.camera, job.sway]);
    if (job.title) fs.writeFileSync(file, Buffer.from(await page.evaluate(() => document.getElementById('c').toDataURL('image/png').slice(22)), 'base64'));
    else await page.screenshot({ path: file });
  }
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
"""
MARK = os.path.join(RESOURCES, "UI", "RecoilWordmark.png")
FILES = {"_Guns": "IntroGuns.jpg", "_Guns2": "IntroGuns2.jpg", "_Mark": "RecoilWordmark.png", "_Room0": "Room0.jpg", "_Room1": "Room1.jpg", "_Room2": "Room2.jpg", "_Room3": "Room3.jpg",
         "_Pair": "RoomPair.jpg", "_Leader": "RoomLeader.jpg", "_Mask": "RoomMask.png"}
# How long before the film's end the menu's buttons start to slide in (StudioIntro.Arrives).
ARRIVES = 0.55


def frames(folder, times, width, height, parts=3, title=False, camera=(0, 0, 0, 0), sway=(0, 0, 1, 0)):
    from build_intro import END
    script = os.path.join(folder, "draw.js")
    with open(script, "w") as f:
        f.write(PAGE)
    running = []
    for part in range(min(parts, len(times))):
        job = os.path.join(folder, "job%d.json" % part)
        with open(job, "w") as f:
            json.dump(dict(film=HEAD + shader("StudioIntro.hlsl"), room=HEAD + "uniform float _Clock;\n" + ROOM + shader("MenuRoom.hlsl"), width=width, height=height, times=times, folder=folder,
                           part=part, parts=min(parts, len(times)), pictures={k: os.path.join(RESOURCES, "UI", v) for k, v in FILES.items()}, title=title,
                           fonts=os.path.join(RESOURCES, "Fonts"), menu=os.path.join(HERE, "..", "menu", "menu.html"), end=END, offstage=END - ARRIVES,
                           camera=camera, sway=sway), f)
        running.append(subprocess.Popen(["node", script, job]))
    if any([p.wait() for p in running]):
        raise SystemExit("the film did not draw")


def title():
    """The word as the film leaves it, on nothing: the menu's title."""
    import numpy as np
    from PIL import Image
    with tempfile.TemporaryDirectory() as folder:
        frames(folder, [0.0], 4096, 896, title=True)
        big = np.asarray(Image.open(os.path.join(folder, "0000.png")).convert("RGBA")).astype(float) / 255
    # Made smaller in light, not in numbers, and with nothing of the empty parts mixed into the edges.
    light = np.where(big[..., :3] <= 0.04045, big[..., :3] / 12.92, ((big[..., :3] + 0.055) / 1.055) ** 2.4)
    alpha = big[..., 3:]
    small = lambda x: x.reshape(224, 4, 1024, 4, -1).mean(axis=(1, 3))
    a = small(alpha)
    colour = small(light * alpha) / np.maximum(a, 1e-4)
    # Past the edge the colour carries on, so no dark line shows when the picture is drawn at another size.
    solid = a[..., 0] > 0.02
    for _ in range(6):
        near = sum(np.roll(np.roll(np.where(solid[..., None], colour, 0), dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1))
        count = sum(np.roll(np.roll(solid.astype(float), dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1))
        grow = ~solid & (count > 0)
        colour[grow] = near[grow] / count[grow][:, None]
        solid |= grow
    colour = np.where(colour <= 0.0031308, colour * 12.92, 1.055 * np.maximum(colour, 1e-9) ** (1 / 2.4) - 0.055)
    Image.fromarray((np.clip(np.dstack([colour, a]), 0, 1) * 255 + 0.5).astype(np.uint8), "RGBA").save(MARK, optimize=True)
    print("wrote", MARK)


def main():
    out = sys.argv[1]
    sys.path.insert(0, HERE)
    with tempfile.TemporaryDirectory() as folder:
        if out.endswith(".mp4"):
            given = [float(v) for v in sys.argv[2:]]
            width, height = (int(v) for v in given[:2]) if len(given) > 1 else (1280, 720)
            fps = given[2] if len(given) > 2 else 60
            from build_intro import END
            start, stop = given[3:5] if len(given) > 4 else (0, END)
            frames(folder, [start + k / fps for k in range(int((stop - start) * fps) + 1)], width, height)
            sound = os.path.join(RESOURCES, "Audio", "Intro.ogg")
            command = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", os.path.join(folder, "%04d.png")]
            if os.path.exists(sound):
                command += ["-ss", str(start), "-t", str(stop - start), "-i", sound, "-c:a", "aac", "-b:a", "192k"]
            subprocess.run(command + ["-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], check=True)
        elif float(sys.argv[2]) >= 99:
            size = [int(v) for v in sys.argv[3:5]] or [1920, 1080]
            frames(folder, [float(sys.argv[2])], *size, camera=[float(v) for v in sys.argv[5:9]] or (0, 0, 0, 0), sway=[float(v) for v in sys.argv[9:13]] or (0, 0, 1, 0))
            os.replace(os.path.join(folder, "0000.png"), out)
        else:
            times = [float(v) for v in sys.argv[2:]]
            frames(folder, times, 960, 540)
            across = 2 if len(times) < 7 else 3
            down = -(-len(times) // across)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(folder, "%04d.png"), "-vf", "tile=%dx%d" % (across, down), "-frames:v", "1", out], check=True)
    print("wrote", out)


if __name__ == "__main__":
    main()
