// The products. They come from the store's catalog folder (NovaCatalog.cs); the nine below are used only without it.
// A product with a model.glb shows that file. The others get a simple model of their kind, built here from rounded
// boxes, tubes and turned profiles. The shapes match the web store's models in 01_interface/nova3d.js.
using System;  // Func, Array
using System.Collections.Generic;  // List, Dictionary
using UnityEngine;  // Unity basics
using UnityEngine.Rendering;  // IndexFormat (meshes with many corners)

// One product: id, name, price and specs for the price tag.
public class NovaProduct
{
    public string Id, Name, Kind, Section = "", Glb;  // Glb: the path of its model file, or null
    public float[] Turn = { 0, 0, 0 };  // how the file must be turned to stand upright, in degrees round x, y and z
    public int Price;  // in Egyptian pounds
    public string[] Specs;      // "Label: value" lines for the price tag
    // makes one product
    public NovaProduct(string id, string name, int price, params string[] specs) { Id = Kind = id; Name = name; Price = price; Specs = specs; }
    public string PriceText => "EGP " + Price.ToString("N0");  // e.g. "EGP 14,999"
}

public static class NovaProducts  // the list of the products
{
    // id (also the Vuforia target name of the product's card), name, price (EGP), specs.
    static readonly NovaProduct[] Nine =  // used when the folders are missing
    {
        new NovaProduct("phone", "Phone", 14999, "Screen: 6.5 inch", "Storage: 128 GB", "Battery: All day"),  // the phone
        new NovaProduct("laptop", "Laptop", 27999, "Screen: 15.6 inch", "Memory: 16 GB", "Storage: 512 GB"),  // the laptop
        new NovaProduct("mouse", "Mouse", 499, "Connection: Wireless", "Buttons: 3", "Battery: Months of use"),  // the mouse
        // the watch
        new NovaProduct("watch", "Smart Watch", 3499, "Screen: 1.8 inch touch", "Health: Heart rate, sleep", "Water: Splash proof"),
        new NovaProduct("tv", "TV", 18999, "Screen: 55 inch", "Picture: 4K", "Smart apps: Built in"),  // the TV
        // the headphones
        new NovaProduct("headphones", "Headphones", 2499, "Connection: Bluetooth", "Battery: 30 hours", "Fit: Over-ear"),
        // the charger
        new NovaProduct("charger", "Charger Head", 599, "Power: 25 W", "Port: USB-C", "Works with: Phones, watches"),
        // the cable
        new NovaProduct("cable", "Charger Cable", 249, "Length: 1 metre", "Ends: USB-C to USB-C", "Charging: Fast"),
        new NovaProduct("tablet", "Tablet", 9999, "Screen: 11 inch", "Storage: 128 GB", "Battery: 10 hours"),  // the ninth product
    };

    static NovaProduct[] all;  // the products that were loaded
    public static NovaProduct[] All => all ??= NovaCatalog.Load(NovaCatalog.Folder()) ?? Nine;  // read once
    public static void Forget() { all = null; models.Clear(); }  // read the folders again

    static readonly Dictionary<string, NovaModel> models = new Dictionary<string, NovaModel>();  // models already loaded

    // What to draw for a product: its own file, or the built-in model of its kind.
    public static NovaModel ModelFor(NovaProduct p, Material look)
    {
        if (models.TryGetValue(p.Id, out var model) && model.Mesh) return model;  // it was made already
        if (p.Glb != null)  // it has its own file
            try { model = Glb.Load(p.Glb, p.Id, look, p.Turn); }  // read the file
            // say that it did not work
            catch (Exception e) { Debug.LogWarning("NOVA AR: " + p.Id + "/model.glb cannot be shown: " + e.Message); model = null; }
        else model = null;  // there is no file
        // the file, or the simple model
        return models[p.Id] = model ?? new NovaModel { Mesh = MeshFor(p.Kind), Materials = new[] { look } };
    }

    public static int IndexOf(string id) => Array.FindIndex(All, p => p.Id == id);  // position of a product id, or -1

    static readonly Dictionary<string, Mesh> cache = new Dictionary<string, Mesh>();  // models already built

