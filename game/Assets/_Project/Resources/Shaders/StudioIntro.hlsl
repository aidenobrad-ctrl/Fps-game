// The start-up film, drawn point by point: in the dark, NXTBIT GAMES PRESENTS; a wait; a shot,
// and RECOIL; then through the O of RECOIL into the menu. StudioIntro.shader has the two passes that call it: Bake
// writes how far every point is from each line of letters into a texture, once, and Film draws
// a moment of the film from that.
//
// Kept to what HLSL and GLSL have in common, so art/intro/preview.py can run this very file in
// a browser and save the film as a video: no implicit widening of a number to a vector, no
// saturate on the left of an assignment, textures only through SDF().

#include "StudioIntroLetters.hlsl"

// ---------------------------------------------------------------------------- the letters' distances

float2 EdgeRange(float2 p, int from, int to)
{
    // How far to the nearest edge, squared, and on which side of the outline.
    float best = 100.0;
    float side = 1.0;
    LOOP for (int k = from; k < to; k++)
    {
        float4 e = EDGES[k];
        float2 along = e.zw - e.xy;
        float2 off = p - e.xy;
        float2 gap = off - along * clamp(dot(off, along) / dot(along, along), 0.0, 1.0);
        best = min(best, dot(gap, gap));
        // Crossing outlines to the right: an odd number of times from inside.
        if ((e.y > p.y) != (e.w > p.y))
        {
            float cross_x = e.x + along.x * (p.y - e.y) / along.y;
            if (cross_x > p.x) side = -side;
        }
    }
    return float2(best, side);
}

float4 Bake(float2 uv)
{
    float2 p = (uv - 0.5) * float2(4.0, 1.0);
    float2 a = EdgeRange(p, 0, EDGES_NXT);
    float2 b = EdgeRange(p, EDGES_NXT, EDGES_BIT);
    float2 c = EdgeRange(p, EDGES_BIT, EDGES_TITLE);
    float2 d = EdgeRange(p, EDGES_TITLE, EDGES_LINE);
    return float4(a.y * sqrt(a.x), b.y * sqrt(b.x), c.y * sqrt(c.x), d.y * sqrt(d.x));
}

// Distances at a point of the letters' box (4 wide, 1 high), and a fair guess outside it:
// NXT, BIT, RECOIL, GAMES PRESENTS. Negative inside a letter.
float4 Letters(float2 q)
{
    float2 c = clamp(q, float2(-1.996, -0.496), float2(1.996, 0.496));
    float4 d = SDF(c * float2(0.25, 1.0) + 0.5);
    float beyond = length(q - c);
    return d + float4(beyond, beyond, beyond, beyond);
}

// ---------------------------------------------------------------------------- odds and ends

float Hash1(float n)
{
    float h = frac(n * 0.1031);
    h *= h + 33.33;
    h *= h + h;
    return frac(h);
}

float Hash2(float2 p)
{
    float3 q = frac(float3(p.x, p.y, p.x) * 0.1031);
    q += dot(q, q.yzx + 33.33) * float3(1.0, 1.0, 1.0);
    return frac((q.x + q.y) * q.z);
}

float Noise(float2 p)
{
    float2 i = floor(p);
    float2 f = p - i;
    f = f * f * (3.0 - 2.0 * f);
    float a = lerp(Hash2(i), Hash2(i + float2(1.0, 0.0)), f.x);
    float b = lerp(Hash2(i + float2(0.0, 1.0)), Hash2(i + float2(1.0, 1.0)), f.x);
    return lerp(a, b, f.y);
}

float Cloud(float2 p)
{
    float sum = 0.0;
    float size = 0.5;
    LOOP for (int k = 0; k < 4; k++)
    {
        sum += Noise(p) * size;
        p = float2(p.x * 1.6 - p.y * 1.2, p.x * 1.2 + p.y * 1.6) + 7.3;
        size *= 0.5;
    }
    return sum;
}

float2 Turn(float2 p, float angle)
{
    float c = cos(angle);
    float s = sin(angle);
    return float2(p.x * c - p.y * s, p.x * s + p.y * c);
}

float Square(float x) { return x * x; }

