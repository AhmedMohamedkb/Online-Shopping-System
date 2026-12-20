// The store's products for the AR viewer, read from folders, so a new product needs no code:
//   <catalog>/kinds.json               the sections of the store and the kinds of devices
//   <catalog>/<id>/product.json        name, brand, kind, price and specs
//   <catalog>/<id>/model.glb           its 3D model (optional; without it a simple model of its kind is drawn)
// In the project this is the web store's own catalog folder (both apps only read it; they are not connected). A built
// app has its own copy in StreamingAssets/Products (menu: NOVA > Copy the products for a build).
using System;                     // Exception, Convert
using System.Collections.Generic; // List, Dictionary
using System.Globalization;       // numbers with a point, whatever the computer's language
using System.IO;                  // files
using System.Linq;                // Select, Where
using System.Text;                // text from bytes
using UnityEngine;                // Unity basics
using UnityEngine.Rendering;      // IndexFormat

public static class NovaCatalog
{
    public const string StoreFolder = "../01_NOVA_App/01_Application/01_interface/catalog";  // seen from the Unity project folder

    public static string Folder()
    {
        string store = Path.GetFullPath(Path.Combine(Application.dataPath, "..", StoreFolder));
        return Directory.Exists(store) ? store : Path.Combine(Application.streamingAssetsPath, "Products");
    }

    // All products in the store's order, or null when there is no catalog.
    public static NovaProduct[] Load(string folder)
    {
        string kinds = Path.Combine(folder, "kinds.json");
        if (!File.Exists(kinds)) return null;
        var sectionOf = new Dictionary<string, string>();
        foreach (var k in Json.Parse(File.ReadAllText(kinds)).Get("kinds").List) sectionOf[k.Get("id").Text] = k.Get("section").Text;
        var found = new List<(double place, NovaProduct product)>();
        foreach (var dir in Directory.GetDirectories(folder))
        {
            string file = Path.Combine(dir, "product.json"), id = Path.GetFileName(dir), glb = Path.Combine(dir, "model.glb");
            if (!File.Exists(file)) continue;
            try
            {
                var p = Json.Parse(File.ReadAllText(file));
                string kind = p.Get("kind").Text, brand = p.Get("brand").Text ?? "";
                var specs = p.Get("specs").List.Select(s => s.List[0].Text + ": " + s.List[1].Text).ToArray();
                found.Add((p.Get("place").Number, new NovaProduct(id, (brand + " " + p.Get("name").Text).Trim(), (int)p.Get("price").Number, specs)
                    { Kind = kind, Section = sectionOf.TryGetValue(kind, out var s2) ? s2 : "", Glb = File.Exists(glb) ? glb : null, Turn = p.Floats("turn", 0, 0, 0) }));
            }
            catch (Exception e) { Debug.LogWarning("NOVA AR: " + id + "/product.json was skipped: " + e.Message); }
        }
        return found.Count == 0 ? null : found.OrderBy(f => f.place).Select(f => f.product).ToArray();
    }
}

// A small reader for JSON text (Unity's own one cannot read lists inside lists).
public class Json
{
    public string Text; public double Number; public bool IsNumber;
    public List<Json> List = new List<Json>();
    readonly Dictionary<string, Json> fields = new Dictionary<string, Json>();
    static readonly Json Nothing = new Json();

    public Json Get(string name) => fields.TryGetValue(name, out var v) ? v : Nothing;
    public bool Has(string name) => fields.ContainsKey(name);
    public int Int(string name, int otherwise = 0) => Has(name) ? (int)Get(name).Number : otherwise;
    public float[] Floats(string name, params float[] otherwise) => Has(name) ? Get(name).List.Select(v => (float)v.Number).ToArray() : otherwise;

    public static Json Parse(string text) { int at = 0; return Read(text, ref at); }

    static void Skip(string s, ref int i) { while (i < s.Length && (char.IsWhiteSpace(s[i]) || s[i] == '\uFEFF')) i++; }