    // A mesh of radius 1 around the origin.
    public static Mesh MeshFor(string id)
    {
        if (cache.TryGetValue(id, out var mesh) && mesh) return mesh;  // built before: reuse it
        NovaMesh m;  // the new shape
        switch (id)  // build the right model
        {
            case "phone": m = Phone(); break;  // a phone
            case "laptop": m = Laptop(); break;  // a laptop
            case "mouse": m = Mouse(); break;  // a mouse
            case "watch": m = Watch(); break;  // a watch
            case "tv": m = Tv(); break;  // a TV
            case "charger": m = Charger(); break;  // a charger
            case "cable": m = Cable(); break;  // a cable
            case "tablet": m = Tablet(); break;  // a tablet
            case "speaker": m = Speaker(); break;  // a speaker
            case "powerbank": m = PowerBank(); break;  // a power bank
            case "gamepad": m = Gamepad(); break;  // a game controller
            default: m = Headphones(); break;  // everything else
        }
        mesh = m.Done(id);  // finish it
        cache[id] = mesh;  // remember it
        return mesh;  // give it back
    }

    // ---------- helpers (same names as the JavaScript) ----------
    const float PI = Mathf.PI;
    static float sin(float a) => Mathf.Sin(a);  // a short name for the sine
    static float cos(float a) => Mathf.Cos(a);  // a short name for the cosine
    static float sp(float v, float e) => Mathf.Sign(v) * Mathf.Pow(Mathf.Abs(v), e);  // power that keeps the sign
    static Vector3 V(float x, float y, float z) => new Vector3(x, y, z);                 // short way to write a point
    static Color hex(string h) { ColorUtility.TryParseHtmlString(h, out var c); return c; }  // "#rrggbb" -> Color

    // A glowing screen picture: a gradient from a to b with a wave of c.
    static NovaMesh.Tint ScreenTint(Color a, Color b, Color c) => (u, v) =>
    {
        // is it inside the wave, and how far along
        float wave = v < 0.32f + 0.12f * sin(u * 5) ? 1 : 0, k = u * 0.5f + v * 0.5f;
        return new Color(a.r + (b.r - a.r) * k + wave * (c.r - 0.3f) * 0.25f,  // the red part
                         a.g + (b.g - a.g) * k + wave * (c.g - 0.3f) * 0.25f,  // the green part
                         a.b + (b.b - a.b) * k + wave * (c.b - 0.3f) * 0.25f);  // the blue part
    };
    static readonly NovaMesh.Tint SCREEN = ScreenTint(hex("#2b2160"), hex("#8a6bff"), hex("#ff9fd0"));  // the screen picture used on every product

    // Round plate or pin facing +z.
    static void Pin(NovaMesh m, Vector3 p, float r, float h, Color color, float glow = 0)
    {
        m.Surf(3, 28, (u, v) =>  // a round surface
        {
            int k = Mathf.RoundToInt(u * 3);  // which ring of the pin
            float rr = new[] { r, r, r * 0.9f, 0 }[k], zz = new[] { 0, h * 0.9f, h, h }[k], t = v * 2 * PI;  // side, then a slightly smaller top
            return V(p.x + rr * cos(t), p.y + rr * sin(t), p.z + zz);  // the point on the ring
        }, NovaMesh.Solid(color), glow);  // with this color
    }

    // ---------- the products ----------
    static NovaMesh Headphones()
    {
        Color body = hex("#2d2a45"), P = hex("#12121a"), A = hex("#a190ff");  // body, pads, accent
        float W = 0.74f, cup = 0.42f, deep = 0.24f;                            // half width, ear cup size and depth
        var m = new NovaMesh();  // a new shape
        Func<float, Func<float, Vector3>> arc = r => t => { float a = PI * (1 - t); return V(r * cos(a), 0.1f + r * 1.02f * sin(a), 0); };  // the headband's half circle
        m.Tube(48, arc(W + 0.06f), 0.035f, body, r2: 0.13f);                    // headband
        m.Tube(40, t => arc(W - 0.005f)(0.14f + t * 0.72f), 0.05f, P, r2: 0.12f);  // soft pad under the band
        foreach (int s in new[] { -1, 1 })  // left and right side
        {
            float x = s * (W + 0.06f);  // the place of this side
            m.Tube(10, t => V(x, 0.14f - t * 0.2f, 0), 0.03f, A, r2: 0.07f);                       // slider
            foreach (int z in new[] { -1, 1 })                                                       // yoke
                // half of the holder
                m.Tube(14, t => V(x, -0.1f - sin(t * PI / 2) * 0.17f, z * (0.05f + (cup + 0.02f) * sin(t * PI / 2) * 0.98f)), 0.026f, A, refDir: V(1, 0, 0));
            var o = V(s * (W - 0.08f), -0.28f, 0);  // centre of the ear cup
            m.LatheX(o, s, new[,] { { 0, cup * 0.55f }, { 0, cup * 0.98f }, { deep * 0.5f, cup }, { deep * 0.85f, cup * 0.9f }, { deep, cup * 0.66f }, { deep, 0 } }, body);  // ear cup shell
            m.LatheX(o, s, new[,] { { deep + 0.004f, cup * 0.62f }, { deep + 0.02f, cup * 0.56f }, { deep + 0.02f, 0 } }, A);  // ring on the outside
            m.LatheX(o, s, new[,] { { deep + 0.022f, cup * 0.4f }, { deep + 0.032f, cup * 0.36f }, { deep + 0.032f, 0 } }, body);  // centre cap
            m.Surf(36, 14, (u, v) =>                                                                 // ear cushion
            {
                // the angles, and how far from the middle
                float a = u * 2 * PI, b = v * 2 * PI, r = cup * 0.74f + cup * 0.24f * cos(b);
                return V(o.x - s * (0.05f - 0.08f * sin(b)), o.y + r * cos(a), r * sin(a));  // the point on the cushion
            }, NovaMesh.Solid(P));  // with the color of the pad
        }
        return m;  // the finished shape
    }