// 0 before a, 1 after b.
float Ramp(float a, float b, float t) { return clamp((t - a) / (b - a), 0.0, 1.0); }

float Smooth(float a, float b, float t)
{
    float x = Ramp(a, b, t);
    return x * x * (3.0 - 2.0 * x);
}

// Inside a shape whose edge is one pixel soft.
float Fill(float d, float pixel) { return clamp(0.5 - d / pixel, 0.0, 1.0); }

static const float3 PALE = float3(0.84, 0.92, 1.0);
static const float3 FIRE = float3(1.0, 0.36, 0.07);
static const float3 CYAN = float3(0.02, 0.50, 0.78);

// How hard the picture shakes, and where to, some time after a blow.
float2 Shake(float t, float strength)
{
    if (t < 0.0) return float2(0.0, 0.0);
    float fade = strength * exp(-t * 6.5);
    return float2(sin(t * 83.0) + 0.6 * sin(t * 131.0 + 1.3), cos(t * 97.0 + 0.6) + 0.6 * sin(t * 149.0)) * fade * 0.6;
}

// Solid letters lit from above: a face with a soft sheen, cut edges that catch the light.
float3 Metal(float2 q, float d, float2 slope, float3 colour, float bevel, float sweep, float3 rim)
{
    float edge = Smooth(-bevel, 0.0, d);
    float3 normal = normalize(float3(slope * edge * 1.5, 1.0));
    float3 light = normalize(float3(-0.35, 0.85, 0.75));
    float facing = clamp(dot(normal, light), 0.0, 1.0);
    // What the metal mirrors: a dark floor, a bright line at the horizon, a paler sky.
    float up = q.y * 1.7 + normal.y * 1.15 + normal.x * 0.12;
    float mirror = 0.20 + 0.55 * Smooth(-0.25, 0.75, up) + 0.55 * exp(-Square((up - 0.03) * 9.0)) - 0.16 * Smooth(-0.15, 0.0, up) * (1.0 - Smooth(0.0, 0.12, up));
    float brushed = 0.95 + 0.05 * Noise(float2(q.x * 7.0, q.y * 260.0));
    float3 lit = colour * (0.22 + 0.80 * facing) * (0.42 + 0.95 * mirror) * brushed * lerp(0.62, 1.18, Smooth(-0.27, 0.27, q.y));
    float glint = pow(clamp(dot(normal, normalize(light + float3(0.0, 0.0, 1.0))), 0.0, 1.0), 40.0) * edge;
    lit += (colour * 0.4 + 0.6 * PALE) * glint * 0.55;
    // The band of light that crosses them.
    float band = exp(-Square((q.x + q.y * 0.55 - sweep) * 8.5));
    lit += (colour + PALE * 0.55) * band * (0.55 + 1.6 * edge);
    // A bright hairline along the cut.
    lit += rim * exp(-Square((d + 0.004) / 0.0055)) * (0.55 + 0.45 * normal.y);
    return lit;
}

// Bits of light thrown out from the middle, falling as they fade.
float3 Sparks(float2 p, float t, float seed, float3 hot, float3 cool, float wide)
{
    float3 sum = float3(0.0, 0.0, 0.0);
    if (t < 0.0 || t > 1.7) return sum;
    LOOP for (int k = 0; k < 40; k++)
    {
        float id = float(k) + seed;
        float a = Hash1(id * 1.7 + 0.31) * 6.28318;
        float speed = 0.7 + 3.4 * Square(Hash1(id * 3.1 + 5.7));
        float life = 0.35 + 1.25 * Hash1(id * 5.3 + 2.9);
        if (t < life)
        {
            float2 heading = float2(cos(a) * wide, sin(a) * 0.62 + 0.14);
            // Slowed by the air: where it is now, and a moment ago.
            float now_ = (1.0 - exp(-t * 3.1)) / 3.1;
            float before = (1.0 - exp(-max(t - 0.020 - 0.03 * life, 0.0) * 3.1)) / 3.1;
            float2 head = heading * speed * now_ + float2(0.0, -0.55 * t * t);
            float back = max(t - 0.028, 0.0);
            float2 tail = heading * speed * before + float2(0.0, -0.55 * back * back);
            float2 along = tail - head;
            float2 off = p - head;
            float s = clamp(dot(off, along) / max(dot(along, along), 0.000001), 0.0, 1.0);
            float2 gap = off - along * s;
            float near = dot(gap, gap);
            float left = 1.0 - t / life;
            float size = 0.0000045 * (0.5 + Hash1(id * 7.7));
            float light = size / (near + 0.0000022) * (1.0 - s * 0.85) * left * (0.65 + 0.35 * sin(t * 60.0 + id * 9.0));
            sum += lerp(cool, hot, left) * light;
        }
    }
    return min(sum, float3(6.0, 6.0, 6.0));
}