    static Json Read(string s, ref int i)
    {
        Skip(s, ref i);
        var j = new Json();
        char c = s[i];
        if (c == '{' || c == '[')
        {
            char end = c == '{' ? '}' : ']';
            i++; Skip(s, ref i);
            while (s[i] != end)
            {
                string name = null;
                if (c == '{') { name = Quoted(s, ref i); Skip(s, ref i); i++; }  // the name and its colon
                var v = Read(s, ref i);
                if (name != null) j.fields[name] = v; else j.List.Add(v);
                Skip(s, ref i);
                if (s[i] == ',') { i++; Skip(s, ref i); }
            }
            i++;
        }
        else if (c == '"') j.Text = Quoted(s, ref i);
        else
        {
            int from = i;
            while (i < s.Length && ",]} \t\r\n".IndexOf(s[i]) < 0) i++;
            string word = s.Substring(from, i - from);
            j.IsNumber = double.TryParse(word, NumberStyles.Float, CultureInfo.InvariantCulture, out j.Number);
            if (!j.IsNumber && word != "null") j.Text = word;  // true, false
        }
        return j;
    }

    static string Quoted(string s, ref int i)
    {
        var b = new StringBuilder();
        for (i++; s[i] != '"'; i++)
        {
            if (s[i] != '\\') { b.Append(s[i]); continue; }
            switch (s[++i])
            {
                case 'n': b.Append('\n'); break;
                case 't': b.Append('\t'); break;
                case 'u': b.Append((char)Convert.ToInt32(s.Substring(i + 1, 4), 16)); i += 4; break;
                default: b.Append(s[i]); break;
            }
        }
        i++;
        return b.ToString();
    }
}

// What is drawn for a product: a mesh with one material per part.
public class NovaModel { public Mesh Mesh; public Material[] Materials; }

// Reads .glb files (glTF 2.0): meshes, colors and color pictures, the same as readGlb() in the web store's nova3d.js.
public static class Glb
{
    class Part { public List<Vector3> P = new List<Vector3>(), N = new List<Vector3>(); public List<Vector2> U = new List<Vector2>(); public List<Color> C = new List<Color>(); public List<int> T = new List<int>(); }

    static readonly string[] Known = { "KHR_materials_", "KHR_mesh_quantization", "KHR_texture_transform" };  // extensions that change little here

