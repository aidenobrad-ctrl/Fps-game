// The room behind the main menu (see MenuRoom.hlsl), drawn into a texture by Client/UI/MenuRoom.cs.
// In Resources so that a built game always includes it.
Shader "Recoil/MenuRoom"
{
    Properties
    {
        _MainTex ("Unused", 2D) = "black" {}
        _Room0 ("The room by the lamp over the title", 2D) = "black" {}
        _Room1 ("By the lamp over the bench", 2D) = "black" {}
        _Room2 ("By the lamp over the racks", 2D) = "black" {}
        _Room3 ("By the light in front", 2D) = "black" {}
        _Pair ("The two further back, by each of the four", 2D) = "black" {}
        _Leader ("The one in front, by each of the four", 2D) = "black" {}
        _Mask ("Where they are: red the one in front, green the two", 2D) = "black" {}
        _Mark ("The menu's title", 2D) = "black" {}
        _Dock ("Where the menu has its title: middle, width, and 1 if known", Vector) = (0.5, 0.5, 0.5, 0)
        _Camera ("How far the camera has moved, and how far the lights are down", Vector) = (0, 0, 0, 0)
        _Sway ("A little more, looking at the same place; and the title's shadow", Vector) = (0, 0, 1, 0)
        _T ("Seconds into the start-up film, or past its end", Float) = 99
        _Clock ("Seconds, for what moves by itself", Float) = 0
        _Size ("The picture's size in pixels", Vector) = (1920, 1080, 0, 0)
    }

    CGINCLUDE
    #include "UnityCG.cginc"

    sampler2D _Room0;
    sampler2D _Room1;
    sampler2D _Room2;
    sampler2D _Room3;
    sampler2D _Pair;
    sampler2D _Leader;
    sampler2D _Mask;
    sampler2D _Mark;
    float4 _Dock;
    float4 _Camera;
    float4 _Sway;
    float4 _Size;
    float _T;
    float _Clock;

    #define ROOM0(at, lod) tex2Dlod(_Room0, float4((at).x, (at).y, 0.0, lod)).rgb
    #define ROOM1(at, lod) tex2Dlod(_Room1, float4((at).x, (at).y, 0.0, lod)).rgb
    #define ROOM2(at, lod) tex2Dlod(_Room2, float4((at).x, (at).y, 0.0, lod)).rgb
    #define ROOM3(at, lod) tex2Dlod(_Room3, float4((at).x, (at).y, 0.0, lod)).rgb
    #define PAIRS(at, lod) tex2Dlod(_Pair, float4((at).x, (at).y, 0.0, lod)).rgb
    #define LEADERS(at, lod) tex2Dlod(_Leader, float4((at).x, (at).y, 0.0, lod)).rgb
    #define MASK(at, lod) tex2Dlod(_Mask, float4((at).x, (at).y, 0.0, lod)).rgb
    #define MARKS(at, lod) tex2Dlod(_Mark, float4((at).x, (at).y, 0.0, lod))
    #define DOCK _Dock
    #define CAMERA _Camera
    #define SWAY _Sway
    #define LOOP [loop]
    #include "MenuRoom.hlsl"

    struct v2f
    {
        float4 pos : SV_POSITION;
        float2 uv : TEXCOORD0;
    };

    v2f vert (appdata_img v)
    {
        v2f o;
        o.pos = UnityObjectToClipPos(v.vertex);
        o.uv = v.texcoord;
        return o;
    }
    ENDCG

    SubShader
    {
        Cull Off
        ZWrite Off
        ZTest Always
        Blend Off

        Pass
        {
            Name "Room"
            CGPROGRAM
            #pragma target 3.5
            #pragma vertex vert
            #pragma fragment frag
            float4 frag (v2f i) : SV_Target { return float4(Room(i.uv, _Size.xy, _T, _Clock), 1.0); }
            ENDCG
        }
    }

    Fallback Off
}