    static NovaMesh Speaker()  // a speaker
    {
        var m = new NovaMesh();  // a new shape
        Color B = hex("#2f7f8f"), D = hex("#1b1c28"), A = hex("#a190ff"), rib = hex("#27697a");  // its colors
        float L = 0.95f, R = 0.42f;  // its size
        // the round body
        m.LatheX(V(-L, 0, 0), 1, new[,] { { 0, R * 0.9f }, { 0.06f, R }, { 2 * L - 0.06f, R }, { 2 * L, R * 0.9f } }, B);
        for (int i = 1; i < 16; i++) m.LatheX(V(-L + i * 0.119f, 0, 0), 1, new[,] { { 0, R + 0.001f }, { 0.012f, R + 0.012f }, { 0.024f, R + 0.001f } }, rib);   // fabric ribs
        foreach (int s in new[] { -1, 1 })  // both ends
        {
            // the round plate at the end
            m.LatheX(V(s * L, 0, 0), s, new[,] { { 0, R * 0.92f }, { 0.05f, R * 0.86f }, { 0.02f, R * 0.72f }, { 0, R * 0.3f }, { 0.04f, R * 0.2f }, { 0.05f, 0 } }, D);
            // the small light in the middle
            m.LatheX(V(s * L, 0, 0), s, new[,] { { 0.052f, R * 0.2f }, { 0.056f, R * 0.14f }, { 0.056f, 0 } }, A, 0.4f);
            m.Blob(V(s * 0.55f, -R - 0.02f, 0), V(0.14f, 0.05f, 0.2f), 0.5f, D, 0, 10);  // the feet
        }
        // three buttons on the top
        for (int i = 0; i < 3; i++) m.Blob(V(-0.24f + i * 0.24f, R + 0.005f, 0.06f), V(0.07f, 0.025f, 0.06f), 0.6f, D, 0, 10);
        return m;  // the finished shape
    }

    static NovaMesh PowerBank()  // a power bank
    {
        var m = new NovaMesh();  // a new shape
        m.Blob(V(0, 0, 0), V(0.48f, 0.92f, 0.17f), 0.24f, hex("#4d5bd6"), 0, 26);  // the body
        m.Blob(V(0, 0, 0.165f), V(0.4f, 0.82f, 0.012f), 0.2f, hex("#5f6df0"));  // the lighter front
        // four small lights, three of them are on
        for (int i = 0; i < 4; i++) m.Blob(V(-0.18f + i * 0.12f, -0.6f, 0.18f), V(0.03f, 0.03f, 0.008f), 1, hex(i < 3 ? "#4bde9f" : "#2b336e"), i < 3 ? 1 : 0.2f, 10);
        m.Blob(V(0, 0.93f, 0), V(0.13f, 0.015f, 0.045f), 0.6f, hex("#12121a"));  // the first socket
        m.Blob(V(0.26f, 0.93f, 0), V(0.09f, 0.013f, 0.04f), 0.4f, hex("#b9bccb"));  // the second socket
        var Y = NovaMesh.Solid(hex("#ffd24a"));                                                        // lightning sign
        // the upper half of the flash sign
        m.Surf(4, 4, (u, v) => V(-0.02f - 0.1f * u + 0.12f * v, 0.28f - 0.3f * u, 0.18f), Y, 0.8f);
        // the lower half of the flash sign
        m.Surf(4, 4, (u, v) => V(0.06f - 0.1f * u + 0.12f * v * (1 - u), 0.02f - 0.3f * u, 0.18f), Y, 0.8f);
        return m;  // the finished shape
    }