    public static NovaModel Load(string file, string name, Material look, float[] turn)
    {
        byte[] d = File.ReadAllBytes(file);
        if (d.Length < 20 || BitConverter.ToUInt32(d, 0) != 0x46546c67) throw new Exception("this is not a .glb file");
        Json g = null; int bin = 0;
        for (int at = 12; at + 8 <= d.Length;)  // the two chunks: text and numbers
        {
            int n = BitConverter.ToInt32(d, at); uint type = BitConverter.ToUInt32(d, at + 4);
            if (type == 0x4e4f534a) g = Json.Parse(Encoding.UTF8.GetString(d, at + 8, n)); else if (type == 0x004e4942) bin = at + 8;
            at += 8 + n;
        }
        foreach (var e in g.Get("extensionsRequired").List)
            if (!Known.Any(k => e.Text.StartsWith(k))) throw new Exception("it uses " + e.Text + "; export it again without compression");

        float[] Values(int index)  // one list of numbers of the file
        {
            var a = g.Get("accessors").List[index];
            if (!a.Has("bufferView") || a.Has("sparse")) throw new Exception("it has a kind of list this viewer cannot read");
            var v = g.Get("bufferViews").List[a.Int("bufferView")];
            int kind = a.Int("componentType"), count = a.Int("count"), w = a.Get("type").Text switch { "SCALAR" => 1, "VEC2" => 2, "VEC3" => 3, "VEC4" => 4, _ => 16 };
            int size = kind <= 5121 ? 1 : kind <= 5123 ? 2 : 4, step = v.Int("byteStride", w * size), from = bin + v.Int("byteOffset") + a.Int("byteOffset");
            bool share = a.Get("normalized").Text == "true";
            var o = new float[count * w];
            for (int k = 0; k < count; k++)
                for (int j = 0; j < w; j++)
                {
                    int p = from + k * step + j * size;
                    o[k * w + j] = kind switch
                    {
                        5120 => (sbyte)d[p] / (share ? 127f : 1), 5121 => d[p] / (share ? 255f : 1),
                        5122 => BitConverter.ToInt16(d, p) / (share ? 32767f : 1), 5123 => BitConverter.ToUInt16(d, p) / (share ? 65535f : 1),
                        5125 => BitConverter.ToUInt32(d, p), _ => BitConverter.ToSingle(d, p)
                    };
                }
            return o;
        }

        var parts = new SortedDictionary<int, Part>();  // material number -> its corners
        Json Mat(int i) { var l = g.Get("materials").List; return i >= 0 && i < l.Count ? l[i] : new Json(); }
        void Visit(int i, Matrix4x4 above)
        {
            var node = g.Get("nodes").List[i];
            Matrix4x4 m;
            if (node.Has("matrix")) { var v = node.Floats("matrix"); m = new Matrix4x4(); for (int k = 0; k < 16; k++) m[k] = v[k]; }
            else
            {
                float[] t = node.Floats("translation", 0, 0, 0), r = node.Floats("rotation", 0, 0, 0, 1), s = node.Floats("scale", 1, 1, 1);
                m = Matrix4x4.TRS(new Vector3(t[0], t[1], t[2]), new Quaternion(r[0], r[1], r[2], r[3]), new Vector3(s[0], s[1], s[2]));
            }
            m = above * m;
            if (node.Has("mesh"))
                foreach (var p in g.Get("meshes").List[node.Int("mesh")].Get("primitives").List)
                {
                    var at = p.Get("attributes");
                    if (p.Int("mode", 4) != 4 || !at.Has("POSITION")) continue;  // triangles only
                    int mat = p.Int("material", -1);
                    var pbr = Mat(mat).Get("pbrMetallicRoughness");
                    float[] tint = pbr.Floats("baseColorFactor", Mat(mat).Get("extensions").Get("KHR_materials_pbrSpecularGlossiness").Floats("diffuseFactor", 1, 1, 1, 1));
                    if (Mat(mat).Get("alphaMode").Text == "BLEND" && tint[3] < 0.3f) continue;  // clear glass
                    float[] pos = Values(at.Int("POSITION")), nor = at.Has("NORMAL") ? Values(at.Int("NORMAL")) : null, uv = at.Has("TEXCOORD_0") ? Values(at.Int("TEXCOORD_0")) : null;
                    int count = pos.Length / 3;
                    int[] idx = p.Has("indices") ? Values(p.Int("indices")).Select(v => (int)v).ToArray() : Enumerable.Range(0, count).ToArray();
                    if (!parts.TryGetValue(mat, out var o)) parts[mat] = o = new Part();
                    int first = o.P.Count;
                    bool lit = Lit(Mat(mat));
                    var color = lit ? new Color(1, 1, 1, 1) : new Color(Mathf.Pow(tint[0], 1 / 2.2f), Mathf.Pow(tint[1], 1 / 2.2f), Mathf.Pow(tint[2], 1 / 2.2f), 0);  // file colors are linear; alpha 0 = no glow
                    for (int k = 0; k < count; k++)
                    {
                        o.P.Add(m.MultiplyPoint3x4(new Vector3(pos[k * 3], pos[k * 3 + 1], pos[k * 3 + 2])));
                        o.N.Add(nor == null ? Vector3.zero : m.MultiplyVector(new Vector3(nor[k * 3], nor[k * 3 + 1], nor[k * 3 + 2])).normalized);
                        o.U.Add(uv == null ? Vector2.zero : new Vector2(uv[k * 2], 1 - uv[k * 2 + 1]));  // Unity's pictures start at the bottom
                        o.C.Add(color);
                    }
                    if (nor == null)  // no normals in the file: make them from the triangles
                    {
                        for (int k = 0; k + 2 < idx.Length; k += 3)
                        {
                            int a = first + idx[k], b = first + idx[k + 1], c = first + idx[k + 2];
                            var n = Vector3.Cross(o.P[b] - o.P[a], o.P[c] - o.P[a]);
                            o.N[a] += n; o.N[b] += n; o.N[c] += n;
                        }
                        for (int k = first; k < o.N.Count; k++) o.N[k] = (o.N[k] * 1e6f).normalized;
                    }
                    o.T.AddRange(idx.Select(v => first + v));
                }
            foreach (var c in node.Get("children").List) Visit((int)c.Number, m);
        }
        var scenes = g.Get("scenes").List;
        if (scenes.Count > 0) foreach (var n in scenes[g.Int("scene")].Get("nodes").List) Visit((int)n.Number, Matrix4x4.identity);
        if (parts.Count == 0) throw new Exception("it has no 3D shape in it");

        var upright = Turned(turn);  // the same turns as turnModel() in nova3d.js
        foreach (var part in parts.Values)
            for (int k = 0; k < part.P.Count; k++) { part.P[k] = upright.MultiplyPoint3x4(part.P[k]); part.N[k] = upright.MultiplyVector(part.N[k]); }

        // in the middle, at most 1 from the centre (like the models built in code), and z flipped for Unity
        var box = new Bounds(parts.Values.First().P[0], Vector3.zero);
        foreach (var part in parts.Values) foreach (var p in part.P) box.Encapsulate(p);
        float far = parts.Values.Max(part => part.P.Max(p => (p - box.center).magnitude));
        var mesh = new Mesh { name = "NOVA " + name, indexFormat = IndexFormat.UInt32, subMeshCount = parts.Count };
        var all = parts.Values.ToList();
        mesh.SetVertices(all.SelectMany(q => q.P).Select(p => (p - box.center) / far).Select(p => new Vector3(p.x, p.y, -p.z)).ToList());
        mesh.SetNormals(all.SelectMany(q => q.N).Select(n => new Vector3(n.x, n.y, -n.z)).ToList());
        mesh.SetColors(all.SelectMany(q => q.C).ToList());
        mesh.SetUVs(0, all.SelectMany(q => q.U).ToList());
        var mats = new List<Material>();
        int before = 0;
        foreach (var (key, part) in parts.Select(k => (k.Key, k.Value)))
        {
            mesh.SetTriangles(part.T, mats.Count, true, before);
            before += part.P.Count;
            mats.Add(new Material(look) { mainTexture = Picture(g, Mat(key), d, bin) ?? (Texture)Texture2D.whiteTexture });
        }
        mesh.RecalculateBounds();
        return new NovaModel { Mesh = mesh, Materials = mats.ToArray() };
    }

