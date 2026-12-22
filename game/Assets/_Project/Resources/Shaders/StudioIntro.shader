// The start-up film (see StudioIntro.hlsl), drawn into textures by Client/UI/StudioIntro.cs.
// Pass 0 bakes the letters' distances once; pass 1 draws the moment _T, in seconds. In
// Resources so that a built game always includes it.
Shader "Recoil/StudioIntro"
{
    Properties
    {
        _MainTex ("Unused", 2D) = "black" {}
        _Letters ("The letters' distances, from pass 0", 2D) = "black" {}
        _Guns ("The guns: see art/intro/render_guns.py", 2D) = "black" {}
        _Guns2 ("The guns seen close, and two more", 2D) = "black" {}
        _Mark ("The menu's title", 2D) = "black" {}
        _Dock ("Where the menu has its title: middle, width, and 1 if known", Vector) = (0.5, 0.5, 0.5, 0)
        _T ("Seconds into the film", Float) = 0
        _Size ("The picture's size in pixels", Vector) = (1920, 1080, 0, 0)
    }

    CGINCLUDE
    #include "UnityCG.cginc"

    sampler2D _Letters;
    sampler2D _Guns;
    sampler2D _Guns2;
    sampler2D _Mark;
    float _T;
    float4 _Size;
    float4 _Dock;

    #define SDF(at) tex2Dlod(_Letters, float4((at).x, (at).y, 0.0, 0.0))
    #define GUNS(at, lod) tex2Dlod(_Guns, float4((at).x, (at).y, 0.0, lod))
    #define GUNS2(at, lod) tex2Dlod(_Guns2, float4((at).x, (at).y, 0.0, lod))
    #define MARKS(at, lod) tex2Dlod(_Mark, float4((at).x, (at).y, 0.0, lod))
    #define DOCK _Dock
    #define LOOP [loop]
    #include "StudioIntro.hlsl"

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
            Name "Bake"
            CGPROGRAM
            #pragma target 3.5
            #pragma vertex vert
            #pragma fragment frag
            float4 frag (v2f i) : SV_Target { return Bake(i.uv); }
            ENDCG
        }

        Pass
        {
            Name "Film"
            CGPROGRAM
            #pragma target 3.5
            #pragma vertex vert
            #pragma fragment frag
            float4 frag (v2f i) : SV_Target { return Film(i.uv, _Size.xy, _T); }
            ENDCG
        }
    }

    Fallback Off
}