    static NovaMesh Gamepad()  // a game controller
    {
        var m = new NovaMesh();  // a new shape
        Color B = hex("#eceef6"), D = hex("#23232e"), K = hex("#12121a");  // its colors
        m.Blob(V(0, 0.08f, 0), V(0.78f, 0.4f, 0.17f), 0.62f, B, 0, 26);  // the body
        foreach (int s in new[] { -1, 1 })  // the left and the right side
        {
            m.Tube(22, t => V(s * (0.6f + 0.22f * sin(t * PI / 2)), 0.08f - 0.78f * t, -0.03f * t), 0.24f, B, r2: 0.17f, refDir: V(1, 0, 0), m: 18);   // grips
            m.Blob(V(s * 0.82f, -0.7f, -0.03f), V(0.17f, 0.19f, 0.24f), 1, B, 0, 14);  // the end of the handle
            m.Blob(V(s * 0.5f, 0.46f, -0.04f), V(0.2f, 0.06f, 0.1f), 0.6f, D, 0, 12);                  // shoulder buttons
            Pin(m, V(s * 0.27f, -0.12f, 0.13f), 0.17f, 0.05f, hex("#c9ccda"));  // the ring of the stick
            Pin(m, V(s * 0.27f, -0.12f, 0.16f), 0.075f, 0.09f, K);  // the stick
            m.Blob(V(s * 0.27f, -0.12f, 0.27f), V(0.12f, 0.12f, 0.035f), 0.8f, K, 0, 14);              // sticks
        }
        m.Box(V(-0.52f, 0.16f, 0.18f), V(0.14f, 0.045f, 0.025f), D);  // the cross, left and right
        m.Box(V(-0.52f, 0.16f, 0.18f), V(0.045f, 0.14f, 0.025f), D);  // the cross, up and down
        string[] c = { "#4bde9f", "#ff6f7d", "#5ec8ff", "#ffb238" };  // the colors of the round buttons
        // the places of the round buttons
        Vector3[] at = { V(0, 0.12f, 0), V(0.12f, 0, 0), V(-0.12f, 0, 0), V(0, -0.12f, 0) };
        // draw the four buttons
        for (int i = 0; i < 4; i++) m.Blob(V(0.52f + at[i].x, 0.16f + at[i].y, 0.185f), V(0.052f, 0.052f, 0.03f), 1, hex(c[i]), 0.4f, 12);
        m.Blob(V(0, 0.2f, 0.165f), V(0.16f, 0.09f, 0.015f), 0.4f, D);  // the touch area
        m.Blob(V(0, 0.02f, 0.17f), V(0.045f, 0.045f, 0.015f), 1, hex("#a190ff"), 0.8f, 10);  // the button in the middle
        return m;  // the finished shape
    }

    static NovaMesh Laptop()  // a laptop
    {
        var m = new NovaMesh();  // a new shape
        Color S = hex("#b9bcc9"), D = hex("#23232e");  // silver and dark
        m.Blob(V(0, -0.4f, 0.1f), V(1, 0.04f, 0.66f), 0.1f, S, 0, 22);  // base
        for (int i = 0; i < 5; i++) for (int j = 0; j < 13; j++) m.Box(V(-0.83f + j * 0.138f, -0.352f, -0.36f + i * 0.12f), V(0.058f, 0.008f, 0.048f), D);  // 5 x 13 keys
        m.Box(V(0, -0.358f, 0.5f), V(0.28f, 0.003f, 0.17f), hex("#9ea2b2"));  // touchpad
        Func<float, float, float, Vector3> L = (x, y, z) => { float a = -0.28f; return V(x, -0.38f + y * cos(a) - z * sin(a), -0.55f + y * sin(a) + z * cos(a)); };  // tilt the lid back
        m.Surf(22, 44, (u, v) =>  // lid
        {
            float p = (u - 0.5f) * PI, t = v * 2 * PI, e = 0.1f;  // the angles, and how sharp the edges are
            // the point on the lid
            return L(sp(cos(p), e) * sp(cos(t), e), 0.66f + 0.64f * sp(sin(p), e), 0.03f * sp(cos(p), e) * sp(sin(t), e));
        }, NovaMesh.Solid(D));  // with the dark color
        m.Surf(20, 16, (u, v) => L(-0.94f + 1.88f * u, 0.08f + 1.16f * v, 0.034f), SCREEN, 0.85f);  // screen
        return m;  // the finished shape
    }

