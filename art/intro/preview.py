"""
Runs the start-up film's own shader code in a browser and saves frames of it, or a video with
its sound, to look at without Unity. Needs node with Playwright, and ffmpeg.

  python3 preview.py OUT.png 0.5 1.2 1.45 2.4        a sheet of those moments
  python3 preview.py OUT.mp4 [WIDTH HEIGHT [FPS]]    the whole film

The menu it ends on here is a stand-in: the game's own backdrop and title, with the rest sketched.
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
#define MARKS(at, lod) textureLod(_Mark, at, lod)
#define DOCK _Dock
uniform sampler2D _Letters;
uniform sampler2D _Guns;
uniform sampler2D _Mark;
uniform sampler2D _Menu;
uniform vec4 _Dock;
uniform float _T;
uniform vec2 _Size;
in vec2 uv;
out vec4 result;
"""


def glsl():
    text = open(os.path.join(RESOURCES, "Shaders", "StudioIntro.hlsl")).read()
    letters = open(os.path.join(RESOURCES, "Shaders", "StudioIntroLetters.hlsl")).read()
    letters = re.sub(r"static const float4 EDGES\[(\d+)\] =\s*\{(.*?)\};", r"const vec4 EDGES[\1] = vec4[\1](\2);", letters, flags=re.S)
    text = text.replace('#include "StudioIntroLetters.hlsl"', letters)
    return HEAD + re.sub(r"\bstatic const\b", "const", text)


PAGE = r"""
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const job = JSON.parse(fs.readFileSync(process.argv[2]));
  const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const page = await browser.newPage();
  page.on('console', m => { if (!m.text().includes('GPU stall')) console.error(m.text()); });
  await page.setContent('<canvas id=c></canvas>');
  const url = (path, kind) => path && fs.existsSync(path) ? 'data:image/' + kind + ';base64,' + fs.readFileSync(path).toString('base64') : '';
  job.pictures = [url(job.guns, 'jpeg'), url(job.mark, 'png'), url(job.menu, 'png')];
  const problem = await page.evaluate(async ({ source, width, height, pictures, dock, title }) => {
    const canvas = document.getElementById('c'); canvas.width = width; canvas.height = height;
    const gl = canvas.getContext('webgl2', { alpha: true, premultipliedAlpha: false, preserveDrawingBuffer: true });
    if (!gl) return 'no webgl2';
    gl.getExtension('EXT_color_buffer_float'); gl.getExtension('OES_texture_float_linear');
    const vertex = '#version 300 es\nout vec2 uv; void main() { uv = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(uv * 2.0 - 1.0, 0.0, 1.0); }';
    const make = main => {
      const program = gl.createProgram();
      for (const [kind, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, source + main]]) {
        const s = gl.createShader(kind); gl.shaderSource(s, text); gl.compileShader(s);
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
    try {
      const bake = make('void main() { result = Bake(uv); }');
      // The screen's own curve, over the menu.
      const curve = 'vec3 Screen(vec3 c) { return mix(c * 12.92, 1.055 * pow(max(c, 0.0001), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }\n';
      const film = make(curve + (title ? 'void main() { vec4 c = Title(uv, _Size.y); result = vec4(Screen(c.rgb), c.a); }'
        : 'void main() { vec4 c = Film(uv, _Size, _T); result = vec4(Screen(mix(texture(_Menu, uv).rgb, c.rgb, c.a)), 1.0); }'));
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
      for (let k = 0; k < 3; k++) {
        gl.activeTexture(gl.TEXTURE1 + k); gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
        if (pictures[k]) {
          const image = new Image(); image.src = pictures[k]; await image.decode();
          gl.texImage2D(gl.TEXTURE_2D, 0, gl.SRGB8_ALPHA8, gl.RGBA, gl.UNSIGNED_BYTE, image);
        } else gl.texImage2D(gl.TEXTURE_2D, 0, gl.SRGB8_ALPHA8, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([5, 8, 12, 255]));
        gl.generateMipmap(gl.TEXTURE_2D); wrapped(gl.LINEAR_MIPMAP_LINEAR, gl.LINEAR);
      }
      gl.activeTexture(gl.TEXTURE0);
      const texture = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA16F, 2048, 512); wrapped(gl.LINEAR, gl.LINEAR);
      const target = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, target);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
      gl.viewport(0, 0, 2048, 512); gl.bindVertexArray(gl.createVertexArray());
      // (Not bound to what it is drawing into.)
      gl.bindTexture(gl.TEXTURE_2D, null); gl.useProgram(bake); gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.viewport(0, 0, width, height); gl.useProgram(film);
      ['_Guns', '_Mark', '_Menu'].forEach((name, k) => gl.uniform1i(gl.getUniformLocation(film, name), k + 1));
      gl.uniform4f(gl.getUniformLocation(film, '_Dock'), ...dock);
      const t = gl.getUniformLocation(film, '_T'); gl.uniform2f(gl.getUniformLocation(film, '_Size'), width, height);
      window.draw = time => { gl.uniform1f(t, time); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.drawArrays(gl.TRIANGLES, 0, 3); return canvas.toDataURL('image/png').slice(22); };
    } catch (e) { return String(e); }
    return '';
  }, job);
  if (problem) { console.error(problem); process.exit(1); }
  const from = job.part || 0, of = job.parts || 1;
  for (let k = from; k < job.times.length; k += of)
    fs.writeFileSync(job.folder + '/' + String(k).padStart(4, '0') + '.png', Buffer.from(await page.evaluate(time => window.draw(time), job.times[k]), 'base64'));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
"""