// A long thin flare across the picture.
float3 Flare(float2 p, float strength, float3 colour, float reach)
{
    float line_ = exp(-abs(p.y) * 95.0) * exp(-abs(p.x) * reach);
    float core = 0.012 / (dot(p * float2(0.75, 1.0), p * float2(0.75, 1.0)) + 0.012);
    return (colour * line_ * 1.5 + PALE * exp(-abs(p.y) * 420.0) * exp(-abs(p.x) * reach * 1.4) * 1.2 + (colour * 0.6 + PALE * 0.4) * core * core * 0.9) * strength;
}

// ---------------------------------------------------------------------------- NXTBIT GAMES PRESENTS

#define LOGO_SCALE 0.90
#define LOGO_LIFT 0.09

// Painted steel, not light: a deep blue and an off-white.
static const float3 STEEL_BLUE = float3(0.012, 0.082, 0.400);
static const float3 STEEL_WHITE = float3(0.56, 0.58, 0.60);
static const float3 LAMP = float3(0.80, 0.90, 1.0);
// As dark as it gets, on the letters as much as behind them: unlit, there is nothing there to see.
static const float3 NIGHT = float3(0.0008, 0.0011, 0.0016);

// How bright the lamp over the name is: off, struck, steady, and cut in two steps.
float Lamp(float t)
{
    float since = t - T_SLAM;
    if (since < 0.0) return 0.0;
    float on = 1.0 + 0.30 * exp(-since * 2.6);
    return on * lerp(1.0, 0.16, Smooth(T_OUT, T_OUT + 0.07, t)) * (1.0 - Smooth(T_OUT + 0.10, T_DARK, t));
}

// The thin light that goes along the edges in the dark: how bright, and where it is.
float Rake(float t) { return Smooth(T_RAKE, T_RAKE + 0.9, t) * (1.0 - Smooth(T_SLAM - 0.42, T_SLAM - 0.16, t)); }
float RakeAt(float t) { return lerp(-2.35, 2.05, Ramp(T_RAKE, T_SLAM - 0.20, t)); }

// A letter cut from plate: a flat face, and a narrow edge that catches whatever light there is.
float3 Plate(float2 q, float d, float2 slope, float3 colour, float t)
{
    float edge = Smooth(-0.020, -0.003, d);
    float3 normal = normalize(float3(slope * edge * 1.25, 1.0));
    float lamp = Lamp(t);
    float3 lit = NIGHT;

    float facing = clamp(dot(normal, normalize(float3(-0.22, 0.90, 0.62))), 0.0, 1.0);
    float brushed = 0.95 + 0.05 * Noise(float2(q.x * 6.0, q.y * 230.0)) + 0.05 * Noise(q * 5.0);
    lit += colour * LAMP * (0.14 + 1.05 * facing) * brushed * lerp(0.58, 1.12, Smooth(-0.29, 0.29, q.y)) * lamp;
    lit += (colour * 0.55 + STEEL_WHITE * 0.45) * pow(facing, 18.0) * edge * 0.42 * lamp;

    float rake = Rake(t);
    if (rake > 0.0)
    {
        float at = RakeAt(t);
        float close = exp(-Square((q.x - at) * 1.55));
        float3 towards = normalize(float3((at - q.x) * 1.6, 0.55, 0.30));
        float caught = clamp(dot(normal, towards), 0.0, 1.0);
        lit += (colour * 0.75 + STEEL_WHITE * 0.25) * close * rake * (0.030 + 1.05 * edge * caught * caught);
    }
    return lit;
}