    static NovaMesh Phone()  // a phone
    {
        var m = new NovaMesh();  // a new shape
        Color B = hex("#3b3f58"), K = hex("#101018");  // body and black
        m.Blob(V(0, 0, 0), V(0.44f, 0.9f, 0.05f), 0.14f, B, 0, 26);  // body
        m.Surf(16, 24, (u, v) => V(-0.395f + 0.79f * u, -0.845f + 1.69f * v, 0.053f), NovaMesh.Solid(K), 0.2f);  // black glass
        m.Surf(16, 24, (u, v) => V(-0.375f + 0.75f * u, -0.82f + 1.64f * v, 0.056f), SCREEN, 0.9f);  // screen
        Pin(m, V(0, 0.74f, 0.056f), 0.03f, 0.004f, K);  // front camera
        string[] icons = { "#4bde9f", "#ffb238", "#ffffff", "#ff6fb5" };  // the colors of the icons
        for (int i = 0; i < 4; i++) m.Blob(V(-0.27f + i * 0.18f, -0.68f, 0.06f), V(0.06f, 0.06f, 0.008f), 0.35f, hex(icons[i]), 0.8f, 10);  // 4 app icons
        m.Blob(V(-0.2f, 0.62f, -0.06f), V(0.17f, 0.2f, 0.035f), 0.3f, hex("#4a4f6d"));  // camera bump on the back
        foreach (var c in new[] { V(-0.26f, 0.7f, 0), V(-0.26f, 0.54f, 0), V(-0.13f, 0.62f, 0) }) m.Blob(V(c.x, c.y, -0.1f), V(0.06f, 0.06f, 0.025f), 1, K, 0, 12);  // 3 lenses
        m.Box(V(0.445f, 0.3f, 0), V(0.012f, 0.12f, 0.018f), hex("#5a5f80"));  // side button
        return m;  // the finished shape
    }

    static NovaMesh Mouse()  // a mouse
    {
        var m = new NovaMesh();  // a new shape
        Color B = hex("#3a3d55"), D = hex("#1b1c28");  // its colors
        m.Surf(26, 52, (u, v) =>  // the rounded top
        {
            float p = (u - 0.5f) * PI, t = v * 2 * PI, y = 0.36f * sp(sin(p), 0.9f);  // the angles, and the height
            // the point on the top
            return V(0.5f * sp(cos(p), 0.8f) * sp(cos(t), 0.85f), Mathf.Max(y, -0.1f), 0.82f * sp(cos(p), 0.8f) * sp(sin(t), 0.9f));
        }, NovaMesh.Solid(B));  // with the main color
        m.Blob(V(0, -0.1f, 0), V(0.49f, 0.03f, 0.8f), 0.6f, D);  // dark base
        Func<float, float> top = z => 0.362f * Mathf.Pow(Mathf.Max(0, 1 - Mathf.Pow(Mathf.Abs(z / 0.82f), 2.3f)), 0.5f);  // height of the top along its length
        m.Tube(26, t => V(0, top(0.1f + t * 0.6f) + 0.002f, 0.1f + t * 0.6f), 0.011f, D, refDir: V(1, 0, 0));   // line between the buttons
        m.Surf(1, 30, (u, v) => V((u - 0.5f) * 0.11f, 0.33f + 0.1f * cos(v * 2 * PI), 0.36f + 0.1f * sin(v * 2 * PI)), NovaMesh.Solid(hex("#a190ff")), 0.35f);  // scroll wheel
        return m;  // the finished shape
    }

    static NovaMesh Watch()  // a watch
    {
        var m = new NovaMesh();  // a new shape
        Color B = hex("#4d5066"), S = hex("#e0568f"), K = hex("#0c0c14");  // case, strap, black
        float a0 = 0.3f;  // gap in the strap behind the case
        m.Tube(60, t => { float a = a0 + t * (2 * PI - 2 * a0); return V(0, 0.78f * sin(a), -0.72f + 0.72f * cos(a)); }, 0.04f, S, r2: 0.25f, refDir: V(1, 0, 0));  // strap loop
        m.Blob(V(0, 0, 0.04f), V(0.41f, 0.48f, 0.12f), 0.34f, B, 0, 26);  // case
        m.Blob(V(0, 0, 0.115f), V(0.365f, 0.435f, 0.055f), 0.32f, K, 0.15f, 24);  // black glass
        Color g1 = hex("#4bde9f"), g2 = hex("#27453a"), p1 = hex("#ff6fb5"), p2 = hex("#4d2237");  // ring colours (bright and dark parts)
        m.Surf(1, 60, (u, v) => { float r = 0.2f + 0.045f * u; return V(r * cos(v * 2 * PI), r * sin(v * 2 * PI), 0.176f); }, (u, v) => v < 0.72f ? g1 : g2, 1);  // green activity ring
        m.Surf(1, 60, (u, v) => { float r = 0.13f + 0.04f * u; return V(r * cos(v * 2 * PI), r * sin(v * 2 * PI), 0.176f); }, (u, v) => v < 0.5f ? p1 : p2, 1);  // pink activity ring
        for (int i = 0; i < 3; i++) m.Box(V(-0.16f + i * 0.16f, -0.32f, 0.174f), V(0.055f, 0.02f, 0.002f), Color.white, 0.9f);  // 3 small bars
        m.LatheX(V(0.4f, 0.14f, 0.04f), 1, new[,] { { 0, 0.07f }, { 0.06f, 0.07f }, { 0.07f, 0.05f }, { 0.07f, 0 } }, hex("#8a8ea8"));  // crown
        return m;  // the finished shape
    }

