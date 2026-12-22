"""
The way from the start-up film into the battle: once RECOIL has settled the wall behind its O burns
through, and the camera goes in through the letter. And the way out again at the end.

    python3 push.py in  BATTLE OUT [WIDE HIGH [FROM TO]]
    python3 push.py out BATTLE OUT [WIDE HIGH [FROM TO]]

BATTLE holds that battle shot's finished pictures (0000.png ...), OUT gets a picture for every
sixtieth of a second from FROM up to TO (on the way out, seconds since it began). Everything seen before the wall goes is the game's own shader
(StudioIntro.hlsl), read from the game and only told where the camera is, so it carries straight on
from the film. Needs node with Playwright, like art/intro/preview.py.
"""
import json, math, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "intro"))
import preview

START = 12.70           # the film is left alone up to here
THROUGH = 14.05         # and here the letter is behind
OPENS = 12.90           # the battle's first picture
O = (0.466, 0.0)        # the middle of the O, in the letters' own measure
FPS = 60


def smooth(a, b, t):
    t = min(1.0, max(0.0, (t - a) / (b - a)))
    return t * t * (3 - 2 * t)


def eye(t):
    """Where the camera is: in towards the wall ever faster, coming into line with the O on the way."""
    z = 2.36 - 0.075 * (t - 10.80)
    u = min(1.0, max(0.0, (t - START) / (THROUGH - START)))
    side = smooth(0.0, 0.66, u)
    return O[0] * side, O[1] * side, z + (-0.30 - z) * u ** 2.2


def bars(t):
    """How far the picture has closed in to the battle's wide shape."""
    return 1.0 - (1.0 - 804 / 1080) * smooth(START + .10, START + 1.0, t)