// The name on its own: NXT blue, BIT white.
float3 Name(float2 p, float t, float pixel)
{
    float2 q = float2(p.x, p.y - LOGO_LIFT) / LOGO_SCALE;
    float4 d = Letters(q);
    float e = 0.004;
    float4 dx = Letters(q + float2(e, 0.0)) - Letters(q - float2(e, 0.0));
    float4 dy = Letters(q + float2(0.0, e)) - Letters(q - float2(0.0, e));
    float soft = pixel / LOGO_SCALE * 1.2;
    // No glow round them: painted steel gives off no light of its own.
    float3 col = float3(0.0, 0.0, 0.0);
    col = lerp(col, Plate(q, d.x, float2(dx.x, dy.x) / (2.0 * e), STEEL_BLUE * 1.55, t), Fill(d.x, soft));
    col = lerp(col, Plate(q, d.y, float2(dx.y, dy.y) / (2.0 * e), STEEL_WHITE, t), Fill(d.y, soft));
    return col;
}

float3 Studio(float2 p, float t, float pixel)
{
    float since = t - T_SLAM;
    float2 o = p;
    // A slow push in, all the way through, and one heavy knock.
    p += Shake(since, 0.020);
    p /= 0.955 + 0.0145 * t;
    float lamp = Lamp(t);

    float3 col = NIGHT;
    // The lamp's light in the smoke of the room.
    float haze = Cloud(o * float2(1.1, 1.7) + float2(t * 0.050, -t * 0.028));
    float beam = exp(-Square(o.x / (0.80 + 0.60 * (1.0 - o.y)))) * Smooth(-1.6, 1.25, o.y);
    col += LAMP * float3(0.60, 0.78, 1.0) * (0.007 + 0.050 * haze * haze) * beam * lamp;
    // In the dark there is only a breath of it, round the thin light.
    float rake = Rake(t);
    float at = RakeAt(t) * LOGO_SCALE;
    col += float3(0.10, 0.15, 0.24) * 0.075 * haze * rake * exp(-Square((o.x - at) * 1.9)) * exp(-Square((o.y - LOGO_LIFT) * 1.7));

    // The name stands in front of all that.
    float3 name = Name(p, t, pixel);
    float2 on = Letters(float2(p.x, p.y - LOGO_LIFT) / LOGO_SCALE).xy;
    col = lerp(col, name, Fill(min(on.x, on.y), pixel / LOGO_SCALE * 1.2));

    if (t > T_LINE && lamp > 0.0)
    {
        float scale = 0.56;
        float2 q = float2(p.x, p.y + 0.37) / scale;
        // Each letter comes up out of the dark, from the middle outwards.
        float shown = Smooth(0.0, 0.75, t - T_LINE - 0.40 * abs(q.x) / LINE_HALF);
        col = lerp(col, float3(0.44, 0.47, 0.51) * min(lamp, 1.0), Fill(Letters(q).w, pixel / scale * 1.2) * shown);
    }

    // Dust turning over slowly under the lamp.
    float2 air = float2(o.x + 0.020 * t, o.y + 0.028 * t) * 6.0;
    float2 cell = floor(air);
    float here = Hash2(cell);
    float2 place = float2(Hash2(cell + 11.0), Hash2(cell + 23.0)) * 0.7 + 0.15;
    float mote = exp(-dot(air - cell - place, air - cell - place) * lerp(900.0, 260.0, Hash2(cell + 37.0)));
    float lit = lamp * beam * 0.9 + rake * exp(-Square((o.x - at) * 1.6)) * 0.55;
    col += LAMP * 0.085 * mote * step(0.80, here) * (0.55 + 0.45 * sin(t * 1.3 + here * 40.0)) * lit;
    return col;
}

// ---------------------------------------------------------------------------- RECOIL

#define TITLE_SCALE 0.98
#define TITLE_LIFT 0.03

// The size of the title some time after the shot: thrown at you, then kicking back like a gun.
float Kick(float t)
{
    float s = max(t, 0.0);
    return 1.0 + 3.4 * exp(-s * 19.0) - 0.085 * exp(-s * 5.5) * sin(s * 21.0) + 0.020 * s;
}

