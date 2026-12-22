// The start-up film, drawn point by point: NXTBIT GAMES PRESENTS, flat on black; then the game's own
// guns, each lit for a moment by its own shot, one after another; the last one points at you, and
// what it throws back is RECOIL, a word of solid steel that slams home on a wall hung with guns.
// Then the camera pulls back from the wall, which is one side of the menu's armoury
// (MenuRoom.hlsl), and the word is left hanging where the menu has its title. StudioIntro.shader has the two
// passes that call this: Bake writes how far every point is from each line of letters into a
// texture, once, and Film draws a moment of the film from that.
//
// Kept to what HLSL and GLSL have in common, so art/intro/preview.py can run this very file in
// a browser and save the film as a video: no implicit widening of a number to a vector, no
// saturate on the left of an assignment, textures only through SDF(), GUNS(), GUNS2() and MARKS(). DOCK is
// where the menu has its title: its middle and its width, 0 to 1 across the screen, and 1 if known.

#include "StudioIntroTimes.hlsl"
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
//
// Flat: two plain colours on black, and nothing pretending to be solid.

#define LOGO_SCALE 0.90
#define LOGO_LIFT 0.09

static const float3 NXT_BLUE = float3(0.020, 0.135, 0.600);
static const float3 BIT_WHITE = float3(0.86, 0.89, 0.93);
static const float3 COLD = float3(0.74, 0.86, 1.0);
static const float3 MUZZLE = float3(1.0, 0.70, 0.42);
// As dark as it gets.
static const float3 NIGHT = float3(0.0008, 0.0011, 0.0016);

// The name on: off, struck, steady, and cut in two steps.
float Shown(float t)
{
    if (t < T_SLAM) return 0.0;
    return lerp(1.0, 0.14, Smooth(T_OUT, T_OUT + 0.06, t)) * (1.0 - Smooth(T_OUT + 0.12, T_DARK - 0.05, t));
}

float3 Studio(float2 p, float t, float pixel)
{
    float since = t - T_SLAM;
    // A slow push in, all the way through, and one heavy knock.
    p += Shake(since, 0.018);
    p /= 0.955 + 0.0145 * t;
    float shown = Shown(t);
    float3 col = NIGHT;

    float2 q = float2(p.x, p.y - LOGO_LIFT) / LOGO_SCALE;
    float2 d = Letters(q).xy;
    float soft = pixel / LOGO_SCALE * 1.2;
    float3 colour = d.x < d.y ? NXT_BLUE : BIT_WHITE;
    if (since < 0.0)
    {
        // In the dark, one line goes slowly across, and draws the edges of what is there as it passes.
        float going = Smooth(T_RAKE, T_RAKE + 0.5, t) * (1.0 - Smooth(T_SLAM - 0.34, T_SLAM - 0.12, t));
        float at = lerp(-2.05, 1.95, Ramp(T_RAKE, T_SLAM - 0.20, t));
        float behind = at - q.x;
        float outline = 1.0 - Smooth(0.0030, 0.0030 + soft * 1.2, abs(min(d.x, d.y)));
        float drawn = behind > 0.0 ? exp(-behind * 1.15) : 0.0;
        col += lerp(colour, BIT_WHITE, 0.25) * outline * drawn * going * 0.42;
        col += COLD * exp(-Square(behind / (soft * 1.1))) * (1.0 - Smooth(0.30, 0.44, abs(q.y))) * going * 0.75;
        return col;
    }
    // Struck: there all at once, white for a frame or two.
    col = lerp(col, lerp(colour, float3(1.0, 1.0, 1.0), 0.65 * exp(-since * 26.0)) * shown, Fill(min(d.x, d.y), soft));

    if (t > T_LINE && shown > 0.0)
    {
        float scale = 0.56;
        q = float2(p.x, p.y + 0.37) / scale;
        // Each letter comes up, from the middle outwards.
        float up = Smooth(0.0, 0.75, t - T_LINE - 0.40 * abs(q.x) / LINE_HALF);
        col = lerp(col, float3(0.50, 0.54, 0.60) * shown, Fill(Letters(q).w, pixel / scale * 1.2) * up);
    }
    return col;
}

