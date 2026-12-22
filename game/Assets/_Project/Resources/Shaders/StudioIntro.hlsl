// The start-up film, drawn point by point: in the dark, NXTBIT GAMES PRESENTS; two shots that
// light a piece each of something made of steel; a third, out of the O of RECOIL, that throws the
// whole word back; then down the barrel of that O into the menu. StudioIntro.shader has the two passes that call it: Bake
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

// How hard the picture shakes, and where to, some time after a blow.
float2 Shake(float t, float strength)
{
    if (t < 0.0) return float2(0.0, 0.0);
    float fade = strength * exp(-t * 6.5);
    return float2(sin(t * 83.0) + 0.6 * sin(t * 131.0 + 1.3), cos(t * 97.0 + 0.6) + 0.6 * sin(t * 149.0)) * fade * 0.6;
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
//
// A room, not a drawing: the word is a foot of solid steel standing off a concrete wall, and the
// only light is gunfire and, at the end, a lamp. x is to the right, y up, z towards you; the front
// of the word is at z 0 and the wall behind it at -WALL. The O is the muzzle of a barrel.

#define THICK 0.20
#define WALL 0.85
#define BARREL 1.15
// How wide the lens is, and how far away it stands to have the word fill the picture.
#define LENS 2.34

static const float3 MUZZLE = float3(1.0, 0.70, 0.42);
static const float3 COLD = float3(0.74, 0.86, 1.0);

// How bright gunfire is some time after the shot: a crack of light, then burning gas.
float Fired(float since)
{
    if (since < 0.0) return 0.0;
    return exp(-since * 26.0) + 0.16 * exp(-since * 6.0);
}

// How far the last shot has thrown the word back: at once, and then forward again, into its stop.
float Thrown(float t)
{
    float s = t - T_SHOT;
    if (s < 0.0) return 0.0;
    float home = T_HOME - T_SHOT;
    float back = 0.44 * (1.0 - exp(-s * 42.0));
    float u = clamp((s - 0.09) / (home - 0.09), 0.0, 1.0);
    back *= 1.0 - u * u * (2.2 - 1.2 * u);
    // It rings against the stop.
    float after = max(s - home, 0.0);
    return back + 0.020 * exp(-after * 13.0) * abs(sin(after * 34.0)) * step(home, s);
}

// Where the camera is: x, y, and how far in front of the word.
float3 Camera(float t)
{
    float3 at;
    if (t < T_ONE) at = lerp(float3(-0.98, -0.10, 0.62), float3(-0.60, -0.05, 0.56), Ramp(T_DARK, T_ONE, t));
    else if (t < T_TWO) at = float3(-1.00, -0.02, 1.36 - 0.05 * (t - T_ONE));
    else if (t < T_SHOT) at = float3(1.02, 0.02, 1.36 - 0.05 * (t - T_TWO));
    else
    {
        at = float3(0.0, 0.0, 2.36 - 0.075 * (t - T_SHOT));
        // Down the barrel: over to it first, then in.
        float u = Ramp(T_FLY - 0.25, T_END - 0.05, t);
        float over = Smooth(0.0, 0.52, u);
        at.xy = lerp(at.xy, float2(O_AT, 0.0), over);
        at.z = lerp(at.z, 0.12 - BARREL, u * u * (0.45 + 0.55 * u));
    }
    return at;
}

float3 Concrete(float2 q)
{
    float big = Cloud(q * 1.3 + 4.0);
    float fine = Noise(q * 46.0) * 0.6 + Noise(q * 117.0) * 0.4;
    float pits = Smooth(0.84, 0.95, Noise(q * 74.0 + 9.0)) * Smooth(0.35, 0.70, Noise(q * 3.0 + 31.0));
    // Cast in sheets: the seams between them, and the holes the ties left.
    float2 sheet = float2(q.x + 0.62, q.y + 0.20);
    float2 in_ = abs(frac(sheet / float2(2.10, 1.45) + 0.5) - 0.5) * float2(2.10, 1.45);
    float seam = exp(-Square(min(in_.x, in_.y) / 0.0055));
    float2 tie = abs(frac(sheet / float2(1.05, 0.725)) - 0.5) * float2(1.05, 0.725);
    float hole = 1.0 - Smooth(0.020, 0.028, length(tie));
    float streak = Cloud(float2(q.x * 5.5, q.y * 0.55) + 17.0);
    float shade = (0.35 + 1.05 * big) * (0.84 + 0.30 * fine) * (0.72 + 0.56 * streak) * (1.0 - 0.55 * pits) * (1.0 - 0.60 * seam) * (1.0 - 0.75 * hole);
    return float3(0.108, 0.106, 0.103) * shade;
}

// How much of a light gets past the word to a point on the wall.
float Past(float3 at, float3 light, float back, float jitter)
{
    float open = 1.0;
    LOOP for (int k = 0; k < 12; k++)
    {
        float z = -back - THICK * (float(k) + jitter) / 12.0;
        float s = (z - at.z) / (light.z - at.z);
        if (s > 0.0 && s < 1.0)
        {
            float2 through = lerp(at.xy, light.xy, s);
            // Softer the further the wall is from what is in the way.
            float soft = 0.014 + 0.060 * s;
            open = min(open, Smooth(-soft, soft, Letters(through).z));
        }
    }
    return open;
}

// A light on steel: a little of it scattered, most of it thrown back the way a mirror would, blurred.
float3 OnSteel(float3 at, float3 normal, float3 eye, float3 light, float3 colour, float rough, float3 steel)
{
    float3 to = light - at;
    float far = dot(to, to);
    to /= sqrt(far);
    float3 look = normalize(eye - at);
    float3 half_ = normalize(to + look);
    float facing = clamp(dot(normal, to), 0.0, 1.0);
    float sharp = 2.0 / (rough * rough) - 1.0;
    float shine = pow(clamp(dot(normal, half_), 0.0, 1.0), sharp) * (sharp + 2.0) * 0.040;
    return colour * steel * facing * (0.34 + shine) / (0.16 + far);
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

// How far along a ray one pair of the barrel's flat sides is, across the direction n.
float Side(float2 from, float2 along, float2 n, float out_)
{
    float speed = dot(along, n);
    if (abs(speed) < 0.00001) return 1000.0;
    return ((speed > 0.0 ? out_ : -out_) - dot(from, n)) / speed;
}

// Looking down the barrel. from: the eye; along: where the ray goes for each step away from it.
// Writes how far down it is open to the menu.
float3 Barrel(float3 eye, float2 along, float back, float t, float flash, float lamp, out float open)
{
    float2 from = eye.xy - float2(O_AT, 0.0);
    float3 h = O_HOLE;
    float cut = (h.x + h.y - h.z) * 0.70711;
    float2 d1 = float2(0.70711, 0.70711);
    float2 d2 = float2(0.70711, -0.70711);
    float a = Side(from, along, float2(1.0, 0.0), h.x);
    float b = Side(from, along, float2(0.0, 1.0), h.y);
    float c = Side(from, along, d1, cut);
    float d = Side(from, along, d2, cut);
    float reach = min(min(a, b), min(c, d));
    float2 normal = float2(1.0, 0.0);
    if (b <= reach) normal = float2(0.0, 1.0);
    if (c <= reach) normal = d1;
    if (d <= reach) normal = d2;
    if (dot(normal, along) > 0.0) normal = -normal;

    float deep = reach - eye.z - back;
    float2 on = from + along * reach;
    // Rifled: six grooves that turn as they go.
    float turn = atan2(on.y, on.x) * 6.0 / 6.28318 + deep * 1.5;
    float groove = abs(frac(turn) - 0.5) * 2.0;
    float land = Smooth(0.40, 0.52, groove);
    float edge = exp(-Square((groove - 0.46) / 0.05));
    float worn = 0.75 + 0.5 * Noise(float2(turn * 7.0, deep * 60.0));
    float3 steel = float3(0.30, 0.31, 0.33) * (0.35 + 0.65 * land + 0.9 * edge) * worn;

    float left = max(BARREL - deep, 0.0);
    float down = clamp(0.5 - 0.5 * normal.y, 0.0, 1.0);
    // The lamp gets a little way in, onto the lower side; the menu's light comes up from the far end.
    float3 col = steel * COLD * lamp * 0.42 * exp(-deep * 9.0) * (0.10 + 0.90 * clamp(normal.y, 0.0, 1.0));
    float diving = Smooth(T_FLY - 0.05, T_FLY + 0.55, t);
    col += steel * float3(0.36, 0.52, 0.62) * diving * 0.60 / (1.0 + 26.0 * left * left) * (0.7 + 0.5 * down);
    col += steel * float3(0.60, 0.66, 0.74) * diving * 0.050;
    // Fire in it.
    col += (steel * 7.0 + float3(0.25, 0.20, 0.16)) * MUZZLE * flash * (0.3 + 2.0 * Smooth(0.0, 0.8, deep));
    open = Smooth(0.0, 0.012, deep - BARREL) * Smooth(T_FLY - 0.05, T_FLY + 0.40, t);
    if (deep > BARREL) col = float3(0.0006, 0.0008, 0.0011) + MUZZLE * flash * 6.0;
    return col;
}

// The flame itself, a few frames of it: ragged tongues out of the muzzle, white at the root.
float3 Flame(float2 off, float since, float size)
{
    if (since < 0.0 || since > 0.16) return float3(0.0, 0.0, 0.0);
    float r = length(off) / size;
    float angle = atan2(off.y, off.x);
    float grown = 0.45 + 0.75 * (1.0 - exp(-since * 60.0));
    float tongues = 0.42 + 0.62 * Noise(float2(cos(angle) * 2.3 + 5.0, sin(angle) * 2.3 + since * 30.0)) + 0.55 * pow(abs(cos(angle * 1.5 + 0.35)), 7.0);
    float ragged = r / (tongues * grown) + 0.42 * (Cloud(off / size * 5.0 + since * 9.0) - 0.45);
    float body = 1.0 - Smooth(0.25, 1.05, ragged);
    float heat = 1.0 - Smooth(0.0, 0.62, ragged);
    float fade = exp(-since * 24.0);
    return (MUZZLE * float3(1.0, 0.72, 0.50) * body * 3.2 + float3(1.0, 0.86, 0.68) * heat * 9.0) * fade;
}

float3 Recoil(float2 p, float t, float pixel, out float alpha)
{
    alpha = 1.0;
    float since = t - T_SHOT;
    float home = t - T_HOME;
    float3 eye = Camera(t);
    float back = Thrown(t);

    // What each blow does to whoever is holding the camera.
    p += Shake(t - T_ONE, 0.030) + Shake(t - T_TWO, 0.034) + Shake(since, 0.085) + Shake(home, 0.030);
    float cocked = t - T_COCK;
    if (cocked > 0.0) p += float2(0.006, -0.010) * exp(-cocked * 15.0) * sin(cocked * 60.0);

    // ---- the lights
    float3 fire_at = float3(O_AT, 0.02, 0.50 - back);
    float fire = Fired(since) * 3.6;
    if (t < T_SHOT)
    {
        fire = Fired(t - T_TWO) * 2.6;
        fire_at = float3(2.05, 0.34, 0.66);
    }
    if (t < T_TWO)
    {
        fire = Fired(t - T_ONE) * 2.6;
        fire_at = float3(-2.10, -0.24, 0.66);
    }
    float3 fire_colour = MUZZLE * fire;
    // The lamp overhead: knocked on as the word slams home, then brought up.
    float lamp = (0.34 * Smooth(T_HOME - 0.02, T_HOME + 0.02, t) * (1.0 - 0.45 * exp(-max(home - 0.05, 0.0) * 30.0) * step(0.05, home)) + 0.66 * Smooth(T_HOME + 0.10, T_HOME + 1.20, t)) * (1.0 - 0.75 * Smooth(T_FLY + 0.10, T_END - 0.30, t));
    float3 lamp_at = float3(-0.35, 1.95, 1.45);
    float3 lamp_colour = COLD * lamp * 3.6;
    // And before the first shot, somebody's thin light on the edge of it.
    float torch = Smooth(T_DARK + 0.05, T_DARK + 0.55, t) * (1.0 - Smooth(T_ONE - 0.62, T_ONE - 0.30, t));
    if (cocked > 0.0) torch *= 1.0 + 0.8 * exp(-cocked * 9.0);
    float3 torch_at = float3(lerp(-1.30, -0.42, Ramp(T_DARK, T_ONE - 0.25, t)), 0.42, 0.13);
    float3 torch_colour = COLD * torch * 0.055;

    // ---- what is there
    float2 along = p / LENS;
    float ahead = eye.z + back;               // to the front of the word
    float3 col;
    float2 q = eye.xy + along * max(ahead, 0.001);
    float soft = pixel / LENS * max(ahead, 0.05) * 1.2;
    float hole = ahead > 0.02 ? Fill(Hole(q), soft) : 1.0;
    float d = Letters(q).z;
    float cover = Fill(d, soft);

    // The wall.
    col = NIGHT;
    float jitter = Hash2(p * 613.0 + frac(t * 3.7) * 19.0);
    if (hole < 1.0 && cover < 1.0)
    {
        float3 on = float3(eye.xy + along * (eye.z + WALL), -WALL);
        float3 stone = Concrete(on.xy);
        float under = 0.35 + 0.65 * Smooth(-0.05, 0.30, Letters(on.xy).z);
        float3 to = fire_at - on;
        float far = dot(to, to);
        if (fire > 0.002) col += stone * fire_colour * (to.z / sqrt(far)) / (0.10 + far) * Past(on, fire_at, back, jitter) * 3.1;
        to = lamp_at - on;
        far = dot(to, to);
        if (lamp > 0.002) col += stone * lamp_colour * (to.z / sqrt(far)) / (0.10 + far) * Past(on, lamp_at, back, jitter) * under * 1.75 * exp(-Square(on.x * 0.50));
        // The sides of the letters, seen past their fronts: how far back the ray meets one.
        float met = -1.0;
        float2 there = q;
        float speed = max(length(along), 0.02);
        float z = 0.0;
        LOOP for (int k = 0; k < 22; k++)
        {
            float2 at = eye.xy + along * (ahead + z);
            float near = Letters(at).z;
            if (near < 0.0006)
            {
                met = max(z, 0.0001);
                there = at;
                break;
            }
            // As far as it can go without passing one.
            z += near / speed;
            if (z > THICK) break;
        }
        if (met > 0.0)
        {
            float e = 0.006;
            float2 out_ = float2(Letters(there + float2(e, 0.0)).z - Letters(there - float2(e, 0.0)).z, Letters(there + float2(0.0, e)).z - Letters(there - float2(0.0, e)).z);
            float3 normal = normalize(float3(out_, 0.0001));
            float3 at = float3(there, -back - met);
            float3 steel = float3(0.42, 0.43, 0.45) * (0.70 + 0.45 * Noise(float2(dot(there, float2(normal.y, -normal.x)) * 9.0, met * 120.0)));
            float3 lit = NIGHT;
            lit += OnSteel(at, normal, eye, fire_at, fire_colour, 0.55, steel);
            lit += OnSteel(at, normal, eye, lamp_at, lamp_colour, 0.55, steel) * 0.8;
            lit += OnSteel(at, normal, eye, torch_at - float3(0.0, 0.0, 0.10), torch_colour, 0.6, steel);
            col = lit * (1.0 - 0.45 * met / THICK);
        }
    }

    // The fronts: rolled steel, knocked about, its edges rubbed bright.
    if (cover > 0.0 && ahead > 0.02)
    {
        float e = 0.004;
        float2 slope = float2(Letters(q + float2(e, 0.0)).z - Letters(q - float2(e, 0.0)).z, Letters(q + float2(0.0, e)).z - Letters(q - float2(0.0, e)).z) / (2.0 * e);
        float chewed = d + 0.0030 * (Noise(q * 64.0) + 0.6 * Noise(q * 150.0) - 0.8);
        float edge = Smooth(-0.022, -0.004, chewed);
        float2 dents = float2(Noise(q * 13.0) - Noise(q * 13.0 + float2(0.35, 0.0)), Noise(q * 13.0) - Noise(q * 13.0 + float2(0.0, 0.35)));
        float2 rolled = float2(Noise(float2(q.x * 260.0, q.y * 5.0)) - 0.5, 0.0);
        float3 normal = normalize(float3(slope * edge * 1.25 + dents * 0.12 + rolled * 0.055, 1.0));
        float2 tilted = Turn(q, 0.62);
        float2 other = Turn(q, -0.38);
        float scratch = Smooth(0.86, 0.97, Noise(float2(tilted.x * 3.2, tilted.y * 210.0))) + Smooth(0.88, 0.98, Noise(float2(other.x * 2.1 + 7.0, other.y * 260.0)));
        float scale = Cloud(q * 3.4 + 2.0);
        float3 steel = lerp(float3(0.30, 0.305, 0.315), float3(0.66, 0.67, 0.69), Smooth(0.30, 0.72, scale));
        steel = lerp(steel, float3(0.95, 0.95, 0.96), clamp(edge * 0.75 + scratch * 0.38, 0.0, 1.0));
        // Burnt black round the muzzle, once it has fired.
        float burnt = exp(-max(Hole(q), 0.0) * 9.0 * (0.7 + 0.8 * Noise(q * 9.0))) * step(0.0, since);
        steel *= 1.0 - 0.72 * burnt;
        float rough = lerp(0.50, 0.34, edge);
        float3 at = float3(q, -back);
        float3 lit = NIGHT;
        lit += OnSteel(at, normal, eye, fire_at, fire_colour, rough, steel);
        lit += OnSteel(at, normal, eye, lamp_at, lamp_colour, rough, steel) * 2.6;
        lit += OnSteel(at, normal, eye, torch_at, torch_colour, 0.42, steel);
        // What little the room gives back.
        lit += steel * COLD * lamp * 0.020 * (0.6 + 0.8 * normal.y);
        col = lerp(col, lit, cover);
    }

    // The muzzle.
    if (hole > 0.0)
    {
        float open;
        float flash = since < 0.0 ? 0.0 : Fired(since);
        float3 inside = Barrel(eye, along, back, t, flash * flash * 1.6, lamp, open);
        col = lerp(col, inside, hole);
        alpha = 1.0 - hole * open;
    }

    // ---- the air: gunfire lights it, and leaves smoke in it
    float2 fire_on = (fire_at.xy - eye.xy) * LENS / max(eye.z - fire_at.z, 0.25);
    float haze = Cloud(p * 1.5 + float2(t * 0.10, -t * 0.05));
    col += fire_colour * 0.060 * (0.3 + haze) * exp(-length(p - fire_on) * 1.15) * (since < 0.0 ? 1.0 : 0.6);
    if (since >= 0.0)
    {
        float going = 1.0 - Smooth(T_FLY - 0.10, T_FLY + 0.55, t);
        float2 muzzle = (float2(O_AT, 0.0) - eye.xy) * LENS / max(ahead, 0.25);
        float2 off = p - muzzle;
        float grown = 1.0 - exp(-since * 2.6);
        float2 s = float2(off.x, off.y - 0.34 * since * grown) / (0.34 + 1.55 * grown);
        float warp = Cloud(s * 1.9 + float2(0.0, -since * 0.42));
        float thick = Cloud(s * 2.9 + 1.7 * float2(warp, -warp) + float2(3.0, -since * 0.65));
        thick = Smooth(0.30, 0.78, thick) * exp(-dot(s, s) * 1.35) * exp(-since * 0.95) * Smooth(0.02, 0.12, since);
        // What still curls out of the barrel after the rest has gone.
        float lift = off.y + 0.05;
        float sway = 0.10 * (Noise(float2(lift * 3.0 - since * 1.1, 4.0)) - 0.5) * lift * 3.0;
        float curl = exp(-Square((off.x - sway) / (0.045 + 0.16 * max(lift, 0.0)))) * Smooth(-0.02, 0.10, lift) * (1.0 - Smooth(0.35, 1.05, lift));
        curl *= 0.35 + 0.85 * Cloud(float2(off.x * 7.0, off.y * 3.4 - since * 1.9));
        thick = clamp(thick * 1.25 + curl * 0.42 * Smooth(0.25, 0.9, since) * exp(-max(since - 1.2, 0.0) * 0.8), 0.0, 0.93) * going;
        float3 smoke = MUZZLE * fire * 0.30 * exp(-length(off) * 0.9) + COLD * (0.012 + 0.115 * lamp) * (0.55 + 0.65 * warp) + float3(0.010, 0.009, 0.008) * exp(-since * 1.5);
        col = lerp(col, smoke, thick * (1.0 - (1.0 - alpha)));
        col += Flame(off, since, 0.62);
        // The first frame is mostly light.
        col += float3(1.0, 0.84, 0.66) * 0.85 * exp(-since * 55.0);
    }
    else
    {
        // The two before it: a burning edge of light from outside the picture, and smoke drifting in after it.
        float then = t < T_TWO ? t - T_ONE : t - T_TWO;
        float from = t < T_TWO ? -1.0 : 1.0;
        if (then >= 0.0)
        {
            col += Flame(p - float2(from * 1.98, t < T_TWO ? -0.30 : 0.36), then, 0.85) * 0.9;
            col += MUZZLE * 0.30 * exp(-then * 48.0) * exp(-abs(p.x - from * 1.9) * 0.9);
        }
    }
    alpha *= 1.0 - Smooth(T_END - 0.07, T_END, t);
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
    else col = Recoil(p, t, pixel, alpha);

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
