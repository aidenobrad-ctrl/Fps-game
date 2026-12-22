// Made by art/intro/build_intro.py: change it there. The moments of the start-up film, in seconds.
#ifndef RECOIL_INTRO_TIMES
#define RECOIL_INTRO_TIMES

#define T_RAKE 0.600
#define T_SLAM 3.000
#define T_LINE 3.750
#define T_OUT 5.400
#define T_DARK 5.750
#define T_MAG 6.100
#define T_BOLT 6.460
#define T_ONE 7.050
#define T_FIVE 9.020
#define T_AIM 9.860
#define T_HAMMER 10.220
#define T_SHOT 10.800
#define T_HOME 11.220
#define T_FLY 12.750
#define T_SWAP 13.050
#define T_BENCH 13.320
#define T_RACK 13.680
#define T_END 14.250
#define BURST 0.075
// One corner of the magazine in its two pictures, and its size in the second against the first.
#define MAG_LOW float2(0.3381, 0.0120)
#define MAG_HOME float2(0.3967, 0.4772)
#define MAG_GROWS 0.954
// The lip of its well: the near corner, and how steeply it falls to the right and to the left.
#define WELL float4(0.4349, 0.5567, 0.345, 0.702)

// The guns' cuts, three to each:
//   when it starts, the picture (plus a half if it is turned round), when it fires (0: it does not), how many times
//   where in the picture its muzzle is, and which way it points
//   the flame's size, how close the camera is, how much closer in a second, its tilt; the middle is in CUT_AT
#define CUTS 15
static const float4 CUT[45] =
{
    float4(5.830, 6.0, 0.000, 0.0),
    float4(0.0000, 0.0000, 0.000, 0.000),
    float4(0.00, 1.10, 0.250, 0.0000),
    float4(6.100, 7.0, 0.000, 0.0),
    float4(0.0000, 0.0000, 0.000, 0.000),
    float4(0.00, 1.17, 0.200, 0.0000),
    float4(6.330, 8.0, 0.000, 0.0),
    float4(0.0000, 0.0000, 0.000, 0.000),
    float4(0.00, 1.12, 0.600, 0.0000),
    float4(6.460, 9.0, 0.000, 0.0),
    float4(0.0000, 0.0000, 0.000, 0.000),
    float4(0.00, 1.17, 0.200, 0.0000),
    float4(6.800, 0.0, 7.050, 1.0),
    float4(0.1806, 0.6207, -0.993, -0.119),
    float4(0.62, 1.10, 0.160, 0.0000),
    float4(7.390, 1.0, 7.420, 1.0),
    float4(0.8206, 0.4103, 0.981, -0.196),
    float4(0.95, 1.10, 0.100, 0.0000),
    float4(7.700, 2.0, 7.720, 2.0),
    float4(0.1002, 0.5436, -1.000, 0.030),
    float4(0.66, 1.12, 0.100, 0.0000),
    float4(7.950, 10.0, 7.970, 3.0),
    float4(0.7700, 0.5072, 0.998, -0.069),
    float4(0.70, 1.10, 0.100, 0.0000),
    float4(8.200, 11.5, 8.220, 2.0),
    float4(0.1941, 0.6715, -0.999, 0.041),
    float4(0.60, 1.10, 0.100, 0.0000),
    float4(8.400, 3.0, 8.410, 2.0),
    float4(0.8801, 0.4613, 0.975, -0.222),
    float4(0.72, 1.16, 0.100, 0.0000),
    float4(8.560, 1.5, 8.570, 1.0),
    float4(0.8206, 0.4103, 0.981, -0.196),
    float4(0.80, 1.55, 0.100, 0.0873),
    float4(8.700, 2.5, 8.710, 1.0),
    float4(0.1002, 0.5436, -1.000, 0.030),
    float4(0.66, 1.45, 0.100, -0.0698),
    float4(8.820, 11.0, 8.825, 1.0),
    float4(0.1941, 0.6715, -0.999, 0.041),
    float4(0.60, 1.30, 0.100, 0.0873),
    float4(8.930, 4.0, 9.020, 1.0),
    float4(0.1592, 0.2829, -0.938, -0.347),
    float4(1.15, 1.10, 0.050, 0.0000),
    float4(9.760, 5.0, 10.800, 1.0),
    float4(0.6059, 0.4667, 0.000, 0.000),
    float4(0.00, 1.10, 0.042, 0.0000)
};
static const float4 CUT_AT[15] =
{
    float4(0.50, 0.46, 0.0, 0.0),
    float4(0.50, 0.46, 0.0, 0.0),
    float4(0.50, 0.50, 0.0, 0.0),
    float4(0.50, 0.50, 0.0, 0.0),
    float4(0.50, 0.50, 0.0, 0.0),
    float4(0.50, 0.50, 0.0, 0.0),
    float4(0.48, 0.50, 0.0, 0.0),
    float4(0.50, 0.50, 0.0, 0.0),
    float4(0.50, 0.50, 0.0, 0.0),
    float4(0.54, 0.50, 0.0, 0.0),
    float4(0.62, 0.48, 0.0, 0.0),
    float4(0.36, 0.52, 0.0, 0.0),
    float4(0.50, 0.50, 0.0, 0.0),
    float4(0.50, 0.50, 0.0, 0.0),
    float4(0.50, 0.50, 0.0, 0.0)
};

#endif