# The home page, near enough: its sizes are DuelUi.cs's, at a screen 1080 high.
MENU = """
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const [, , out, backdrop, mark, width, height] = process.argv;
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: Math.round(1080 * width / height), height: 1080 }, deviceScaleFactor: height / 1080 });
  const url = path => 'data:image/png;base64,' + fs.readFileSync(path).toString('base64');
  const button = (name, about, first) => `<div class="b ${first ? 'f' : ''}"><b>${name}</b><i>${about}</i></div>`;
  await page.setContent(`<style>* { margin: 0; box-sizing: border-box } body { height: 1080px; background: #05080c url(${url(backdrop)}) center/cover; font: 16px 'DejaVu Sans', sans-serif; color: #f0f4fa }
    .top { height: 72px; padding: 24px 48px; font-weight: bold; letter-spacing: 6px } .home { position: absolute; left: 6%; top: 72px; bottom: 44px; width: 480px; display: flex; flex-direction: column; justify-content: center }
    #m { width: 480px; height: 105px; margin-bottom: 4px } .bar { width: 160px; height: 5px; background: #38c6ff } .tag { color: #38c6ff; font: bold 14px 'DejaVu Sans'; letter-spacing: 6px; margin: 14px 0 26px }
    .b { height: 74px; margin-bottom: 8px; padding: 14px 24px; background: #0a0f17cc; border-left: 3px solid #ffffff22 } .f { background: #38c6ff; color: #061016 } .b b { display: block; font-size: 20px; letter-spacing: 3px } .b i { font: 13px 'DejaVu Sans'; opacity: .65 }
    .foot { position: absolute; left: 0; right: 0; bottom: 0; height: 44px; background: #0006; border-top: 1px solid #fff1 }</style>
    <div class=top>RECOIL</div><div class=home><img id=m src="${mark ? url(mark) : ''}"><div class=bar></div><div class=tag>FAST  ·  FAIR  ·  RELENTLESS</div>
    ${button('PLAY', 'Quick match, ranked or a private game', 1)}${button('CUSTOMIZE', 'Loadouts, attachments and your look')}${button('FIRING RANGE', 'Warm up on targets at every distance')}${button('SETTINGS', 'Controls, video, audio and gameplay')}${button('QUIT', 'Back to the desktop')}</div><div class=foot></div>`);
  const at = await page.evaluate(() => { const r = document.getElementById('m').getBoundingClientRect(); document.getElementById('m').style.visibility = 'hidden'; return [r.x / innerWidth, r.y / innerHeight, r.width / innerWidth, r.height / innerHeight]; });
  await page.screenshot({ path: out });
  console.log(JSON.stringify(at));
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
"""
MARK, GUNS = os.path.join(RESOURCES, "UI", "RecoilWordmark.png"), os.path.join(RESOURCES, "UI", "IntroGuns.jpg")


def menu(folder, width, height):
    """A picture of the menu without its title, and where the title goes (as the shader's DOCK)."""
    if not os.path.exists(MARK):
        return "", [0.5, 0.5, 0.5, 0]
    script, out = os.path.join(folder, "menu.js"), os.path.join(folder, "menu.png")
    with open(script, "w") as f:
        f.write(MENU)
    said = subprocess.run(["node", script, out, os.path.join(RESOURCES, "UI", "MenuBackdrop.png"), MARK, str(width), str(height)], check=True, capture_output=True, text=True).stdout
    x, y, w, h = json.loads(said)
    return out, [x + w / 2, 1 - (y + h / 2), w, 1]


def frames(folder, times, width, height, parts=3, title=False):
    script = os.path.join(folder, "draw.js")
    with open(script, "w") as f:
        f.write(PAGE)
    behind, dock = ("", [0, 0, 1, 0]) if title else menu(folder, width, height)
    running = []
    for part in range(min(parts, len(times))):
        job = os.path.join(folder, "job%d.json" % part)
        with open(job, "w") as f:
            json.dump(dict(source=glsl(), width=width, height=height, times=times, folder=folder, part=part, parts=min(parts, len(times)),
                           guns=GUNS, mark=MARK, menu=behind, dock=dock, title=title), f)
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
    with tempfile.TemporaryDirectory() as folder:
        if out.endswith(".mp4"):
            size = [int(v) for v in sys.argv[2:]] or [1280, 720]
            width, height, fps = size[0], size[1], size[2] if len(size) > 2 else 60
            sys.path.insert(0, HERE)
            from build_intro import END
            frames(folder, [k / fps for k in range(int(END * fps) + 1)], width, height)
            sound = os.path.join(RESOURCES, "Audio", "Intro.ogg")
            command = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", os.path.join(folder, "%04d.png")]
            if os.path.exists(sound):
                command += ["-i", sound, "-c:a", "aac", "-b:a", "192k"]
            subprocess.run(command + ["-c:v", "libx264", "-crf", "17", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], check=True)
        else:
            times = [float(v) for v in sys.argv[2:]]
            frames(folder, times, 960, 540)
            across = 2 if len(times) < 7 else 3
            down = -(-len(times) // across)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(folder, "%04d.png"), "-vf", "tile=%dx%d" % (across, down), "-frames:v", "1", out], check=True)
    print("wrote", out)


if __name__ == "__main__":
    main()