// ---------------------------------------------------------------------------- the guns
//
// Pictures of the game's own guns (art/intro/render_guns.py) that hold no colour, only how bright
// each point is under its own muzzle's fire (x) and under a thin light along its edges (y), and
// whether there is gun there (z).

// How bright gunfire is some time after the shot: a crack of light, then burning gas.
float Fired(float since)
{
    if (since < 0.0) return 0.0;
    return exp(-since * 26.0) + 0.16 * exp(-since * 6.0);
}

float3 Unbent(float3 v) { return float3(v.x / max(1.0 - v.x, 0.02), v.y / max(1.0 - v.y, 0.02), v.z); }

// One gun's picture: six are on the first sheet, six on the second.
float3 Hero(float which, float2 at, float lod)
{
    if (at.x < 0.0 || at.x > 1.0 || at.y < 0.0 || at.y > 1.0) return float3(0.0, 0.0, 0.0);
    float second = which > 5.5 ? 1.0 : 0.0;
    which -= 6.0 * second;
    float down = floor(which * 0.5);
    float across = which - 2.0 * down;
    at = clamp(at, 0.002, 0.998);
    at = float2((across + at.x) * 0.5, 1.0 - (down + 1.0 - at.y) * lerp(0.28125, 0.33333, second));
    if (second > 0.5) return Unbent(GUNS2(at, lod).xyz);
    return Unbent(GUNS(at, lod).xyz);
}

// The flame, a few frames of it: ragged tongues out of the muzzle, white at the root.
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

// The same, out of the side of a picture: long ahead of the muzzle, short behind it.
float3 Jet(float2 off, float2 along, float since, float size)
{
    float2 o = float2(dot(off, along), dot(off, float2(-along.y, along.x)));
    o.x *= o.x > 0.0 ? 0.48 : 1.9;
    return Flame(o, since, size);
}

// An empty case, thrown out: brass, turning over, some time after its shot.
float4 Case(float2 p, float2 from, float side, float s, float seed, float size, float pixel)
{
    float out_ = 0.55 + 0.75 * Hash1(seed);
    float2 at = from + float2(side * out_ * s, (1.75 + 0.7 * Hash1(seed + 4.0)) * s - 3.1 * s * s);
    // It comes past the camera as it goes.
    size *= 1.0 + 1.6 * s;
    float2 q = Turn(p - at, -(seed * 2.0 + side * (13.0 + 9.0 * Hash1(seed + 9.0)) * s));
    float long_ = 0.060 * size;
    // Narrower at the neck.
    float wide = size * lerp(0.0165, 0.0095, Smooth(0.28, 0.52, q.x / long_));
    float d = max(abs(q.x) - long_, abs(q.y) - wide);
    float round_ = clamp(q.y / wide, -1.0, 1.0);
    float shade = 0.10 + 0.55 * pow(max(1.0 - abs(round_ - 0.35), 0.0), 3.0) + 0.16 * pow(max(1.0 - abs(round_ + 0.55), 0.0), 4.0);
    shade *= 1.0 - 0.6 * exp(-Square((q.x + long_ * 0.86) / (0.05 * long_)));
    return float4(float3(1.0, 0.66, 0.30) * shade, Fill(d, pixel * 2.0 + 0.0035 * size));
}

