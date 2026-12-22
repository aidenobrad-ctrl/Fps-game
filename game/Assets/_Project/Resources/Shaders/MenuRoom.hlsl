// The room behind the main menu: the armoury the start-up film ends in (art/menu/build_room.py
// renders it). It comes as light, not as finished pictures: the room, two soldiers and the one in
// front, each as four pictures, one for each group of lamps. Here they are added up, so a lamp can
// come on, flicker and hum by itself; moved past each other by how far away they are; and given
// air: the lamps' beams, and the dust in them.
//
// Kept to what HLSL and GLSL have in common, as StudioIntro.hlsl is, so that
// art/intro/preview.py can show it in a browser: textures only through ROOM(), PAIR(), LEADER(),
// MASK() and MARKS().
//
//   DOCK     where the menu has its title: middle and width, 0 to 1 across the screen; 1 if known
//   CAMERA   how far the camera has moved from where the pictures were taken: right and up (in
//            half-heights of the screen, at the wall), forward (metres), and how far the lights are down
//   SWAY     right and up again, but still looking at the same place on the wall (the mouse, and a
//            slow drift); and how much of the title's shadow there is

#include "StudioIntroTimes.hlsl"
#include "MenuRoomParts.hlsl"

static const float3 COLD_LAMP = float3(0.74, 0.86, 1.0);
static const float3 WARM_LAMP = float3(1.0, 0.70, 0.40);

float Hash(float n)
{
    float h = frac(n * 0.1031);
    h *= h + 33.33;
    h *= h + h;
    return frac(h);
}

float HashAt(float2 p)
{
    float3 q = frac(float3(p.x, p.y, p.x) * 0.1031);
    q += dot(q, q.yzx + 33.33) * float3(1.0, 1.0, 1.0);
    return frac((q.x + q.y) * q.z);
}

float Mist(float2 p)
{
    float sum = 0.0;
    float size = 0.5;
    LOOP for (int k = 0; k < 4; k++)
    {
        float2 i = floor(p);
        float2 f = p - i;
        f = f * f * (3.0 - 2.0 * f);
        sum += size * lerp(lerp(HashAt(i), HashAt(i + float2(1.0, 0.0)), f.x), lerp(HashAt(i + float2(0.0, 1.0)), HashAt(i + float2(1.0, 1.0)), f.x), f.y);
        p = float2(p.x * 1.6 - p.y * 1.2, p.x * 1.2 + p.y * 1.6) + 7.3;
        size *= 0.5;
    }
    return sum;
}

float Between(float a, float b, float x)
{
    x = clamp((x - a) / (b - a), 0.0, 1.0);
    return x * x * (3.0 - 2.0 * x);
}

// The pictures hold x / (1 + x), so that nothing bright is cut off.
float3 Light(float3 v) { return v / max(float3(1.0, 1.0, 1.0) - v, float3(0.02, 0.02, 0.02)); }

// How far along the film's last flight is, 0 to 1; the same curve as in StudioIntro.hlsl.
float Flown(float film)
{
    float u = clamp((film - T_FLY) / (T_END - 0.08 - T_FLY), 0.0, 1.0);
    return u * u * u * (u * (u * 6.0 - 15.0) + 10.0);
}

// A lamp, some time after its switch is thrown: it catches, drops out, catches again and warms.
float Struck(float since)
{
    if (since < 0.0) return 0.0;
    if (since < 0.05) return 0.75;
    if (since < 0.11) return 0.10;
    if (since < 0.15) return 0.55;
    if (since < 0.19) return 0.18;
    return 1.0 + 0.30 * exp(-(since - 0.19) * 5.0);
}

// Every lamp now: over the title, over the bench, over the racks, and the light from the front.
float4 Lamps(float film, float clock)
{
    float4 on = float4(Struck(film - T_SWAP - 0.05), Struck(film - T_BENCH), Struck(film - T_RACK), Between(T_RACK + 0.10, T_END, film));
    // The one over the bench is not well: now and then it drops out for a moment.
    float turn = floor(clock / 9.0);
    float at = clock - turn * 9.0 - 2.0 - 5.0 * Hash(turn + 3.0);
    if (Hash(turn * 7.0 + 1.0) > 0.45 && at > 0.0 && at < 0.30) on.y *= 0.35 + 0.65 * step(0.4, Hash(floor(at * 24.0) + turn));
    on.y *= 0.985 + 0.03 * Hash(floor(clock * 12.0));
    on.z *= 0.990 + 0.02 * Hash(floor(clock * 12.0) + 40.0);
    return on;
}