    static NovaMesh Tv()  // a TV
    {
        var m = new NovaMesh();  // a new shape
        Color D = hex("#1c1b26"), G = hex("#3a3948");  // frame and grey
        m.Blob(V(0, 0.2f, 0), V(1.2f, 0.69f, 0.04f), 0.05f, D, 0, 22);  // frame
        m.Surf(24, 18, (u, v) => V(-1.15f + 2.3f * u, -0.43f + 1.27f * v, 0.043f), SCREEN, 0.9f);  // screen
        m.Blob(V(0, 0.1f, -0.06f), V(0.7f, 0.35f, 0.05f), 0.3f, G);  // back box
        foreach (int s in new[] { -1, 1 })  // two feet
        {
            // the front leg
            m.Tube(8, t => V(s * (0.66f + 0.06f * t), -0.45f - 0.22f * t, 0.16f * t), 0.03f, G, refDir: V(1, 0, 0));
            // the back leg
            m.Tube(8, t => V(s * (0.66f + 0.06f * t), -0.45f - 0.22f * t, -0.2f * t), 0.03f, G, refDir: V(1, 0, 0));
            m.Tube(8, t => V(s * 0.72f, -0.67f, -0.24f + 0.44f * t), 0.03f, G, refDir: V(1, 0, 0));  // the part on the table
        }
        return m;  // the finished shape
    }

    static NovaMesh Charger()  // a charger
    {
        var m = new NovaMesh();  // a new shape
        Color W = hex("#eef0f6"), K = hex("#2a2b38"), G = hex("#b9bccb");  // white, black, metal
        m.Blob(V(0, 0, 0), V(0.5f, 0.5f, 0.44f), 0.24f, W, 0, 26);  // body
        m.Blob(V(0, 0, 0.43f), V(0.17f, 0.06f, 0.03f), 0.6f, hex("#cdd1de"));                // USB-C socket
        m.Blob(V(0, 0, 0.452f), V(0.13f, 0.035f, 0.012f), 0.6f, K);  // socket hole
        m.Blob(V(0.3f, 0.32f, 0.44f), V(0.03f, 0.03f, 0.008f), 1, hex("#4bde9f"), 1, 8);  // green light
        m.Blob(V(0, 0, -0.46f), V(0.36f, 0.24f, 0.05f), 0.5f, W);  // back plate
        foreach (int s in new[] { -1, 1 })  // two plug pins
        {
            m.Tube(6, t => V(s * 0.2f, 0, -0.46f - t * 0.16f), 0.055f, K, refDir: V(1, 0, 0));  // the dark part of the pin
            m.Tube(8, t => V(s * 0.2f, 0, -0.6f - t * 0.24f), 0.05f, G, refDir: V(1, 0, 0));  // the metal part of the pin
            m.Blob(V(s * 0.2f, 0, -0.84f), V(0.05f, 0.05f, 0.04f), 1, G, 0, 10);  // its round end
        }
        return m;  // the finished shape
    }

    static NovaMesh Cable()  // a cable
    {
        var m = new NovaMesh();  // a new shape
        Color W = hex("#ff7fb8"), P = hex("#f4f5fa"), G = hex("#aab0c2");  // cable, plug, metal
        float R = 0.6f, turns = 3;  // coil radius and turns
        m.Tube(150, t => { float a = -PI / 2 + t * turns * 2 * PI, r = R + 0.03f * sin(t * 9); return V(r * cos(a), r * sin(a), (t - 0.5f) * 0.3f); }, 0.045f, W, m: 12);  // the coiled cable
        foreach (int s in new[] { -1, 1 })  // both ends
        {
            float z = s * 0.15f, y0 = -R - (s > 0 ? 0.03f * sin(9) : 0);  // where this end begins
            Func<float, Vector3> end = t => V(s * t * 0.55f, y0 - 0.16f * t * t, z);  // the free end
            m.Tube(16, end, 0.045f, W, m: 12);  // draw the end
            var e = end(1);  // the last point
            m.Blob(V(e.x + s * 0.14f, e.y - 0.03f, z), V(0.17f, 0.085f, 0.06f), 0.4f, P);  // plug body
            m.Blob(V(e.x + s * 0.36f, e.y - 0.05f, z), V(0.08f, 0.055f, 0.03f), 0.4f, G);  // USB-C tip
        }
        return m;  // the finished shape
    }