float3 Shots(float2 p, float t, float pixel)
{
    // Which cut this is, and what build_intro.py says about it.
    int cut = 0;
    LOOP for (int k = 1; k < CUTS; k++) if (t >= CUT[k * 3].x) cut = k;
    float4 what = CUT[cut * 3];
    float4 where = CUT[cut * 3 + 1];
    float4 how = CUT[cut * 3 + 2];
    float2 middle = CUT_AT[cut].xy;
    float which = floor(what.y);
    float turned = what.y - which > 0.25 ? -1.0 : 1.0;
    float2 along = float2(where.z * turned, where.w);
    float size = how.x;
    float into = t - what.x;
    float since = what.w > 0.5 ? t - what.z : -1.0;
    if (since >= BURST && what.w > 1.5) since -= BURST;
    if (since >= BURST && what.w > 2.5) since -= BURST;
    // The first six cuts and the last are held still in the dark; the ones between come in on a swing of the camera.
    float quick = t >= CUT[15].x && t < CUT[42].x ? 1.0 : 0.0;
    float handled = t < CUT[12].x ? 1.0 : 0.0;

    // It jumps back and up, and settles.
    float side = along.x < 0.0 ? 1.0 : -1.0;
    float kick = since < 0.0 ? 0.0 : exp(-since * 9.0) * (1.0 - exp(-since * 80.0));
    float2 o = p + Shake(since, 0.026 * size);
    // (Something pushed home: a knock, and the camera feels it.)
    if (handled > 0.5) o += Shake(into, 0.016) * step(0.001, CUT[cut * 3 - (cut > 0 ? 3 : 0)].x) * (cut == 1 || cut == 3 ? 1.0 : 0.0);
    float swing = quick * exp(-into * 34.0);
    float2 way = float2(cut - 2 * (cut / 2) == 0 ? 1.0 : -1.0, 0.16);
    float zoom = how.y + how.z * into;
    float2 from = Turn((where.xy - middle) * float2(3.55556 * turned, 2.0) * zoom, -how.w);
    float2 moved = o + way * 1.1 * swing;
    float2 at = Turn(moved + along * 0.17 * size * kick, side * 0.075 * size * kick + how.w) / zoom;
    float2 uv = float2(at.x * turned / 1.77778, at.y) * 0.5 + middle;
    float3 gun;
    if (swing > 0.02)
    {
        // Smeared as far as it goes in a frame.
        float2 smear = way * 0.42 * swing * float2(turned / 1.77778, 1.0) * 0.5 / zoom;
        gun = float3(0.0, 0.0, 0.0);
        // (Each pixel starts at its own place along the smear, so that there are no steps in it.)
        float start = Hash2(p * 731.0 + frac(t * 7.13) * 61.0);
        LOOP for (int m = 0; m < 14; m++) gun += Hero(which, uv + smear * ((float(m) + start) / 14.0 - 0.5) * 2.0, 2.0) / 14.0;
    }
    else gun = Hero(which, uv, 0.0);
    if (cut == 0)
    {
        // The magazine, which is in the picture's lower corner by itself, comes up into its well.
        float up = lerp(-0.30, 1.0, pow(clamp(into / (T_MAG - what.x), 0.0, 1.0), 1.4));
        // (Further from the camera as it rises, so smaller. MAG_LOW and MAG_HOME are one corner of it in the two pictures.)
        float2 from_ = MAG_LOW + (uv - lerp(MAG_LOW, MAG_HOME, up)) / lerp(1.0, MAG_GROWS, up);
        if (uv.y < 0.40 && uv.x < 0.67) gun = float3(0.0, 0.0, 0.0);
        float3 mag = Hero(which, from_, 0.0) * step(from_.y, 0.40) * step(from_.x, 0.67);
        // Below what that picture has of it, it is taken from the one where it is home.
        float2 low = MAG_HOME + (from_ - MAG_LOW) * MAG_GROWS;
        if (from_.y < MAG_LOW.y) mag = Hero(which + 1.0, low, 0.0) * step(low.x, 0.6340);
        // It goes in past the well's far side and behind the near one: that is, behind what is above the lip.
        float lip = WELL.y - max((uv.x - WELL.x) * WELL.z, (WELL.x - uv.x) * WELL.w);
        float infront = 1.0 - Smooth(lip - 0.003, lip, uv.y);
        gun = lerp(gun + mag * (1.0 - Smooth(0.0, 0.4, gun.z)), mag + gun * (1.0 - mag.z), infront);
    }

    float fire = Fired(since);
    // Somebody's thin light: along the guns in the dark, and along the last.
    float torch = 0.10 * exp(-max(since, 0.0) * 3.0) * step(0.0, since);
    float body = 0.0;
    if (handled > 0.5)
    {
        // Going home, it catches the light.
        float home = cut == 1 || cut == 3 ? 1.0 : 0.0;
        torch = lerp(0.35 + 1.2 * into, 0.50 + 1.10 * exp(-into * 7.0), home) * Smooth(0.0, 0.05, into + home);
        // (The magazine and its well are flat and black: they need more of it than the round bolt.)
        body = torch * (cut < 2 ? 0.85 : 0.30);
        torch *= cut < 2 ? 1.5 : 1.0;
    }
    if (cut == 4 && since < 0.0)
    {
        float on = Smooth(0.0, 0.10, into);
        torch = on * (0.16 + 1.25 * exp(-Square((p.x - lerp(1.3, -1.2, into * 4.0)) * 1.4)));
    }
    if (quick > 0.5)
    {
        // Between the shots they are never quite dark: it is the guns that are to be seen, not the flashes.
        torch = 0.42;
        body = 0.12;
        fire *= which == 4.0 ? 1.0 : 0.60;
    }
    if (which == 4.0) torch = lerp(0.42, 0.05, Smooth(0.25, 0.60, since));
    if (which == 5.0)
    {
        float on = Smooth(T_AIM - 0.08, T_AIM + 0.22, t) * (1.0 - Smooth(T_SHOT - 0.14, T_SHOT - 0.05, t));
        torch = on * (0.55 + 0.75 * exp(-max(t - T_HAMMER, 0.0) * 7.0) * step(T_HAMMER, t));
    }
    float3 lit = MUZZLE * gun.x * fire * 3.8 + COLD * (gun.y * (torch * 2.6 + fire * 0.60) + gun.x * body);
    float3 col = NIGHT;
    // The air behind it.
    from -= way * 1.1 * swing + along * 0.17 * size * kick;
    float2 off = o - from;
    float smoke = Cloud(p * 1.7 + float2(-along.x * since * 0.5, -t * 0.12) + which * 5.0);
    col += COLD * 0.010 * quick * smoke * smoke;
    col += MUZZLE * fire * (0.004 + 0.10 * smoke * smoke) * exp(-length(off) * 1.55);
    col = lerp(col, lit, gun.z);
    if (since >= 0.0 && which != 5.0)
    {
        // Smoke off the muzzle, lit by what is left of the fire; and the fire itself.
        float grown = 1.0 - exp(-since * 5.0);
        float2 s = (off - along * 0.35 * grown) / (0.16 + 0.75 * grown);
        float thick = Smooth(0.34, 0.80, Cloud(s * 2.2 + float2(which * 3.0, -since * 0.8))) * exp(-dot(s, s) * 1.5) * exp(-since * 1.4) * Smooth(0.01, 0.10, since);
        col = lerp(col, MUZZLE * fire * 0.5 + COLD * 0.012, clamp(thick, 0.0, 0.85));
        col += Jet(off, along, since, size);
        col += MUZZLE * 0.030 * size * exp(-since * 60.0) * exp(-length(off) * 0.8);
        // What each shot leaves behind. (A pump gun keeps its own until it is worked.)
        if (which != 1.0)
        {
            LOOP for (int n = 0; n < 3; n++)
            {
                float gone = t - what.z - float(n) * BURST;
                if (gone > 0.0 && float(n) + 0.5 < what.w)
                {
                    float slow = which == 4.0 ? 0.62 : 1.0;
                    float4 brass = Case(p, float2(from.x * 0.25 - along.x * 0.18, 0.10 + 0.10 * from.y), -along.x, gone * slow, float(cut) * 3.0 + float(n), which == 4.0 ? 2.6 : 1.35, pixel);
                    col = lerp(col, brass.xyz * (COLD * 0.55 + MUZZLE * fire * 2.6), brass.w);
                }
            }
        }
    }
    return col;
}

