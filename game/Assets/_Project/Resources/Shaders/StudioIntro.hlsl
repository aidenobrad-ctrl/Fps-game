// The start-up film, drawn point by point: NXTBIT GAMES PRESENTS, then RECOIL, then through
// the O of RECOIL into the menu. StudioIntro.shader has the two passes that call it: Bake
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

static const float3 BLUE = float3(0.012, 0.21, 1.0);
static const float3 PALE = float3(0.84, 0.92, 1.0);
static const float3 FIRE = float3(1.0, 0.36, 0.07);
static const float3 CYAN = float3(0.02, 0.68, 1.0);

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
#define LOGO_LIFT 0.10

// How far each half of the name still has to come.
float Apart(float t)
{
    float u = clamp(t / T_SLAM, 0.0, 1.0);
    return 4.1 * (1.0 - pow(u, 2.3));
}

// Loose bits streaming in, blue from the left and white from the right: three depths of them.
float3 Bits(float2 p, float t)
{
    float3 sum = float3(0.0, 0.0, 0.0);
    float side = p.x < 0.0 ? -1.0 : 1.0;
    float gather = Smooth(0.0, 0.5, t) * (1.0 - Smooth(T_SLAM - 0.04, T_SLAM + 0.02, t));
    if (gather <= 0.0) return sum;
    LOOP for (int k = 0; k < 3; k++)
    {
        float depth = float(k);
        float size = 0.026 + 0.017 * depth;
        // They pick up speed all the way in.
        float run = (0.5 * t + 1.15 * t * t * t) * (1.0 + 0.55 * depth);
        float2 q = float2(p.x + side * run, p.y) / size;
        q.x = q.x * (1.0 / (1.0 + 1.5 * t * t));
        float2 cell = floor(q);
        float2 in_cell = abs(q - cell - 0.5);
        float pick = Hash2(cell + float2(side * 57.0 + depth * 131.0, depth * 17.0));
        float band = exp(-Square(p.y / (0.62 - 0.32 * Smooth(0.0, T_SLAM, t))));
        float on = step(1.0 - 0.12 * band, pick);
        float block = 1.0 - Smooth(0.26, 0.38, max(in_cell.x, in_cell.y));
        float flicker = 0.45 + 0.55 * Hash2(cell + floor(t * 24.0));
        float3 colour = side < 0.0 ? BLUE * 1.5 : PALE * 0.8;
        sum += colour * on * block * flicker * (0.35 + 0.35 * depth) * band * Smooth(0.03, 0.5, abs(p.x));
    }
    return sum * gather;
}

// The two halves in flight, built out of blocks that get smaller as they come together.
float3 Flight(float2 p, float t, float pixel)
{
    float jitter = Hash2(p * 731.0 + t);
    float3 sum = float3(0.0, 0.0, 0.0);
    float2 q = float2(p.x, p.y - LOGO_LIFT) / LOGO_SCALE;
    LOOP for (int k = 0; k < 10; k++)
    {
        float then = t - (float(k) + jitter) * 0.0065;
        float apart = Apart(then);
        float block = 0.012 + 0.075 * (1.0 - Smooth(0.45, 1.0, then / T_SLAM));
        float weight = 0.17 * (1.0 - float(k) * 0.07);
        float2 left = (floor(float2(q.x + apart, q.y) / block) + 0.5) * block;
        float2 right = (floor(float2(q.x - apart, q.y) / block) + 0.5) * block;
        float solid = Smooth(0.55, 0.97, then / T_SLAM);
        float in_left = step(Letters(left).x, 0.0) * step(Hash2(left * 311.0), 0.45 + 0.6 * solid);
        float in_right = step(Letters(right).y, 0.0) * step(Hash2(right * 277.0), 0.45 + 0.6 * solid);
        sum += (BLUE * 1.7 * in_left + PALE * in_right) * weight;
    }
    return sum;
}