    // A tablet: like the phone, but wide and landscape.
    static NovaMesh Tablet()
    {
        var m = new NovaMesh();  // a new shape
        Color B = hex("#8a8ea8"), K = hex("#101018");  // silver body and black
        m.Blob(V(0, 0, 0), V(1.1f, 0.78f, 0.04f), 0.09f, B, 0, 26);  // thin wide body
        m.Surf(20, 16, (u, v) => V(-1.05f + 2.1f * u, -0.73f + 1.46f * v, 0.043f), NovaMesh.Solid(K), 0.2f);  // black glass
        m.Surf(24, 18, (u, v) => V(-0.98f + 1.96f * u, -0.66f + 1.32f * v, 0.046f), SCREEN, 0.9f);  // screen
        Pin(m, V(0, 0.695f, 0.044f), 0.018f, 0.004f, hex("#3a3d55"));  // front camera
        string[] icons = { "#4bde9f", "#ffb238", "#ffffff", "#ff6fb5", "#5ec8ff" };  // app icon colours
        for (int i = 0; i < 5; i++) m.Blob(V(-0.4f + i * 0.2f, -0.54f, 0.05f), V(0.065f, 0.065f, 0.008f), 0.35f, hex(icons[i]), 0.8f, 10);  // 5 app icons
        return m;  // the finished shape
    }
}

// Mesh builder: the C# version of the Mesh class in nova3d.js. Surfaces are given as fn(u, v) with u, v in 0..1.
// Points are in the web's coordinates (z towards the viewer); Done() turns them into Unity's (z away).
public class NovaMesh
{
    public delegate Vector3 Surface(float u, float v);  // a surface: (u, v) -> point
    public delegate Color Tint(float u, float v);       // a colour over the surface
    public static Tint Solid(Color c) => (u, v) => c;   // one colour everywhere

    readonly List<Vector3> pos = new List<Vector3>(), nrm = new List<Vector3>();  // corner positions and normals
    readonly List<Color> col = new List<Color>();  // corner colours (alpha = glow)
    readonly List<int> tri = new List<int>();      // triangles, 3 corner numbers each

    // Adds a surface as a grid of nu x nv squares, two triangles each.
    public NovaMesh Surf(int nu, int nv, Surface fn, Tint tint, float glow = 0)
    {
        const float E = 0.004f;  // small step for the normals
        int start = pos.Count;   // number of the first new corner
        for (int i = 0; i <= nu; i++)  // go through the grid
            for (int j = 0; j <= nv; j++)  // in both directions
            {
                float u = (float)i / nu, v = (float)j / nv;  // the place on the grid, from 0 to 1
                float cu = Mathf.Clamp(u, 2 * E, 1 - 2 * E), cv = Mathf.Clamp(v, 2 * E, 1 - 2 * E);  // stay a little inside the edges
                pos.Add(fn(u, v));  // the corner
                // x 1e5: Unity turns very short vectors into zero, which would draw small parts black
                nrm.Add((Vector3.Cross(fn(cu + E, cv) - fn(cu - E, cv), fn(cu, cv + E) - fn(cu, cv - E)) * 1e5f).normalized);  // normal from two directions along the surface (scaled up first, because Unity's normalized returns zero for very short vectors)
                var c = tint(u, v);  // its color
                c.a = glow;  // alpha carries the glow amount
                col.Add(c);  // save it
            }
        for (int i = 0; i < nu; i++)  // go through the squares
            for (int j = 0; j < nv; j++)  // in both directions
            {
                int a = start + i * (nv + 1) + j, b = a + nv + 1;  // corners of this grid square
                tri.Add(a); tri.Add(b); tri.Add(b + 1);  // the first triangle
                tri.Add(a); tri.Add(b + 1); tri.Add(a + 1);  // the second triangle
            }
        return this;  // so that more shapes can be added
    }

    static float sp(float v, float e) => Mathf.Sign(v) * Mathf.Pow(Mathf.Abs(v), e);  // power that keeps the sign