float3 People(float3 behind, float3 a, float3 b, float3 c, float3 d, float mask, float4 on)
{
    return behind * (1.0 - mask) + Light(a) * on.x + Light(b) * on.y + Light(c) * on.z + Light(d) * on.w;
}

// The dust in one lamp's light: points on a slow drift, in squares of a grid.
float Dust(float2 p, float clock, float size, float layer)
{
    p = p / size + float2(clock * 0.11 + layer * 3.7, -clock * 0.06 + 0.25 * sin(clock * 0.21 + layer));
    float2 cell = floor(p);
    float2 in_ = p - cell - 0.5;
    float one = HashAt(cell + layer * 17.0);
    float2 where = 0.34 * float2(sin(clock * (0.3 + one) + one * 40.0), cos(clock * (0.25 + 0.7 * one) + one * 70.0));
    float far = length(in_ - where);
    return exp(-far * far * 900.0) * step(0.55, one) * (0.5 + 0.5 * sin(clock * (0.7 + one) + one * 90.0));
}

float3 RoomTone(float3 col)
{
    col = max(col, float3(0.0, 0.0, 0.0));
    return clamp(col * (1.0 + col * 0.12) / (1.0 + col * 0.62 + col * col * 0.12) * 1.22, 0.0, 1.0);
}

