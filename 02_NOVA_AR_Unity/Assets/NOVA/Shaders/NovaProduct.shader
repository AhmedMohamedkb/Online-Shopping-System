// The same lighting as the web store's 3D products (01_interface/nova3d.js): vertex colours, a key light,
// a fill light, a highlight and a coloured rim. Vertex alpha is "glow": 1 = screen / LED, ignores the light.
Shader "NOVA/Product"
{
    Properties  // what can be changed from outside
    {
        _MainTex ("Color picture", 2D) = "white" {}  // from the product's .glb; plain white for the models built in code
        _Glow ("Rim glow", Color) = (0.63, 0.56, 1, 1)  // colour of the edge glow (set per style by NovaARViewer)
    }
    SubShader  // how it is drawn
    {
        Tags { "RenderType" = "Opaque" "Queue" = "Geometry" }  // a normal solid object
        Cull Off                                             // draw both sides of every triangle
        Pass  // one step is enough
        {
            CGPROGRAM  // the code for the graphics card
            #pragma vertex vert        // the corner function below
            #pragma fragment frag      // the pixel function below
            #include "UnityCG.cginc"   // Unity's helper functions

            sampler2D _MainTex;  // the color picture
            float4 _Glow;              // the rim colour from Properties

            struct appdata { float4 vertex : POSITION; float3 normal : NORMAL; float4 color : COLOR; float2 uv : TEXCOORD0; };  // what each corner has
            struct v2f { float4 pos : SV_POSITION; float3 n : TEXCOORD0; float3 p : TEXCOORD1; float4 c : COLOR; float2 uv : TEXCOORD2; }; // passed to the pixel function

            v2f vert(appdata i)  // runs for every corner
            {
                v2f o;  // the result
                o.pos = UnityObjectToClipPos(i.vertex);                // position on the screen
                o.p = UnityObjectToViewPos(i.vertex);                  // position seen from the camera
                o.n = mul((float3x3)UNITY_MATRIX_IT_MV, i.normal);     // normal seen from the camera
                o.uv = i.uv;  // the place in the picture
                o.c = i.color;                                         // colour + glow
                return o;  // give it back
            }

            float4 frag(v2f i) : SV_Target  // runs for every pixel
            {
                i.c.rgb *= tex2D(_MainTex, i.uv).rgb;                  // the picture's color here
                float3 n = normalize(i.n), e = normalize(-i.p);        // surface normal, direction to the eye
                if (dot(n, e) < 0) n = -n;                       // both sides lit, like the web version
                float3 l = normalize(float3(-0.5, 0.9, 0.8)), h = normalize(l + e);  // key light from the top left, half vector for the shine
                float d = max(dot(n, l), 0), s = pow(max(dot(n, h), 0), 42), rim = pow(1 - max(dot(n, e), 0), 3);  // diffuse, shine, edge
                float fill = max(dot(n, normalize(float3(0.9, -0.1, 0.4))), 0);  // fill light from the right
                float3 c = i.c.rgb * (0.42 + 0.13 * n.y + 0.75 * d + 0.22 * fill) + 0.34 * s + _Glow.rgb * rim * 0.55;  // add it all up
                return float4(lerp(c, i.c.rgb * 1.08, i.c.a), 1);      // glowing parts keep their own colour
            }
            ENDCG  // the end of the code
        }
    }
}