def film():
    """The game's shader with its camera let go, and light coming through the O."""
    text = preview.shader("StudioIntro.hlsl")
    def swap(old, new, times):
        nonlocal text
        assert text.count(old) == times, (old, text.count(old))
        text = text.replace(old, new)
    swap("float3 Camera(float t) { return", "uniform vec4 _Eye;\nuniform vec4 _Glow;\nfloat3 Camera(float t) { if (_Eye.w > 0.5) return _Eye.xyz; return", 1)
    a, b = text.index("float4 Word(float2 p, float t, float pixel)"), text.index("float3 Air(float3 col")
    head, word, rest = text[:a], text[a:b], text[b:]
    for old, new, times in (("float cover = Fill(d, soft);", "float cover = ahead > 0.004 ? Fill(d, soft) : 0.0;", 1),
                            ("float z = 0.0;", "float z = max(0.0, 0.002 - ahead);", 1),
                            ("float3 lit = NIGHT;", "float3 lit = NIGHT + OnSteel(at, normal, eye, float3(0.466, -0.05, -0.62), _Glow.xyz * exp(-9.0 * max(length(at.xy - float2(0.466, 0.0)) - 0.20, 0.0)) * (0.10 + 0.90 * Smooth(0.02, 0.20, -at.z)), 0.5, steel);", 2)):
        assert word.count(old) == times, old
        word = word.replace(old, new)
    return head + word + rest + """
uniform sampler2D _Battle;
uniform vec4 _Way;      // how far burnt through, how tall the picture still is, the battle's size, how bright
uniform vec4 _Dim;      // what is left of the wall, the word, the battle
// A moment on the way in. Linear light.
vec3 Push(vec2 uv, vec2 size, float t)
{
    float wide = size.x / size.y;
    vec2 whole = vec2(wide, 1.0);
    vec2 v = uv * 2.0 - 1.0;
    vec2 p = v * whole;
    float pixel = 2.0 / size.y;
    float corner = 1.0 - 0.38 * Smooth(0.5, 1.9, dot(v, v));
    vec2 speck = uv * size + fract(t * 7.13) * 61.0;
    p += Shake(t - T_SHOT, 0.085) + Shake(t - T_HOME, 0.030);
    vec3 eye = Camera(t);
    vec4 word = Word(p, t, pixel);
    vec3 col = word.xyz * _Dim.y;
    // Is this seen through the O? (A line down the middle of its stroke: whatever is open inside that.)
    vec2 along = p / LENS;
    vec2 off = abs(eye.xy + along * eye.z - vec2(0.466, 0.0));
    float inside = eye.z <= 0.004 ? 1.0 : 1.0 - step(0.0, max(max(off.x - 0.206, off.y - 0.225), (off.x + off.y - 0.375) * 0.7071));
    vec3 shown = Tone(Air(word.w < 1.0 ? mix(Wall(p, t, pixel) * _Dim.x, col, word.w) : col, p, t) * corner);
    shown = Grain(shown, speck, 0.012);
    if (inside > 0.5 && word.w < 1.0)
    {
        // On the wall behind: burnt away from the middle out, its edge white hot.
        vec2 on = eye.xy + along * (eye.z + WALL) - vec2(0.466, 0.0);
        float far = length(on * vec2(1.0, 0.86)) * 3.0 + 0.55 * (Cloud(on * 7.0 + 3.0) - 0.5) + 0.20 * (Noise(on * 46.0) - 0.5);
        float gone = _Way.x > 0.0 ? _Way.x * 2.6 - far - 0.30 : -9.0;
        float hole = Smooth(0.0, 0.035, gone);
        vec2 middle = LENS * (vec2(0.466, 0.0) - eye.xy) / max(eye.z, 0.02);
        vec2 at = (p - middle * Smooth(0.10, 0.8, eye.z)) / (_Way.z * vec2(wide, 804.0 / 1080.0));
        vec3 battle = abs(at.y) < 1.0 && abs(at.x) < 1.0 ? textureLod(_Battle, at * 0.5 + 0.5, 0.0).rgb : vec3(0.0);
        // Too bright to look into at first.
        float glare = exp(-max(gone, 0.0) * 3.0) * _Way.w;
        battle = battle * _Dim.z * (1.0 + 1.2 * _Way.w) + vec3(1.0, 0.62, 0.30) * glare * 1.1;
        vec3 rim = vec3(1.0, 0.36, 0.08) * (3.2 * exp(-abs(gone) * 26.0) + 0.55 * exp(-max(-gone, 0.0) * 5.0)) * step(0.001, _Way.x) * (1.0 - hole * 0.5) * Smooth(0.0, 0.2, _Way.x) * (1.0 - Smooth(0.75, 1.0, _Way.x));
        vec3 wall = mix(shown + rim, battle + rim * 0.6, hole);
        shown = mix(wall, shown, word.w);
    }
    // Light spilling round the letter.
    vec2 o = LENS * (vec2(0.466, 0.0) - eye.xy) / max(eye.z, 0.02);
    shown += vec3(1.0, 0.50, 0.18) * _Glow.w * exp(-length((p - o) * vec2(1.0, 1.0)) * (1.1 + 1.6 * max(eye.z, 0.0)));
    return shown * (abs(v.y) < _Way.y ? 1.0 : 0.0);
}
"""