// ---------------------------------------------------------------------------- RECOIL
//
// A room, not a drawing: the word is a hand's breadth of solid steel standing off a concrete wall
// that has guns hanging on it. x is to the right, y up, z towards you; the front of the word is at
// z 0 and the wall behind it at -WALL.

#define THICK 0.20
#define WALL 0.85
// How wide the lens is, and how far away it stands to have the word fill the picture.
#define LENS 2.34
// The part of the picture the word takes up once the camera is still: the menu's title is this.
static const float2 MARK = float2(1.60, 0.35);
// The two rows of guns: how wide and high each picture of a row is on the wall, and how far from the middle.
#define RACK_WIDE 5.50
#define RACK_HIGH 0.4297
#define RACK_AT 0.79

struct Light
{
    float3 at;
    float3 colour;
};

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

float3 Camera(float t) { return float3(0.0, 0.0, 2.36 - 0.075 * (min(t, T_FLY) - T_SHOT)); }

// The shot, from where you stand.
Light Fire(float t)
{
    Light l;
    l.at = float3(0.35, -0.42, 1.55);
    l.colour = MUZZLE * Fired(t - T_SHOT) * 8.0;
    return l;
}

// The lamp overhead: knocked on as the word slams home, then brought up.
Light Lamp(float t)
{
    float home = t - T_HOME;
    float on = 0.34 * Smooth(T_HOME - 0.02, T_HOME + 0.02, t) * (1.0 - 0.45 * exp(-max(home - 0.05, 0.0) * 30.0) * step(0.05, home)) + 0.66 * Smooth(T_HOME + 0.10, T_HOME + 1.20, t);
    Light l;
    l.at = float3(-0.35, 1.95, 1.45);
    l.colour = COLD * on * 3.6;
    return l;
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

// The guns on the wall, blurred by lod: lit by the lamp (x), from in front (y), and where they are (z).
float3 Rack(float2 on, float lod)
{
    float row = on.y > 0.0 ? 1.0 : 0.0;
    float2 at = float2(on.x / RACK_WIDE, (on.y - (row * 2.0 - 1.0) * RACK_AT) / RACK_HIGH) + 0.5;
    if (at.x < 0.0 || at.x > 1.0 || at.y < 0.0 || at.y > 1.0) return float3(0.0, 0.0, 0.0);
    // (Well inside its own strip of the picture, however blurred.)
    at.y = clamp(at.y, 0.012, 0.988);
    return Unbent(GUNS(float2(at.x, (row + at.y) * 0.078125), lod).xyz);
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

float3 Wall(float2 p, float t, float pixel)
{
    float3 eye = Camera(t);
    Light fire = Fire(t);
    Light lamp = Lamp(t);
    float back = Thrown(t);
    float2 along = p / LENS;
    float3 on = float3(eye.xy + along * (eye.z + WALL), -WALL);
    float jitter = Hash2(p * 613.0 + frac(t * 3.7) * 19.0);
    float3 stone = Concrete(on.xy);
    float under = 0.35 + 0.65 * Smooth(-0.05, 0.30, Letters(on.xy).z);
    // As sharp as the picture is.
    float lod = max(log2(pixel / LENS * (eye.z + WALL) / RACK_WIDE * 4096.0), 0.0);
    float3 gun = Rack(on.xy, lod);
    float3 col = NIGHT;

    float3 to = fire.at - on;
    float far = dot(to, to);
    float past = 1.0;
    if (fire.colour.x > 0.004)
    {
        past = Past(on, fire.at, back, jitter);
        float shade = 1.0 - 0.8 * Rack(on.xy + to.xy * 0.030, lod + 2.0).z;
        col += lerp(stone * (to.z / sqrt(far)) * shade * 3.4, float3(1.0, 1.0, 1.0) * gun.y * 0.55, gun.z) * fire.colour * past / (0.10 + far);
    }
    to = lamp.at - on;
    far = dot(to, to);
    if (lamp.colour.x > 0.002)
    {
        past = Past(on, lamp.at, back, jitter);
        // Each gun hangs a little off the wall: a tight shadow, and a loose one.
        float shade = (1.0 - 0.62 * Rack(on.xy + to.xy * 0.022, lod + 1.5).z) * (1.0 - 0.45 * Rack(on.xy + to.xy * 0.055, lod + 3.5).z);
        float spread = exp(-Square(on.x * 0.46));
        float3 wall = stone * (to.z / sqrt(far)) * under * shade * 1.75;
        float3 hung = float3(0.96, 0.98, 1.0) * (gun.x * 1.70 + gun.y * 0.25);
        // The word's shadow is long, but not black: the room gives a little back, most of it to bare metal.
        col += lerp(wall * lerp(0.16, 1.0, past), hung * lerp(0.42, 1.0, past), gun.z) * lamp.colour * spread / (0.10 + far);
    }
    return col;
}

// The word: rolled steel, knocked about, its edges rubbed bright. a: 1 where there is word.
float4 Word(float2 p, float t, float pixel)
{
    float3 eye = Camera(t);
    Light fire = Fire(t);
    Light lamp = Lamp(t);
    float back = Thrown(t);
    float2 along = p / LENS;
    float ahead = eye.z + back;               // to the front of the word
    float2 q = eye.xy + along * ahead;
    float soft = pixel / LENS * ahead * 1.2;
    float d = Letters(q).z;
    float cover = Fill(d, soft);
    float3 col = NIGHT;
    float solid = cover;

    if (cover < 1.0)
    {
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
            lit += OnSteel(at, normal, eye, fire.at, fire.colour, 0.55, steel);
            lit += OnSteel(at, normal, eye, lamp.at, lamp.colour, 0.55, steel) * 0.8;
            col = lit * (1.0 - 0.45 * met / THICK);
            solid = 1.0;
        }
    }

    if (cover > 0.0)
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
        float rough = lerp(0.50, 0.34, edge);
        float3 at = float3(q, -back);
        float3 lit = NIGHT;
        lit += OnSteel(at, normal, eye, fire.at, fire.colour, rough, steel);
        lit += OnSteel(at, normal, eye, lamp.at, lamp.colour, rough, steel) * 3.1;
        // What little the room gives back.
        lit += steel * lamp.colour * 0.0056 * (0.6 + 0.8 * normal.y);
        col = lerp(col, lit, cover);
    }
    return float4(col, solid);
}