// How far into the O the camera has gone.
float Dive(float t)
{
    float u = clamp((t - T_FLY) / (T_END - T_FLY), 0.0, 1.0);
    return exp(2.9 * u * u * u + 0.35 * u);
}

float2 TitlePoint(float2 p, float t)
{
    float2 q = p / TITLE_SCALE;
    q.y -= TITLE_LIFT * (1.0 - Smooth(T_FLY, T_FLY + 0.35, t));
    q /= Kick(t - T_SHOT);
    // Towards the middle of the O as the dive begins, then straight through it.
    float2 aim = float2(O_AT, 0.0) * Smooth(T_FLY - 0.10, T_FLY + 0.42, t);
    return aim + q / Dive(t);
}

// The wait before the shot: so close to the name of the game that it is only dark metal, with a
// thin light going along an edge. It goes out just before the shot does.
float3 Waiting(float2 p, float t, float pixel)
{
    float left = Ramp(T_SHOT, T_DARK, t);
    float cocked = t - T_COCK;
    if (cocked > 0.0) p += float2(0.010, -0.006) * exp(-cocked * 14.0) * sin(cocked * 70.0);
    // It ends exactly where the shot finds it (see Kick).
    float zoom = Kick(0.0) * (1.0 + 0.24 * left);
    float2 q = (p / TITLE_SCALE - float2(0.0, TITLE_LIFT)) / zoom + float2(0.020, 0.0) * left;
    float d = Letters(q).z;
    float e = 0.0025;
    float2 slope = float2(Letters(q + float2(e, 0.0)).z - Letters(q - float2(e, 0.0)).z, Letters(q + float2(0.0, e)).z - Letters(q - float2(0.0, e)).z) / (2.0 * e);
    float edge = Smooth(-0.020, -0.001, d);
    float3 normal = normalize(float3(slope * edge * 1.6, 1.0));

    float at = lerp(-0.62, 0.50, Ramp(T_DARK - 0.05, T_SHOT - 0.25, t));
    float shine = Smooth(T_DARK + 0.02, T_DARK + 0.40, t) * (1.0 - Smooth(T_SHOT - 0.40, T_SHOT - 0.17, t));
    // The round going home shakes the light.
    if (cocked > 0.0) shine *= 1.0 + 0.9 * exp(-cocked * 9.0);
    float close = exp(-Square((q.x - at) * 5.2));
    float3 towards = normalize(float3((at - q.x) * 4.0, 0.45, 0.35));
    float caught = clamp(dot(normal, towards), 0.0, 1.0);
    float grain = 0.80 + 0.40 * Noise(float2(q.x * 30.0, q.y * 620.0));
    float3 metal = NIGHT + float3(0.34, 0.42, 0.54) * close * shine * (0.016 + 0.34 * edge * caught * caught) * grain;
    float3 col = NIGHT;
    col += float3(0.10, 0.15, 0.22) * 0.045 * Cloud(p * 1.4 + float2(t * 0.06, 0.0)) * shine * exp(-Square((q.x - at) * 3.2));
    return lerp(col, metal, Fill(d, pixel / TITLE_SCALE / zoom * 1.4));
}

float Hole(float2 q)
{
    // The O's own hole: a box with its corners cut.
    float2 a = abs(q - float2(O_AT, 0.0));
    float3 h = O_HOLE;
    float box = max(a.x - h.x, a.y - h.y);
    float corner = (a.x + a.y - (h.x + h.y - h.z)) * 0.70711;
    return max(box, corner);
}