    // Rounded box / ellipsoid: e = 1 is an ellipsoid, e near 0 is a sharp box.
    public NovaMesh Blob(Vector3 c, Vector3 r, float e, Color color, float glow = 0, int n = 18)
    {
        return Surf(n, n * 2, (u, v) =>  // make it as a surface
        {
            float p = (u - 0.5f) * Mathf.PI, t = v * 2 * Mathf.PI;  // latitude and longitude
            // the point on the box
            return new Vector3(c.x + r.x * sp(Mathf.Cos(p), e) * sp(Mathf.Cos(t), e), c.y + r.y * sp(Mathf.Sin(p), e), c.z + r.z * sp(Mathf.Cos(p), e) * sp(Mathf.Sin(t), e));
        }, Solid(color), glow);  // with this color
    }

    // A sharp box: centre c and half sizes h.
    public NovaMesh Box(Vector3 c, Vector3 h, Color color, float glow = 0)
    {
        void Face(Vector3 o, Vector3 p, Vector3 q) => Surf(1, 1, (u, v) => c + o + p * (2 * u - 1) + q * (2 * v - 1), Solid(color), glow);  // one flat side
        Vector3 X = new Vector3(h.x, 0, 0), Y = new Vector3(0, h.y, 0), Z = new Vector3(0, 0, h.z);  // the three half sizes
        Face(Z, X, Y); Face(-Z, X, Y); Face(X, Y, Z); Face(-X, Y, Z); Face(Y, X, Z); Face(-Y, X, Z);  // the 6 sides
        return this;  // so that more shapes can be added
    }

    // Tube with radius r (or r x r2, for a flat band) along path(t); refDir: a direction never parallel to it.
    public NovaMesh Tube(int n, Func<float, Vector3> path, float r, Color color, float r2 = -1, Vector3? refDir = null, int m = 10, float glow = 0)
    {
        if (r2 < 0) r2 = r;  // round unless r2 is given
        var rd = refDir ?? new Vector3(0, 0, 1);  // the direction, or straight ahead
        return Surf(n, m, (u, v) =>  // make it as a surface
        {
            var d = (path(u + 0.002f) - path(u - 0.002f)).normalized;  // direction of the path here
            var s = Vector3.Cross(d, rd).normalized;                    // two directions square to it
            var w = Vector3.Cross(s, d);  // the second direction
            float t = v * 2 * Mathf.PI;                                 // angle round the tube
            return path(u) + s * (Mathf.Cos(t) * r) + w * (Mathf.Sin(t) * r2);  // the point on the tube
        }, Solid(color), glow);  // with this color
    }

    // Spin a profile {along, radius} rows round the x axis, starting at o and facing dir (1 or -1).
    public NovaMesh LatheX(Vector3 o, float dir, float[,] profile, Color color, float glow = 0)
    {
        int k = profile.GetLength(0) - 1;  // how many pieces the profile has
        return Surf(k * 2, 28, (u, v) =>  // make it as a surface
        {
            float f = Mathf.Min(u * k, k - 1e-4f), w = f - Mathf.Floor(f);  // between which two profile rows
            int i = (int)Mathf.Floor(f);  // between which two points
            float a = profile[i, 0] + (profile[i + 1, 0] - profile[i, 0]) * w, r = profile[i, 1] + (profile[i + 1, 1] - profile[i, 1]) * w;  // blend them
            return o + new Vector3(dir * a, r * Mathf.Cos(v * 2 * Mathf.PI), r * Mathf.Sin(v * 2 * Mathf.PI));  // round the axis
        }, Solid(color), glow);  // with this color
    }

    // Centre the model, scale it to a radius of 1 and flip z for Unity.
    public Mesh Done(string name)
    {
        var b = new Bounds(pos[0], Vector3.zero);  // a box round the shape
        foreach (var p in pos) b.Encapsulate(p);  // bounding box of all corners
        float r = 0;  // the farthest corner from the middle
        foreach (var p in pos) r = Mathf.Max(r, (p - b.center).magnitude);  // farthest corner from the centre
        var verts = new Vector3[pos.Count];  // room for the places
        var norms = new Vector3[pos.Count];  // room for the directions
        for (int i = 0; i < pos.Count; i++)  // go through the corners
        {
            var p = (pos[i] - b.center) / r;  // centre and scale
            verts[i] = new Vector3(p.x, p.y, -p.z);                           // flip z
            norms[i] = new Vector3(nrm[i].x, nrm[i].y, -nrm[i].z);  // the direction, turned round for Unity
        }
        var mesh = new Mesh { name = "NOVA " + name, indexFormat = IndexFormat.UInt32 };  // UInt32: more than 65,000 corners allowed
        mesh.vertices = verts;  // the places
        mesh.normals = norms;  // the directions
        mesh.colors = col.ToArray();  // the colors
        mesh.triangles = tri.ToArray();  // the triangles
        mesh.RecalculateBounds();  // how big the shape is
        return mesh;  // give it back
    }
}
