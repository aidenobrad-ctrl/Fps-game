// An explosion played from its sheet of 64 frames (Resources/Effects/Explosion.png, made by
// art/effects/build_explosion.py). The sheet's red is how brightly the smoke is lit, its green
// how hot the fire is there and its alpha how much is hidden. The fire's colour follows from its
// heat, from deep red to white, bright enough to catch the bloom; it adds to what is behind it
// while the smoke covers it. Between two frames it shows some of both, so it never steps. Like the
// other effects it has no LightMode tag, so the Universal Render Pipeline draws it as unlit.
Shader "Recoil/Explosion"
{
    Properties
    {
        _MainTex ("Sheet", 2D) = "black" {}
        _Smoke ("Smoke in full light", Color) = (0.21, 0.195, 0.175, 1)
        _Fire ("How bright the fire is", Float) = 7
        _Frame ("Frame", Float) = 0
        _Show ("How much of it shows", Float) = 1
    }

    SubShader
    {
        Tags { "Queue" = "Transparent" "RenderType" = "Transparent" "IgnoreProjector" = "True" }

        Pass
        {
            Blend One OneMinusSrcAlpha
            ZWrite Off
            Cull Off

            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #include "UnityCG.cginc"

            sampler2D _MainTex;
            half4 _Smoke;
            float _Fire, _Frame, _Show;

            struct appdata
            {
                float4 vertex : POSITION;
                float2 uv : TEXCOORD0;
            };

            struct v2f
            {
                float4 pos : SV_POSITION;
                float4 uv : TEXCOORD0;
                float next : TEXCOORD1;
            };

            // Eight to a row, the first at the top left.
            float2 Tile(float2 uv, float frame)
            {
                return (float2(fmod(frame, 8), 7 - floor(frame / 8)) + uv) / 8;
            }

            v2f vert (appdata v)
            {
                v2f o;
                o.pos = UnityObjectToClipPos(v.vertex);
                float frame = clamp(_Frame, 0, 63), first = floor(frame);
                o.uv = float4(Tile(v.uv, first), Tile(v.uv, min(first + 1, 63)));
                o.next = frame - first;
                return o;
            }

            half4 frag (v2f i) : SV_Target
            {
                half4 t = lerp(tex2D(_MainTex, i.uv.xy), tex2D(_MainTex, i.uv.zw), i.next);
                half h = t.g;
                half3 fire = half3(pow(h, 1.3), pow(saturate(h * 1.12 - 0.07), 2.1) * 0.62, pow(saturate(h * 1.25 - 0.3), 3) * 0.42);
                half3 lit = _Smoke.rgb * t.r * t.a + fire * _Fire;
                return half4(lit, t.a) * _Show;
            }
            ENDCG
        }
    }

    Fallback Off
}