float3 Title(float2 p, float t, float pixel, out float alpha)
{
    float since = t - T_SHOT;
    float2 o = p;
    p += Shake(since, 0.095);
    float ring_at = 3.3 * (1.0 - exp(-since * 2.9));
    float from_middle = length(p);
    float ring = exp(-Square((from_middle - ring_at) * 13.0)) * exp(-since * 3.4) * Smooth(0.10, 0.45, from_middle);
    p -= p / max(from_middle, 0.05) * ring * 0.13;

    float zoom = Dive(t);
    float diving = Ramp(T_FLY, T_END, t);
    float warm = exp(-since * 1.7);

    // Smoke, lit by the shot and then left hanging.
    float3 col = float3(0.0016, 0.0024, 0.0050);
    float puff = 1.0 - exp(-since * 4.5);
    float2 s = o / (0.55 + 1.25 * puff);
    float smoke = Cloud(s * 2.1 + float2(3.0, -since * 0.30) + 0.9 * Cloud(s * 1.7 - since * 0.18));
    smoke = Smooth(0.36, 0.86, smoke) * exp(-dot(o, o) / (0.25 + 2.6 * puff));
    float air = 1.0 - Smooth(0.0, 0.7, diving);
    col += (FIRE * 2.2 * exp(-since * 6.5) + FIRE * 0.16 * warm + float3(0.030, 0.050, 0.085)) * smoke * air;
    col += CYAN * 0.050 * exp(-dot(o * float2(0.55, 1.2), o * float2(0.55, 1.2)) * 1.6) * Smooth(0.0, 0.5, since) * air;

    // The flash: a star of flame, for a few frames.
    float angle = atan2(o.y, o.x);
    float spikes = 0.30 + 0.70 * pow(abs(cos(angle * 3.0 + 0.4)), 10.0) + 0.55 * pow(abs(cos(angle * 5.0 + 1.1)), 22.0) + 0.25 * Noise(float2(angle * 9.0, 3.0));
    float burst = exp(-from_middle / (0.62 * spikes * (0.35 + 3.0 * Ramp(0.0, 0.10, since)))) * exp(-since * 17.0);
    float3 blaze = (FIRE * 3.4 + float3(1.0, 0.85, 0.6) * exp(-from_middle * 3.2) * 4.0) * burst * 1.7;

    // The letters. Moving fast they smear towards and away from you: a few moments added up.
    float2 q = TitlePoint(p, t);
    float soft = pixel / TITLE_SCALE / (Kick(since) * zoom);
    float cover = 0.0;
    float glow = 0.0;
    float jitter = Hash2(o * 731.0 + t);
    LOOP for (int k = 0; k < 9; k++)
    {
        float then = max(t - (float(k) + jitter) * 0.0036, T_SHOT);
        float2 at = TitlePoint(p, then);
        float d = Letters(at).z;
        cover += Fill(d, soft * 1.2);
        glow += exp(-max(d, 0.0) * 13.0);
    }
    cover /= 9.0;
    glow /= 9.0;
    float d = Letters(q).z;
    float e = 0.004;
    float2 slope = float2(Letters(q + float2(e, 0.0)).z - Letters(q - float2(e, 0.0)).z, Letters(q + float2(0.0, e)).z - Letters(q - float2(0.0, e)).z) / (2.0 * e);
    float sweep = -2.4 + 5.2 * Smooth(T_LOCK + 0.05, T_FLY - 0.05, t);
    float3 rim = lerp(CYAN * 1.1, FIRE * 3.0, clamp(warm * 1.5, 0.0, 1.0));
    float3 steel = Metal(q, d, slope, float3(0.98, 1.03, 1.12), 0.034, sweep, rim);
    // The fire on them as they land, from behind and below.
    steel += FIRE * warm * (1.1 * Smooth(0.25, -0.30, q.y) + 0.5) * 0.9 + float3(1.0, 0.72, 0.42) * exp(-since * 13.0) * 1.7;
    // Going through, the walls of the O rush past in the dark.
    float3 wall = float3(0.05, 0.12, 0.17) * (0.25 + 1.6 * exp(-abs(d) * 22.0)) * (0.7 + 0.3 * Noise(float2(atan2(q.y, q.x - O_AT) * 40.0, zoom)));
    steel = lerp(steel, wall, Smooth(0.25, 0.75, diving));
    col += (CYAN * 0.035 + FIRE * 0.60 * warm) * glow * glow * (1.0 - 0.6 * diving);
    col = lerp(col, steel, cover);

    // The bar under it, as on the menu.
    float bar_open = Smooth(T_SHOT + 0.45, T_SHOT + 1.05, t);
    float2 b = abs(q - float2(0.0, -0.375)) - float2(TITLE_HALF * bar_open, 0.0075);
    float bar = max(b.x, b.y);
    col = lerp(col, CYAN * 1.2, Fill(bar, soft) * step(0.001, bar_open));
    col += CYAN * 0.05 * exp(-max(bar, 0.0) * 38.0) * bar_open;

    // The crosshair, closing in the O.
    float lock_ = Smooth(T_LOCK - 0.45, T_LOCK, t);
    if (lock_ > 0.0)
    {
        float2 c = q - float2(O_AT, 0.0);
        c = Turn(c, (1.0 - lock_) * 1.4);
        float out_ = 1.0 - lock_;
        float gap = 0.052 + 0.55 * out_;
        float2 a = abs(c);
        float ticks = min(max(a.x - 0.0052, abs(a.y - gap - 0.026) - 0.026), max(a.y - 0.0052, abs(a.x - gap - 0.026) - 0.026));
        float dot_ = length(c) - 0.011 * Smooth(T_LOCK - 0.06, T_LOCK + 0.04, t);
        float hit = exp(-max(t - T_LOCK, 0.0) * 7.0) * step(T_LOCK, t);
        float mark = min(ticks, dot_);
        // It lets go as the camera reaches it.
        float shown = lock_ * (1.0 - Smooth(T_FLY + 0.05, T_FLY + 0.32, t));
        col += (CYAN * 1.6 + PALE * 1.8 * hit) * (Fill(mark, soft * 1.2) + 0.16 * exp(-max(mark, 0.0) * 60.0)) * shown;
        col += CYAN * 0.5 * hit * exp(-abs(length(c) - 0.10 - 0.55 * (t - T_LOCK)) * 40.0);
    }

    col += Sparks(o, since, 71.0, float3(1.0, 0.80, 0.45) * 2.2, FIRE * 1.8, 1.7) * air;
    col += Sparks(o * 0.72, since * 0.86, 211.0, FIRE * 2.0, FIRE * 0.9, 1.7) * 0.7 * air;
    col += blaze;
    col += Flare(o, 2.3 * exp(-since * 5.0), FIRE * 1.6, 0.8);
    col += float3(1.0, 0.80, 0.56) * 2.6 * exp(-since * 38.0);
    col += (FIRE * 0.6 + PALE * 0.3) * ring * 0.55;

    // Through the hole in the O is the menu.
    float through = Smooth(T_FLY + 0.03, T_FLY + 0.30, t);
    float hole = Fill(Hole(q), soft * 1.5);
    alpha = 1.0 - through * hole;
    alpha *= 1.0 - Smooth(T_END - 0.10, T_END, t);
    return col;
}