// uv: 0 to 1 across the screen. size: the picture in pixels. film: seconds into the start-up film,
// past its end when it is over. clock: seconds, for everything that moves by itself.
float3 Room(float2 uv, float2 size, float film, float clock)
{
    float wide = size.x / size.y;
    float2 p = float2((uv.x * 2.0 - 1.0) * wide, uv.y * 2.0 - 1.0);
    float2 plate = MARGIN * float2(1.77778, 1.0);

    // Large enough to cover the screen, and, as far as there is room, with the wall's bare place behind the title.
    float cover = max(1.0, wide / plate.x * 1.01);
    // How much smaller than the pictures (1440 lines) this is.
    float lod = max(log2(1440.0 / (MARGIN * size.y * cover)), 0.0);
    float2 to = float2((DOCK.x * 2.0 - 1.0) * wide, DOCK.y * 2.0 - 1.0);
    float2 spare = plate - float2(wide, 1.0) / cover;
    float2 shift = DOCK.w > 0.5 ? clamp(TITLE_AT - to / cover, -spare, spare) : float2(0.0, 0.0);
    float2 r = p / cover + shift;

    // During the flight the wall stays with the word, which goes from the middle to its place on the menu.
    float near = 1.0;
    float2 aside = float2(0.0, 0.0);
    if (film < T_END && DOCK.w > 0.5)
    {
        float u = Flown(film);
        float small = DOCK.z * wide / 1.60;
        near = small / exp(log(small) * u);
        aside = to / cover * (1.0 - u * near) + shift * (1.0 - near);
    }
    float ahead = FAR * (1.0 - near) + CAMERA.z;
    aside += CAMERA.xy;

    float4 on = Lamps(film, clock) * GAINS;
    float2 wall = r * (FAR - ahead) / FAR + aside;
    float2 at = clamp(wall / plate * 0.5 + 0.5, 0.0, 1.0);
    float3 col = Light(ROOM0(at, lod)) * on.x + Light(ROOM1(at, lod)) * on.y + Light(ROOM2(at, lod)) * on.z + Light(ROOM3(at, lod)) * on.w;

    // The word hangs off the wall: its shadow, thrown down by the lamp over it.
    if (DOCK.w > 0.5)
    {
        float2 half_ = float2(DOCK.z * wide, DOCK.z * wide * 0.21875) / cover;
        float2 off = wall - (to / cover + shift);
        float close = MARKS((off + float2(-0.004, 0.030)) / half_ * 0.5 + 0.5, 3.0).w;
        float loose = MARKS((off + float2(-0.010, 0.070)) / half_ * 0.5 + 0.5, 5.0).w;
        col *= (1.0 - 0.55 * close * SWAY.z) * (1.0 - 0.45 * loose * SWAY.z);
    }

    // The lamps' beams, and the air between here and the wall.
    float2 b = wall - LAMP_BENCH;
    float2 c = wall - LAMP_RACK;
    float smoke = Mist(wall * 1.5 + float2(clock * 0.035, -clock * 0.02));
    float reach = 0.09 + 0.62 * max(-b.y, 0.0);
    float beam_b = on.y * step(b.y, 0.0) * exp(-b.x * b.x / (reach * reach) * 1.6) * exp(b.y * 1.5) * (0.35 + 1.0 * smoke);
    reach = 0.09 + 0.62 * max(-c.y, 0.0);
    float beam_c = on.z * step(c.y, 0.0) * exp(-c.x * c.x / (reach * reach) * 1.6) * exp(c.y * 1.5) * (0.35 + 1.0 * smoke);
    float2 a = wall - LAMP_TITLE;
    reach = 0.16 + 0.80 * max(-a.y, 0.0);
    float beam_a = on.x * exp(-a.x * a.x / (reach * reach) * 1.5) * exp(a.y * 1.2) * (0.35 + smoke);
    float halo = on.y * exp(-length(b) * 5.0) + on.z * exp(-length(c) * 5.0);
    float3 air = WARM_LAMP * (0.075 * (beam_b + beam_c) + 0.16 * halo) + COLD_LAMP * 0.030 * beam_a;
    col += air * 0.65;

    // The two further back, and the one in front. Behind the camera, they are not there.
    float t = clock;
    float away = PAIR - ahead;
    if (away > 0.25)
    {
        float2 q = r * away / PAIR + aside * FAR / PAIR + SWAY.xy * (FAR / PAIR - 1.0);
        float up = Between(-0.35, 0.20, q.y);
        q += float2(0.0016 * sin(t * 0.53 + q.x), 0.0022 * sin(t * 1.25 + (q.x > 0.4 ? 2.1 : 0.0))) * up;
        float2 in_ = (q - PAIR_FROM) / PAIR_SIZE;
        if (in_.x > 0.0 && in_.x < 1.0 && in_.y > 0.0 && in_.y < 1.0)
        {
            float2 k = clamp(in_, 0.003, 0.997) * 0.5;
            col = People(col, PAIRS(k + float2(0.0, 0.5), lod), PAIRS(k + float2(0.5, 0.5), lod), PAIRS(k, lod), PAIRS(k + float2(0.5, 0.0), lod), MASK(in_, lod).y, on);
        }
    }
    col += air * 0.35;
    away = LEADER - ahead;
    if (away > 0.25)
    {
        float2 q = r * away / LEADER + aside * FAR / LEADER + SWAY.xy * (FAR / LEADER - 1.0);
        float up = Between(-0.75, 0.25, q.y);
        q += float2(0.0020 * sin(t * 0.47), 0.0036 * sin(t * 1.42)) * up;
        float2 in_ = (q - LEADER_FROM) / LEADER_SIZE;
        if (in_.x > 0.0 && in_.x < 1.0 && in_.y > 0.0 && in_.y < 1.0)
        {
            float2 k = clamp(in_, 0.003, 0.997) * 0.5;
            col = People(col, LEADERS(k + float2(0.0, 0.5), lod), LEADERS(k + float2(0.5, 0.5), lod), LEADERS(k, lod), LEADERS(k + float2(0.5, 0.0), lod), MASK(in_, lod).x, on);
        }
    }
    float shine = 0.04 + beam_a * 0.35 + beam_b + beam_c;
    col += float3(1.0, 0.86, 0.70) * shine * (0.55 * Dust(r + SWAY.xy * 0.8, clock, 0.16, 1.0) + 0.9 * Dust(r + SWAY.xy * 1.6, clock, 0.27, 2.0));

    // Darker behind the buttons and towards the corners; and darker everywhere when something else is being looked at.
    float arrived = Between(0.90, 1.0, near);
    float left = 1.0 - Between(-1.75, -0.15, p.x + (wide - 1.77778));
    float low = 1.0 - Between(0.15, 0.55, p.y);
    col *= 1.0 - arrived * left * low * 0.62;
    float2 v = uv * 2.0 - 1.0;
    col *= 1.0 - 0.42 * Between(0.55, 1.9, dot(v, v));
    col *= 1.0 - CAMERA.w;
    col = RoomTone(col);
    col = pow(col, float3(0.4545, 0.4545, 0.4545)) + (HashAt(uv * size + frac(clock * 7.13) * 61.0) - 0.5) * 0.012;
    return pow(clamp(col, 0.0, 1.0), float3(2.2, 2.2, 2.2));
}