// Gunsmoke, thinning, with the light of the shot in it; and the shot.
float3 Air(float3 col, float2 p, float t)
{
    float since = t - T_SHOT;
    float fire = Fired(since) * 3.6;
    float lamp = Lamp(t).colour.y / 3.1;
    float going = 1.0 - Smooth(T_FLY - 0.60, T_FLY + 0.10, t);
    float haze = Cloud(p * 1.5 + float2(t * 0.10, -t * 0.05));
    col += MUZZLE * fire * 0.036 * (0.3 + haze);
    float2 off = p - float2(0.38, -0.07);
    float grown = 1.0 - exp(-since * 2.6);
    float2 s = float2(off.x, off.y - 0.34 * since * grown) / (0.40 + 1.75 * grown);
    float warp = Cloud(s * 1.9 + float2(0.0, -since * 0.42));
    float thick = Cloud(s * 2.9 + 1.7 * float2(warp, -warp) + float2(3.0, -since * 0.65));
    thick = Smooth(0.30, 0.78, thick) * exp(-dot(s, s) * 1.2) * exp(-since * 0.95) * Smooth(0.02, 0.12, since);
    thick = clamp(thick * 1.25, 0.0, 0.93) * going;
    float3 smoke = MUZZLE * fire * 0.30 * exp(-length(off) * 0.9) + COLD * (0.012 + 0.115 * lamp) * (0.55 + 0.65 * warp) + float3(0.010, 0.009, 0.008) * exp(-since * 1.5);
    col = lerp(col, smoke, thick);
    // Straight at you: it fills the picture, and the first frame of it is mostly light.
    col += Flame(off, since, 1.5 + since * 9.0);
    col += float3(1.0, 0.84, 0.66) * 1.2 * exp(-since * 38.0);
    return col;
}