// ---------------------------------------------------------------------------- a frame

// uv: 0 to 1 across the picture. size: the picture in pixels. Straight alpha, linear colour.
float4 Film(float2 uv, float2 size, float t)
{
    float2 p = (uv * 2.0 - 1.0) * float2(size.x / size.y, 1.0);
    // On a narrow screen everything is drawn smaller, so the names still fit across it.
    float fit = min(1.0, size.x / size.y / 1.62);
    p /= fit;
    float pixel = 2.0 / size.y / fit;
    float alpha = 1.0;
    float3 col;
    // (Not with ?:, which in HLSL works out both.)
    if (t < T_DARK) col = Studio(p, t, pixel);
    else if (t < T_SHOT) col = Waiting(p, t, pixel);
    else col = Title(p, t, pixel, alpha);

    // Darker towards the corners, a film's curve for the bright parts, a little grain.
    float2 v = uv * 2.0 - 1.0;
    col *= 1.0 - 0.38 * Smooth(0.5, 1.9, dot(v, v));
    col = max(col, float3(0.0, 0.0, 0.0));
    col = col * (1.0 + col * 0.12) / (1.0 + col * 0.62 + col * col * 0.12) * 1.22;
    float grain = Hash2(uv * size + frac(t * 7.13) * 61.0) - 0.5;
    col = pow(clamp(col, 0.0, 1.0), float3(0.4545, 0.4545, 0.4545)) + grain * 0.012;
    col = pow(clamp(col, 0.0, 1.0), float3(2.2, 2.2, 2.2));
    return float4(col, clamp(alpha, 0.0, 1.0));
}