// The name, whole: its face, its glow, and its picture in the floor.
float3 Name(float2 p, float t, float pixel, float squash)
{
    float2 q = float2(p.x, (p.y - LOGO_LIFT) / squash) / LOGO_SCALE;
    float4 d = Letters(q);
    float step_ = 0.004;
    float4 dx = Letters(q + float2(step_, 0.0)) - Letters(q - float2(step_, 0.0));
    float4 dy = Letters(q + float2(0.0, step_)) - Letters(q - float2(0.0, step_));
    float since = t - T_SLAM;
    float heat = exp(-since * 3.2);
    float sweep = -2.3 + 4.9 * Smooth(2.10, 2.85, t);
    float soft = pixel / LOGO_SCALE;

    float3 col = float3(0.0, 0.0, 0.0);
    // Light spilling off the letters.
    float pulse = 0.80 + 0.20 * sin(since * 5.0);
    float near_blue = max(d.x, 0.0);
    float near_white = max(d.y, 0.0);
    col += BLUE * (0.55 * exp(-near_blue * 9.0) + 0.95 * exp(-near_blue * 34.0)) * (pulse + 2.4 * heat);
    col += PALE * (0.10 * exp(-near_white * 10.0) + 0.30 * exp(-near_white * 40.0)) * (0.9 + 3.0 * heat);

    float3 blue = Metal(q, d.x, float2(dx.x, dy.x) / (2.0 * step_), BLUE * 1.55 + float3(0.0, 0.05, 0.0), 0.030, sweep, float3(0.35, 0.72, 1.0) * 1.3);
    float3 white = Metal(q, d.y, float2(dx.y, dy.y) / (2.0 * step_), float3(1.34, 1.38, 1.44), 0.030, sweep, float3(1.0, 1.0, 1.0));
    // White hot from the blow, and for a moment you can still see the bits they are made of.
    float2 grid = abs(frac(q / 0.024) - 0.5);
    float seams = 1.0 - 0.75 * Smooth(0.40, 0.48, max(grid.x, grid.y)) * exp(-since * 4.0);
    blue = blue * seams + float3(0.5, 0.78, 1.0) * heat * 2.2;
    white = white * seams + float3(1.0, 1.0, 1.0) * heat * 1.6;
    col = lerp(col, blue, Fill(d.x, soft * 1.3 / max(squash, 0.25)));
    col = lerp(col, white, Fill(d.y, soft * 1.3 / max(squash, 0.25)));
    return col;
}

float3 Presents(float2 p, float t, float pixel)
{
    float scale = 0.60;
    float2 q = float2(p.x, p.y + 0.36) / scale;
    float open = Smooth(T_LINE, T_LINE + 0.55, t);
    float reach = open * (LINE_HALF + 0.10);
    float d = Letters(q).w;
    float shown = 1.0 - Smooth(reach - 0.10, reach, abs(q.x));
    float3 col = float3(0.62, 0.72, 0.86) * Fill(d, pixel / scale * 1.2) * shown;
    col += PALE * 0.10 * exp(-max(d, 0.0) * 26.0) * shown;
    // The two lights that open it out, then the lines they leave either side.
    float moving = Smooth(T_LINE, T_LINE + 0.08, t) * (1.0 - Smooth(T_LINE + 0.42, T_LINE + 0.62, t));
    float edge = abs(abs(q.x) - reach);
    col += (BLUE * 2.0 + PALE * 0.6) * exp(-edge * 55.0) * exp(-abs(q.y) * 12.0) * moving * 1.6;
    float beside = Ramp(T_LINE + 0.35, T_LINE + 0.85, t) * 0.55;
    float from = LINE_HALF + 0.14;
    float bar = step(from, abs(q.x)) * step(abs(q.x), from + beside) * Fill(abs(q.y) - 0.006, pixel / scale);
    col += (q.x < 0.0 ? BLUE * 1.6 : PALE * 0.8) * bar * (1.0 - 0.8 * (abs(q.x) - from) / 0.55);
    return col;
}