// ---------------------------------------------------------------------------- a frame

// A film's curve for the bright parts.
float3 Tone(float3 col)
{
    col = max(col, float3(0.0, 0.0, 0.0));
    return clamp(col * (1.0 + col * 0.12) / (1.0 + col * 0.62 + col * col * 0.12) * 1.22, 0.0, 1.0);
}

float3 Grain(float3 col, float2 at, float amount)
{
    col = pow(clamp(col, 0.0, 1.0), float3(0.4545, 0.4545, 0.4545)) + (Hash2(at) - 0.5) * amount;
    return pow(clamp(col, 0.0, 1.0), float3(2.2, 2.2, 2.2));
}

// The word by itself, as it ends up: art/intro/preview.py saves this as the menu's title.
float4 Title(float2 uv, float high)
{
    float4 word = Word((uv * 2.0 - 1.0) * MARK, T_END, 2.0 * MARK.y / high);
    return float4(Tone(word.xyz), word.w);
}

// uv: 0 to 1 across the picture. size: the picture in pixels. Straight alpha, linear colour.
float4 Film(float2 uv, float2 size, float t)
{
    float wide = size.x / size.y;
    // On a narrow screen everything is drawn smaller, so the names still fit across it.
    float fit = min(1.0, wide / 1.62);
    float2 whole = float2(wide, 1.0) / fit;
    float2 p = (uv * 2.0 - 1.0) * whole;
    float pixel = 2.0 / size.y / fit;
    // Darker towards the corners.
    float2 v = uv * 2.0 - 1.0;
    float corner = 1.0 - 0.38 * Smooth(0.5, 1.9, dot(v, v));
    float2 speck = uv * size + frac(t * 7.13) * 61.0;
    float3 col;

    // (Not with ?:, which in HLSL works out both.)
    if (t < T_SHOT)
    {
        if (t < T_DARK) col = Studio(p, t, pixel);
        else col = Shots(p, t, pixel) * corner;
        return float4(Grain(Tone(col), speck, 0.012), 1.0);
    }

    float since = t - T_SHOT;
    float2 knock = Shake(since, 0.085) + Shake(t - T_HOME, 0.030);
    if (t < T_FLY)
    {
        p += knock;
        float4 word = Word(p, t, pixel);
        col = word.xyz;
        if (word.w < 1.0) col = lerp(Wall(p, t, pixel), col, word.w);
        return float4(Grain(Tone(Air(col, p, t) * corner), speck, 0.012), 1.0);
    }

    // The camera pulls back. The lamp over the wall drops out for a moment, and when it is back the
    // wall is the menu's own picture of it (MenuRoom.hlsl), with a whole room around it.
    float u = Ramp(T_FLY, T_END - 0.08, t);
    u = u * u * u * (u * (u * 6.0 - 15.0) + 10.0);
    float2 to = float2(0.0, 0.0);
    float small = 0.92;
    if (DOCK.w > 0.5)
    {
        to = (DOCK.xy * 2.0 - 1.0) * whole;
        small = DOCK.z * whole.x / MARK.x;
    }
    float scale = exp(log(small) * u);
    float2 q = (p - to * u) / scale;
    float4 word = float4(0.0, 0.0, 0.0, 0.0);
    if (abs(q.x) < MARK.x && abs(q.y) < MARK.y)
    {
        // By the time it is small it is the menu's own picture, so there is nothing to see when that takes over.
        float same = Smooth(0.25, 0.60, u);
        if (same < 1.0)
        {
            word = Word(q, t, pixel / scale);
            word.xyz = Tone(word.xyz);
        }
        if (same > 0.0) word = lerp(word, MARKS(q / MARK * 0.5 + 0.5, max(log2(pixel / scale / (2.0 * MARK.x) * 1024.0), 0.0)), same);
    }
    if (DOCK.w < 0.5) word.w *= 1.0 - Smooth(T_END - 0.45, T_END - 0.05, t);
    float room = t < T_SWAP ? 1.0 : 0.0;
    float dark = 1.0 - Smooth(T_SWAP - 0.10, T_SWAP - 0.03, t) + Smooth(T_SWAP + 0.05, T_SWAP + 0.13, t);
    word.xyz *= lerp(0.16, 1.0, dark);
    float3 behind = float3(0.0, 0.0, 0.0);
    if (room > 0.0) behind = Tone(Air(Wall(q, t, pixel / scale), p, t) * corner * lerp(0.03, 1.0, dark));
    float alpha = word.w + room * (1.0 - word.w);
    col = (word.xyz * word.w + behind * room * (1.0 - word.w)) / max(alpha, 0.0001);
    return float4(Grain(col, speck, 0.012 * room), alpha);
}
