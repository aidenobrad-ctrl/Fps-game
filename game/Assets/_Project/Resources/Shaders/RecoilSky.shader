// Recoil's sky: a photographed sky wrapped round the level (latitude and longitude, from
// Resources/Sky), turned so its sun stands where the game's sun light shines from, with a real
// glow at the sun that is brighter than white, so it blooms. Below the horizon it fades into
// the haze that distant walls fade into too. It lives in Resources so a built game always
// includes it.
Shader "Recoil/Sky"
{
    Properties
    {
        [NoScaleOffset] _Sky ("Sky (latitude, longitude)", 2D) = "grey" {}
        _Turn ("Turn (0 to 1 is once round)", Float) = 0
        _Exposure ("Exposure", Float) = 1
        _Haze ("Haze at and below the horizon", Color) = (0.6, 0.62, 0.68, 1)
        _SunDirection ("Towards the sun", Vector) = (0, 1, 0, 0)
        [HDR] _SunColor ("Sun glow", Color) = (6, 5, 3.6, 1)
    }

    SubShader
    {
        Tags { "Queue" = "Background" "RenderType" = "Background" "PreviewType" = "Skybox" }

        Pass
        {
            Cull Off
            ZWrite Off

            CGPROGRAM
            #pragma vertex vert
            #pragma fragment frag
            #pragma target 3.0
            #include "UnityCG.cginc"

            sampler2D _Sky;
            float _Turn, _Exposure;
            half4 _Haze, _SunColor;
            float4 _SunDirection;

            struct v2f
            {
                float4 pos : SV_POSITION;
                float3 direction : TEXCOORD0;
            };

            v2f vert (float4 vertex : POSITION)
            {
                v2f o;
                o.pos = UnityObjectToClipPos(vertex);
                o.direction = vertex.xyz;
                return o;
            }

            half4 frag (v2f i) : SV_Target
            {
                float3 d = normalize(i.direction);
                float2 uv = float2(atan2(d.x, d.z) * 0.15915494 + 0.5 - _Turn, asin(clamp(d.y, -1, 1)) * 0.31830989 + 0.5);

                // The longitude jumps from one end of the picture to the other along one line of
                // the sky. Without this the jump would pick the smallest mipmap and draw a seam.
                float2 dx = ddx(uv), dy = ddy(uv);
                dx.x -= round(dx.x);
                dy.x -= round(dy.x);

                half3 sky = tex2Dgrad(_Sky, uv, dx, dy).rgb * _Exposure;
                sky = lerp(sky, _Haze.rgb, smoothstep(0.02, -0.06, d.y));

                float towards = saturate(dot(d, normalize(_SunDirection.xyz)));
                sky += _SunColor.rgb * (pow(towards, 3000) + 0.06 * pow(towards, 60));
                return half4(sky, 1);
            }
            ENDCG
        }
    }

    Fallback Off
}