    static Matrix4x4 Turned(float[] t)  // round x, then y, then z, the way glTF counts angles
    {
        float x = t[0] * Mathf.Deg2Rad, y = t[1] * Mathf.Deg2Rad, z = t[2] * Mathf.Deg2Rad;
        Matrix4x4 X = Matrix4x4.identity, Y = Matrix4x4.identity, Z = Matrix4x4.identity;
        X.m11 = X.m22 = Mathf.Cos(x); X.m12 = -Mathf.Sin(x); X.m21 = Mathf.Sin(x);
        Y.m00 = Y.m22 = Mathf.Cos(y); Y.m02 = Mathf.Sin(y); Y.m20 = -Mathf.Sin(y);
        Z.m00 = Z.m11 = Mathf.Cos(z); Z.m01 = -Mathf.Sin(z); Z.m10 = Mathf.Sin(z);
        return Z * Y * X;
    }

    // A screen is often saved as light, not as color: then its light is what is shown, and it glows.
    static bool Lit(Json mat)
    {
        var pbr = mat.Get("pbrMetallicRoughness");
        bool dark = pbr.Floats("baseColorFactor", 1, 1, 1, 1).Take(3).All(v => v < 0.1f);
        return mat.Has("emissiveTexture") && mat.Floats("emissiveFactor", 0, 0, 0).Any(v => v > 0.1f)
               && (dark || !pbr.Has("baseColorTexture") || pbr.Get("baseColorTexture").Int("index") == mat.Get("emissiveTexture").Int("index"));
    }

    static Texture2D Picture(Json g, Json mat, byte[] d, int bin)  // a material's color picture
    {
        var old = mat.Get("extensions").Get("KHR_materials_pbrSpecularGlossiness");
        var tex = Lit(mat) ? mat.Get("emissiveTexture") : mat.Get("pbrMetallicRoughness").Has("baseColorTexture") ? mat.Get("pbrMetallicRoughness").Get("baseColorTexture") : old.Get("diffuseTexture");
        if (!tex.Has("index")) return null;
        var img = g.Get("images").List[g.Get("textures").List[tex.Int("index")].Int("source")];
        if (!img.Has("bufferView")) return null;
        var v = g.Get("bufferViews").List[img.Int("bufferView")];
        var bytes = new byte[v.Int("byteLength")];
        Buffer.BlockCopy(d, bin + v.Int("byteOffset"), bytes, 0, bytes.Length);
        var t = new Texture2D(2, 2, TextureFormat.RGBA32, true);
        return t.LoadImage(bytes) ? t : null;
    }
}