float3 Studio(float2 p, float t, float pixel)
{
    float since = t - T_SLAM;
    float gone = Ramp(T_OUT, T_DARK, t);
    float breaking = Smooth(T_OUT, T_OUT + 0.16, t);

    // The blow goes through the picture as a ring.
    float ring_at = 2.9 * (1.0 - exp(-max(since, 0.0) * 2.6));
    float from_middle = length(p * float2(0.85, 1.0));
    float ring = since > 0.0 ? exp(-Square((from_middle - ring_at) * 17.0)) * exp(-since * 3.0) * Smooth(0.10, 0.45, from_middle) : 0.0;
    float2 o = p;
    p -= p / max(from_middle, 0.05) * ring * 0.11;
    p += Shake(since, 0.050);
    // The camera is never quite still.
    float drift = 1.0 + 0.030 * max(since, 0.0);
    p /= drift;

    // Breaking up: strips of the picture jump sideways, a new way every few frames.
    float beat = floor(t * 30.0);
    float strip = floor((p.y + 0.02 * Hash1(beat)) * (9.0 + 10.0 * Hash1(beat + 3.0)));
    float jump = (Hash2(float2(strip, beat)) - 0.5) * step(0.42, Hash2(float2(strip + 40.0, beat + 9.0)));
    float early = since > 0.0 ? exp(-since * 9.0) : 0.0;
    float torn = breaking * 0.42 + early * 0.16 + 0.05 * step(0.985, Hash1(floor(t * 14.0) + 2.0)) * step(0.3, since);
    // Then it all falls into one line, and the line into a point.
    float squash = lerp(1.0, 0.006, Square(Ramp(T_OUT + 0.17, T_OUT + 0.31, t)));
    float width = lerp(1.0, 0.0, Square(Ramp(T_OUT + 0.27, T_DARK, t)));

    float3 col = float3(0.0010, 0.0022, 0.0060);
    float lit = since > 0.0 ? 1.0 : 0.25 * Smooth(0.5, T_SLAM, t);
    float room = lit * (1.0 - breaking);
    col += BLUE * 0.085 * exp(-dot(o * float2(0.55, 1.05), o * float2(0.55, 1.05)) * 1.5) * room;
    col += BLUE * 0.050 * Cloud(o * float2(1.3, 2.2) + float2(t * 0.22, -t * 0.05)) * exp(-Square((o.y + 0.12) * 1.5)) * room;

    // The floor: a grid running away, and the name mirrored in it.
    float below = -0.60 - p.y;
    if (below > 0.0 && since > -0.25)
    {
        float far = 0.16 / (below + 0.012);
        float2 ground = float2(p.x * far * 3.2, far * 2.4 - t * 0.6);
        float2 lines_ = abs(frac(ground) - 0.5);
        float thick = 0.47 - 0.012 * far;
        float grid = max(Smooth(thick, 0.5, lines_.x), Smooth(thick, 0.5, lines_.y));
        col += BLUE * 0.16 * grid * exp(-far * 0.55) * room * exp(-Square(p.x * 0.6));
        col += BLUE * 0.05 * exp(-below * 5.0) * room * exp(-Square(p.x * 0.8));
        if (since > 0.0)
        {
            float2 m = float2(p.x + 0.004 * sin(p.y * 90.0 + t * 3.0), -0.80 - p.y - LOGO_LIFT) / LOGO_SCALE;
            float4 d = Letters(m);
            float blur = 0.02 + below * 0.30;
            float3 image = BLUE * 1.5 * clamp(0.5 - d.x / blur, 0.0, 1.0) + PALE * 0.75 * clamp(0.5 - d.y / blur, 0.0, 1.0);
            image += BLUE * 0.35 * exp(-max(d.x, 0.0) * 8.0);
            col += image * 0.42 * exp(-below * 4.6) * room;
        }
    }

    if (since < 0.0)
    {
        col += Bits(p, t);
        col += Flight(p, t, pixel);
        // The first spark, and the light that builds where they will meet.
        float spark = exp(-Square((t - 0.16) * 11.0));
        col += Flare(float2(p.x, p.y - LOGO_LIFT), spark * 0.55, BLUE * 1.6, 3.0);
        float build = Square(Ramp(0.45, T_SLAM, t));
        col += Flare(float2(p.x - LOGO_SPLIT * LOGO_SCALE, p.y - LOGO_LIFT), build * 0.75, BLUE * 1.7, 2.2 - 1.2 * build);
    }
    else if (width > 0.0)
    {
        // Red, green and blue each a little apart when the picture is torn.
        float2 s = float2((p.x + jump * torn) / max(width, 0.002), p.y);
        float split = 0.018 * torn + 0.012 * early + 0.0012 + 0.05 * breaking * Hash1(beat);
        float3 middle = Name(s, t, pixel, squash);
        float3 left = Name(s + float2(split, 0.0), t, pixel, squash);
        float3 right = Name(s - float2(split, 0.0), t, pixel, squash);
        float3 name = float3(left.x, middle.y, right.z);
        if (t > T_LINE && squash > 0.5) name += Presents(s, t, pixel) * (1.0 - breaking * 0.4);
        // As the picture collapses it burns brighter.
        name *= 1.0 + 3.0 * Ramp(T_OUT + 0.17, T_OUT + 0.30, t);
        if (squash < 0.5) name += (BLUE * 2.0 + PALE * 1.5) * exp(-abs(p.y - LOGO_LIFT) * 260.0) * exp(-Square(p.x / max(1.5 * width, 0.01))) * 1.4;
        col += name * step(0.0006, width);

        col += Sparks(float2(p.x - LOGO_SPLIT * LOGO_SCALE, p.y - LOGO_LIFT), since, 3.0, PALE * 1.6, BLUE * 2.4, 1.35);
        float flash = exp(-since * 9.0);
        col += Flare(float2(p.x - LOGO_SPLIT * LOGO_SCALE, p.y - LOGO_LIFT), 2.6 * exp(-since * 4.2), BLUE * 1.7, 0.75);
        col += (BLUE * 1.0 + PALE * 0.45) * (flash * 0.9 * exp(-dot(o, o) * 0.9) + 1.2 * exp(-since * 30.0));
        col += (BLUE * 1.5 + PALE * 0.3) * ring * 0.5;
    }

    // Motes hanging in the air: square, being bits.
    if (since > 0.0)
    {
        float2 air = float2(o.x + 0.05 * t, o.y - 0.07 * t) * 7.0;
        float2 cell = floor(air);
        float here = Hash2(cell);
        float2 place = float2(Hash2(cell + 11.0), Hash2(cell + 23.0)) * 0.7 + 0.15;
        float2 off = abs(air - cell - place);
        float mote = 1.0 - Smooth(0.022, 0.040, max(off.x, off.y));
        col += (here > 0.6 ? BLUE * 1.4 : PALE * 0.45) * mote * step(0.45, here) * (0.35 + 0.35 * sin(t * 4.0 + here * 40.0)) * room;
    }

    // The point it all fell into.
    float ember = Smooth(T_DARK - 0.08, T_DARK, t) * (1.0 - Ramp(T_SHOT - 0.05, T_SHOT, t));
    float2 e = float2(o.x, o.y - 0.02);
    col += (BLUE * 2.0 + PALE) * ember * 0.00006 / (dot(e, e) + 0.00006) * 2.0;
    return col * lerp(1.0, 0.75, gone);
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
    float warm = exp(-since * 2.3);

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
    float sweep = -2.4 + 5.2 * Smooth(4.42, 5.12, t);
    float3 rim = lerp(CYAN * 1.5, FIRE * 3.2, clamp(warm * 1.5, 0.0, 1.0));
    float3 steel = Metal(q, d, slope, float3(0.98, 1.03, 1.12), 0.034, sweep, rim);
    // The fire on them as they land, from behind and below.
    steel += FIRE * warm * (1.1 * Smooth(0.25, -0.30, q.y) + 0.5) * 0.9 + float3(1.0, 0.72, 0.42) * exp(-since * 13.0) * 1.7;
    // Going through, the walls of the O rush past in the dark.
    float3 wall = CYAN * (0.10 + 1.7 * exp(-abs(d) * 26.0)) * (0.7 + 0.3 * Noise(float2(atan2(q.y, q.x - O_AT) * 40.0, zoom)));
    steel = lerp(steel, wall, Smooth(0.25, 0.75, diving));
    col += (CYAN * 0.30 + FIRE * 1.5 * warm) * glow * glow * (1.0 - 0.6 * diving);
    col = lerp(col, steel, cover);

    // The bar under it, as on the menu.
    float bar_open = Smooth(T_SHOT + 0.34, T_SHOT + 0.72, t);
    float2 b = abs(q - float2(0.0, -0.375)) - float2(TITLE_HALF * bar_open, 0.0075);
    float bar = max(b.x, b.y);
    col = lerp(col, CYAN * 1.5, Fill(bar, soft) * step(0.001, bar_open));
    col += CYAN * 0.35 * exp(-max(bar, 0.0) * 38.0) * bar_open;

    // The crosshair, closing in the O.
    float lock_ = Smooth(T_LOCK - 0.30, T_LOCK, t);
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
        col += (CYAN * 1.6 + PALE * 1.8 * hit) * (Fill(mark, soft * 1.2) + 0.30 * exp(-max(mark, 0.0) * 60.0)) * shown;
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
    if (t < T_SHOT) col = Studio(p, t, pixel);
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
