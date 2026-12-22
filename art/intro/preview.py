"""
Runs the start-up film's own shader code in a browser and saves frames of it, or a video with
its sound, to look at without Unity. Needs node with Playwright, and ffmpeg.

  python3 preview.py OUT.png 0.5 1.2 1.45 2.4        a sheet of those moments
  python3 preview.py OUT.mp4 [WIDTH HEIGHT [FPS]]    the whole film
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
uniform sampler2D _Letters;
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
  page.on('console', m => console.error(m.text()));
  await page.setContent('<canvas id=c></canvas>');
  const problem = await page.evaluate(({ source, width, height }) => {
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
    try {
      const bake = make('void main() { result = Bake(uv); }');
      // The screen's own curve; over the menu's stand-in, a plain slate.
      const film = make('void main() { vec4 c = Film(uv, _Size, _T); vec3 under = mix(vec3(0.02, 0.035, 0.05), vec3(0.05, 0.10, 0.14), uv.y); c.rgb = mix(under, c.rgb, c.a); result = vec4(mix(c.rgb * 12.92, 1.055 * pow(c.rgb, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c.rgb)), 1.0); }');
      const texture = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA16F, 2048, 512);
      for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.LINEAR);
      for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE);
      const target = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, target);
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0);
      gl.viewport(0, 0, 2048, 512); gl.bindVertexArray(gl.createVertexArray());
      // (Not bound to what it is drawing into.)
      gl.bindTexture(gl.TEXTURE_2D, null); gl.useProgram(bake); gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.bindTexture(gl.TEXTURE_2D, texture);
      gl.viewport(0, 0, width, height); gl.useProgram(film);
      const t = gl.getUniformLocation(film, '_T'); gl.uniform2f(gl.getUniformLocation(film, '_Size'), width, height);
      window.draw = time => { gl.uniform1f(t, time); gl.drawArrays(gl.TRIANGLES, 0, 3); return canvas.toDataURL('image/png').slice(22); };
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


def frames(folder, times, width, height, parts=3):
    script = os.path.join(folder, "draw.js")
    with open(script, "w") as f:
        f.write(PAGE)
    running = []
    for part in range(min(parts, len(times))):
        job = os.path.join(folder, "job%d.json" % part)
        with open(job, "w") as f:
            json.dump(dict(source=glsl(), width=width, height=height, times=times, folder=folder, part=part, parts=min(parts, len(times))), f)
        running.append(subprocess.Popen(["node", script, job]))
    if any([p.wait() for p in running]):
        raise SystemExit("the film did not draw")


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