PAGE = r"""
const { chromium } = require('playwright'); const fs = require('fs');
(async () => {
  const job = JSON.parse(fs.readFileSync(process.argv[2]));
  const browser = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const page = await browser.newPage({ viewport: { width: job.width, height: job.height } });
  page.on('console', m => { if (!m.text().includes('GPU stall')) console.error(m.text()); });
  await page.setContent('<style>body { margin: 0; background: #000; overflow: hidden } canvas { display: block }</style><canvas id=c></canvas>');
  const url = path => 'data:image/' + (path.endsWith('png') ? 'png' : 'jpeg') + ';base64,' + fs.readFileSync(path).toString('base64');
  const pictures = {}; for (const [name, path] of Object.entries(job.pictures)) pictures[name] = url(path);
  const problem = await page.evaluate(async ({ film, width, height, pictures }) => {
    const canvas = document.getElementById('c'); canvas.width = width; canvas.height = height;
    const gl = canvas.getContext('webgl2', { alpha: false, preserveDrawingBuffer: true });
    gl.getExtension('EXT_color_buffer_float'); gl.getExtension('OES_texture_float_linear'); gl.getExtension('EXT_float_blend');
    const vertex = '#version 300 es\nout vec2 uv; void main() { uv = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(uv * 2.0 - 1.0, 0.0, 1.0); }';
    const make = text => { const program = gl.createProgram();
      for (const [kind, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, text]]) { const s = gl.createShader(kind); gl.shaderSource(s, source); gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); gl.attachShader(program, s); }
      gl.linkProgram(program); if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program)); return program; };
    const wrapped = min => { gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, min); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE); };
    const target = (w, h, kind) => { const texture = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, texture); gl.texStorage2D(gl.TEXTURE_2D, 1, kind, w, h); wrapped(gl.LINEAR);
      const frame = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, frame); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, texture, 0); return { texture, frame }; };
    try {
      const bake = make(film + 'void main() { result = Bake(uv); }'), draw = make(film + 'uniform float _Share; void main() { result = vec4(Push(uv, _Size, _T) * _Share, _Share); }');
      const show = make('#version 300 es\nprecision highp float; in vec2 uv; out vec4 result; uniform sampler2D _Sum; void main() { vec3 c = texture(_Sum, uv).rgb; result = vec4(mix(c * 12.92, 1.055 * pow(max(c, 0.0001), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)), 1.0); }');
      gl.bindVertexArray(gl.createVertexArray()); gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
      const names = Object.keys(pictures);
      const load = async (unit, address) => { const image = new Image(); image.src = address; await image.decode(); gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.SRGB8_ALPHA8, gl.RGBA, gl.UNSIGNED_BYTE, image); gl.generateMipmap(gl.TEXTURE_2D); wrapped(gl.LINEAR_MIPMAP_LINEAR); };
      for (let k = 0; k < names.length; k++) await load(k + 2, pictures[names[k]]);
      gl.activeTexture(gl.TEXTURE0);
      const letters = target(4096, 1024, gl.RGBA16F), sum = target(width, height, gl.RGBA32F);
      const set = program => { gl.useProgram(program); const at = name => gl.getUniformLocation(program, name);
        names.forEach((name, k) => gl.uniform1i(at(name), k + 2)); gl.uniform1i(at('_Letters'), 0); gl.uniform1i(at('_Battle'), 1); gl.uniform4f(at('_Dock'), 0, 0, 1, 0); gl.uniform2f(at('_Size'), width, height); return at; };
      gl.bindFramebuffer(gl.FRAMEBUFFER, letters.frame); gl.viewport(0, 0, 4096, 1024); set(bake); gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.viewport(0, 0, width, height);
      window.battle = address => load(1, address);
      window.draw = moments => {
        gl.bindFramebuffer(gl.FRAMEBUFFER, sum.frame); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
        gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, letters.texture);
        const at = set(draw);
        for (const m of moments) { gl.uniform1f(at('_T'), m.t); gl.uniform4f(at('_Eye'), ...m.eye, 1); gl.uniform4f(at('_Way'), ...m.way); gl.uniform4f(at('_Glow'), ...m.glow); gl.uniform4f(at('_Dim'), ...m.dim); gl.uniform1f(at('_Share'), 1 / moments.length); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.finish(); }
        gl.disable(gl.BLEND); gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.bindTexture(gl.TEXTURE_2D, sum.texture); gl.useProgram(show); gl.uniform1i(gl.getUniformLocation(show, '_Sum'), 0); gl.drawArrays(gl.TRIANGLES, 0, 3);
      };
    } catch (e) { return String(e); }
    return '';
  }, { ...job, pictures });
  if (problem) { console.error(problem); process.exit(1); }
  let held = '';
  for (const f of job.frames) {
    if (f.battle !== held) { await page.evaluate(a => window.battle(a), url(f.battle)); held = f.battle; }
    await page.evaluate(m => window.draw(m), f.moments);
    await page.screenshot({ path: f.file });
  }
  await browser.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def moment(t):
    e = eye(t)
    burnt = min(1.0, max(0.0, (t - OPENS) / 0.62))
    burnt = burnt ** 1.25
    size = 1.0 - 0.42 * smooth(0.40, 2.0, e[2])
    glare = 1.0 - smooth(OPENS + 0.15, OPENS + 0.85, t)
    beat = smooth(OPENS - .06, OPENS + 0.16, t) * (1.0 - 0.6 * smooth(OPENS + 0.35, OPENS + 0.9, t)) * (0.86 + 0.14 * math.sin(t * 57) * math.sin(t * 23))
    out = 1.0 - smooth(0.05, 0.35, 0.5 - e[2])
    return dict(t=t, eye=e, dim=[1, 1, 1, 0], way=[burnt, bars(t), size, glare], glow=[1.9 * beat, 1.12 * beat, 0.62 * beat, 0.085 * beat * out * (0.4 + 0.6 * burnt)])


# ---- and out again

BACK = 1.55             # how long the camera takes to come out and stop
LEAVES = 75             # the last shot's picture as it starts
DARK = 2.05             # the lamp over the wall goes out, and only the word is left


def away(s):
    """The same, s seconds into the way out."""
    u = min(1.0, max(0.0, s / BACK))
    far = 2.22 + 0.030 * max(0.0, s - 0.6)
    z = far + (-0.30 - far) * (1.0 - u) ** 2.6
    side = 1.0 - smooth(0.12, 0.95, u)
    seen = 1.0 - smooth(1.15, DARK, s)
    out = s >= DARK
    lamp = (0.05 if s < DARK + .05 else 0.0) if out else 1.0
    tall = 804 / 1080 + (1 - 804 / 1080) * smooth(0.10, 1.25, s)
    beat = 0.45 * seen * (0.88 + 0.12 * math.sin(s * 57) * math.sin(s * 23))
    return dict(t=14.2 + s, eye=(O[0] * side, O[1] * side, z), dim=[lamp, 0.80 if out else 1.0, seen, 0], way=[1.0, tall, 1.0 - 0.42 * smooth(0.40, 2.0, z), 0.0],
                glow=[1.9 * beat, 1.12 * beat, 0.62 * beat, 0.05 * beat * (1.0 - smooth(0.05, 0.35, 0.5 - z))])


def draw(battle, out, times, wide, high, parts=2, back=False):
    """times: [(picture's name, moment)]."""
    os.makedirs(out, exist_ok=True)
    many = len([f for f in os.listdir(battle) if f.endswith(".png")])
    text = preview.HEAD + film()
    jobs = []
    with tempfile.TemporaryDirectory() as folder:
        script = os.path.join(folder, "push.js")
        open(script, "w").write(PAGE)
        frames = []
        for name, t in times:
            if back:
                u, k, what = 1.0 - t / BACK, LEAVES + int(t * 30 + 1e-6), away
                u = max(u, 0.0) ** .8
            else:
                u, k, what = (t - START) / (THROUGH - START), int((t - OPENS) * 30 + 1e-6), moment
            subs = 1 if u < .25 else 4 if u < .6 else 8 if u < 1.02 else 1
            frames.append(dict(file=os.path.join(out, name), battle=os.path.join(battle, "%04d.png" % max(0, min(many - 1, k))), moments=[what(t + s / subs * .6 / FPS) for s in range(subs)]))
        for part in range(min(parts, len(frames))):
            job = os.path.join(folder, "job%d.json" % part)
            json.dump(dict(film=text, width=wide, height=high, frames=frames[part::parts],
                           pictures={k: os.path.join(preview.RESOURCES, "UI", preview.FILES[k]) for k in ("_Guns", "_Guns2", "_Mark")}), open(job, "w"))
            jobs.append(subprocess.Popen(["node", script, job]))
        if any([j.wait() for j in jobs]): raise SystemExit("the way through did not draw")


if __name__ == "__main__":
    way, battle, out = sys.argv[1:4]
    wide, high = (int(v) for v in sys.argv[4:6]) if len(sys.argv) > 5 else (1920, 1080)
    a, b = (float(v) for v in sys.argv[6:8]) if len(sys.argv) > 7 else (START, THROUGH + .05) if way == "in" else (0, 4.6)
    first, last = round(a * FPS), round(b * FPS)
    draw(battle, out, [("%05d.png" % k, k / FPS) for k in range(first, last)], wide, high, back=way == "out")
