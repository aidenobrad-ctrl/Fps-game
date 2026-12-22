// Made by art/menu/build_room.py: change it there. Where things are in the menu's room.
#ifndef RECOIL_MENU_ROOM_PARTS
#define RECOIL_MENU_ROOM_PARTS

// Metres from the camera: the wall, the two further back, the one in front.
#define FAR 6.40
#define PAIR 4.20
#define LEADER 2.60
// How much larger the pictures are than a 16:9 screen.
#define MARGIN 1.070
// How bright each group of lamps is.
#define GAINS float4(0.85, 1.00, 1.00, 1.25)
// In half-heights of the screen from its middle: the place for the title, the lamps, and each layer of people.
#define TITLE_AT float2(-0.97407, 0.53704)
#define LAMP_TITLE float2(-0.97407, 1.27778)
#define LAMP_BENCH float2(0.09259, 0.90115)
#define LAMP_RACK float2(1.25926, 0.85550)
#define PAIR_FROM float2(-0.61822, -1.07000)
#define PAIR_SIZE float2(1.85467, 1.39694)
#define LEADER_FROM float2(-0.08917, -1.07000)
#define LEADER_SIZE float2(0.78467, 1.56933)

#endif
