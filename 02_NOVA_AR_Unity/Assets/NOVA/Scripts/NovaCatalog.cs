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

public static class NovaCatalog  // loads the products of the store
{
    public const string StoreFolder = "../01_NOVA_App/01_Application/01_interface/catalog";  // seen from the Unity project folder

    public static string Folder()  // where the products are
    {
        string store = Path.GetFullPath(Path.Combine(Application.dataPath, "..", StoreFolder));  // next to the Unity project
        // or the copy inside the app
        return Directory.Exists(store) ? store : Path.Combine(Application.streamingAssetsPath, "Products");
    }

    // All products in the store's order, or null when there is no catalog.
    public static NovaProduct[] Load(string folder)
    {
        string kinds = Path.Combine(folder, "kinds.json");  // the list of the kinds
        if (!File.Exists(kinds)) return null;  // there is no catalog
        var sectionOf = new Dictionary<string, string>();  // which section a kind is in
        // fill it from the file
        foreach (var k in Json.Parse(File.ReadAllText(kinds)).Get("kinds").List) sectionOf[k.Get("id").Text] = k.Get("section").Text;
        var found = new List<(double place, NovaProduct product)>();  // the products found so far
        foreach (var dir in Directory.GetDirectories(folder))  // go through the product folders
        {
            // the files of this product
            string file = Path.Combine(dir, "product.json"), id = Path.GetFileName(dir), glb = Path.Combine(dir, "model.glb");
            if (!File.Exists(file)) continue;  // not a product
            try
            {
                var p = Json.Parse(File.ReadAllText(file));  // read the file
                string kind = p.Get("kind").Text, brand = p.Get("brand").Text ?? "";  // its kind and its brand
                // its details as text
                var specs = p.Get("specs").List.Select(s => s.List[0].Text + ": " + s.List[1].Text).ToArray();
                // add the product
                found.Add((p.Get("place").Number, new NovaProduct(id, (brand + " " + p.Get("name").Text).Trim(), (int)p.Get("price").Number, specs)
                    // with its section, its 3D file and its turn
                    { Kind = kind, Section = sectionOf.TryGetValue(kind, out var s2) ? s2 : "", Glb = File.Exists(glb) ? glb : null, Turn = p.Floats("turn", 0, 0, 0) }));
            }
            // say that it was left out
            catch (Exception e) { Debug.LogWarning("NOVA AR: " + id + "/product.json was skipped: " + e.Message); }
        }
        // in the order of the store
        return found.Count == 0 ? null : found.OrderBy(f => f.place).Select(f => f.product).ToArray();
    }
}

// A small reader for JSON text (Unity's own one cannot read lists inside lists).
public class Json
{
    public string Text; public double Number; public bool IsNumber;  // one value: a text or a number
    public List<Json> List = new List<Json>();  // or a list of values
    readonly Dictionary<string, Json> fields = new Dictionary<string, Json>();  // or values with names
    static readonly Json Nothing = new Json();  // used when something is missing

    public Json Get(string name) => fields.TryGetValue(name, out var v) ? v : Nothing;  // the value with this name
    public bool Has(string name) => fields.ContainsKey(name);  // is there such a value
    public int Int(string name, int otherwise = 0) => Has(name) ? (int)Get(name).Number : otherwise;  // it as a whole number
    // it as a list of numbers
    public float[] Floats(string name, params float[] otherwise) => Has(name) ? Get(name).List.Select(v => (float)v.Number).ToArray() : otherwise;

    public static Json Parse(string text) { int at = 0; return Read(text, ref at); }  // begin at the first letter

    // jump over the spaces
    static void Skip(string s, ref int i) { while (i < s.Length && (char.IsWhiteSpace(s[i]) || s[i] == '\uFEFF')) i++; }

    static Json Read(string s, ref int i)  // reads one value
    {
        Skip(s, ref i);  // jump over the spaces
        var j = new Json();  // the new value
        char c = s[i];  // its first letter
        if (c == '{' || c == '[')  // it holds other values
        {
            char end = c == '{' ? '}' : ']';  // the letter that ends it
            i++; Skip(s, ref i);  // go inside
            while (s[i] != end)  // until the end
            {
                string name = null;  // the name of the value
                if (c == '{') { name = Quoted(s, ref i); Skip(s, ref i); i++; }  // the name and its colon
                var v = Read(s, ref i);  // read what is inside
                if (name != null) j.fields[name] = v; else j.List.Add(v);  // save it with its name, or in the list
                Skip(s, ref i);  // jump over the spaces
                if (s[i] == ',') { i++; Skip(s, ref i); }  // one more value follows
            }
            i++;  // jump over the end
        }
        else if (c == '"') j.Text = Quoted(s, ref i);  // a text
        else
        {
            int from = i;  // a number or a word
            while (i < s.Length && ",]} \t\r\n".IndexOf(s[i]) < 0) i++;  // go to its end
            string word = s.Substring(from, i - from);  // cut it out
            // is it a number
            j.IsNumber = double.TryParse(word, NumberStyles.Float, CultureInfo.InvariantCulture, out j.Number);
            if (!j.IsNumber && word != "null") j.Text = word;  // true, false
        }
        return j;  // give it back
    }

    static string Quoted(string s, ref int i)  // reads a text in quotation marks
    {
        var b = new StringBuilder();  // the letters so far
        for (i++; s[i] != '"'; i++)  // until the closing mark
        {
            if (s[i] != '\\') { b.Append(s[i]); continue; }  // a normal letter
            switch (s[++i])  // a special sign
            {
                case 'n': b.Append('\n'); break;  // a new line
                case 't': b.Append('\t'); break;  // a tab
                // a letter written as a number
                case 'u': b.Append((char)Convert.ToInt32(s.Substring(i + 1, 4), 16)); i += 4; break;
                default: b.Append(s[i]); break;  // the sign itself
            }
        }
        i++;  // jump over the closing mark
        return b.ToString();  // give back the text
    }
}

// What is drawn for a product: a mesh with one material per part.
public class NovaModel { public Mesh Mesh; public Material[] Materials; }

// Reads .glb files (glTF 2.0): meshes, colors and color pictures, the same as readGlb() in the web store's nova3d.js.
public static class Glb
{
    // the corners, directions, picture places, colors and triangles of one material
    class Part { public List<Vector3> P = new List<Vector3>(), N = new List<Vector3>(); public List<Vector2> U = new List<Vector2>(); public List<Color> C = new List<Color>(); public List<int> T = new List<int>(); }

    static readonly string[] Known = { "KHR_materials_", "KHR_mesh_quantization", "KHR_texture_transform" };  // extensions that change little here

    public static NovaModel Load(string file, string name, Material look, float[] turn)  // reads one file
    {
        byte[] d = File.ReadAllBytes(file);  // the whole file
        // every .glb file starts with these letters
        if (d.Length < 20 || BitConverter.ToUInt32(d, 0) != 0x46546c67) throw new Exception("this is not a .glb file");
        Json g = null; int bin = 0;  // the text part, and where the numbers begin
        for (int at = 12; at + 8 <= d.Length;)  // the two chunks: text and numbers
        {
            // the length and the type of this part
            int n = BitConverter.ToInt32(d, at); uint type = BitConverter.ToUInt32(d, at + 4);
            // the text or the numbers
            if (type == 0x4e4f534a) g = Json.Parse(Encoding.UTF8.GetString(d, at + 8, n)); else if (type == 0x004e4942) bin = at + 8;
            at += 8 + n;  // go to the next part
        }
        foreach (var e in g.Get("extensionsRequired").List)  // what the file needs
            // we do not know it: stop and say what it is
            if (!Known.Any(k => e.Text.StartsWith(k))) throw new Exception("it uses " + e.Text + "; export it again without compression");

        float[] Values(int index)  // one list of numbers of the file
        {
            var a = g.Get("accessors").List[index];  // what is in the list
            // it cannot be read
            if (!a.Has("bufferView") || a.Has("sparse")) throw new Exception("it has a kind of list this viewer cannot read");
            var v = g.Get("bufferViews").List[a.Int("bufferView")];  // where the list is
            // the type, and how many numbers there are
            int kind = a.Int("componentType"), count = a.Int("count"), w = a.Get("type").Text switch { "SCALAR" => 1, "VEC2" => 2, "VEC3" => 3, "VEC4" => 4, _ => 16 };
            // the size of a number, the distance of the rows and the start
            int size = kind <= 5121 ? 1 : kind <= 5123 ? 2 : 4, step = v.Int("byteStride", w * size), from = bin + v.Int("byteOffset") + a.Int("byteOffset");
            bool share = a.Get("normalized").Text == "true";  // are they parts of a whole
            var o = new float[count * w];  // the result
            for (int k = 0; k < count; k++)  // go through the rows
                for (int j = 0; j < w; j++)  // go through the numbers of the row
                {
                    int p = from + k * step + j * size;  // where this number is
                    o[k * w + j] = kind switch  // read it the right way
                    {
                        5120 => (sbyte)d[p] / (share ? 127f : 1), 5121 => d[p] / (share ? 255f : 1),  // one byte
                        // two bytes
                        5122 => BitConverter.ToInt16(d, p) / (share ? 32767f : 1), 5123 => BitConverter.ToUInt16(d, p) / (share ? 65535f : 1),
                        5125 => BitConverter.ToUInt32(d, p), _ => BitConverter.ToSingle(d, p)  // four bytes
                    };
                }
            return o;  // give back the list
        }

        var parts = new SortedDictionary<int, Part>();  // material number -> its corners
        // the material with this number
        Json Mat(int i) { var l = g.Get("materials").List; return i >= 0 && i < l.Count ? l[i] : new Json(); }
        void Visit(int i, Matrix4x4 above)  // goes through the parts of the model
        {
            var node = g.Get("nodes").List[i];  // this part
            Matrix4x4 m;  // its place
            // it is written in the file already
            if (node.Has("matrix")) { var v = node.Floats("matrix"); m = new Matrix4x4(); for (int k = 0; k < 16; k++) m[k] = v[k]; }
            else
            {
                // the place, the turn and the size
                float[] t = node.Floats("translation", 0, 0, 0), r = node.Floats("rotation", 0, 0, 0, 1), s = node.Floats("scale", 1, 1, 1);
                // put them together
                m = Matrix4x4.TRS(new Vector3(t[0], t[1], t[2]), new Quaternion(r[0], r[1], r[2], r[3]), new Vector3(s[0], s[1], s[2]));
            }
            m = above * m;  // and the place of the part above it
            if (node.Has("mesh"))  // it has a shape
                foreach (var p in g.Get("meshes").List[node.Int("mesh")].Get("primitives").List)  // go through its surfaces
                {
                    var at = p.Get("attributes");  // its lists
                    if (p.Int("mode", 4) != 4 || !at.Has("POSITION")) continue;  // triangles only
                    int mat = p.Int("material", -1);  // its material
                    var pbr = Mat(mat).Get("pbrMetallicRoughness");  // how the material looks
                    // its color
                    float[] tint = pbr.Floats("baseColorFactor", Mat(mat).Get("extensions").Get("KHR_materials_pbrSpecularGlossiness").Floats("diffuseFactor", 1, 1, 1, 1));
                    if (Mat(mat).Get("alphaMode").Text == "BLEND" && tint[3] < 0.3f) continue;  // clear glass
                    // the places, the directions and the picture places
                    float[] pos = Values(at.Int("POSITION")), nor = at.Has("NORMAL") ? Values(at.Int("NORMAL")) : null, uv = at.Has("TEXCOORD_0") ? Values(at.Int("TEXCOORD_0")) : null;
                    int count = pos.Length / 3;  // how many corners there are
                    // the order of the corners
                    int[] idx = p.Has("indices") ? Values(p.Int("indices")).Select(v => (int)v).ToArray() : Enumerable.Range(0, count).ToArray();
                    // the first surface with this material
                    if (!parts.TryGetValue(mat, out var o)) parts[mat] = o = new Part();
                    int first = o.P.Count;  // where its corners begin
                    bool lit = Lit(Mat(mat));  // is it a screen that shines
                    var color = lit ? new Color(1, 1, 1, 1) : new Color(Mathf.Pow(tint[0], 1 / 2.2f), Mathf.Pow(tint[1], 1 / 2.2f), Mathf.Pow(tint[2], 1 / 2.2f), 0);  // file colors are linear; alpha 0 = no glow
                    for (int k = 0; k < count; k++)  // go through the corners
                    {
                        // its place in the whole model
                        o.P.Add(m.MultiplyPoint3x4(new Vector3(pos[k * 3], pos[k * 3 + 1], pos[k * 3 + 2])));
                        // its direction
                        o.N.Add(nor == null ? Vector3.zero : m.MultiplyVector(new Vector3(nor[k * 3], nor[k * 3 + 1], nor[k * 3 + 2])).normalized);
                        o.U.Add(uv == null ? Vector2.zero : new Vector2(uv[k * 2], 1 - uv[k * 2 + 1]));  // Unity's pictures start at the bottom
                        o.C.Add(color);  // its color
                    }
                    if (nor == null)  // no normals in the file: make them from the triangles
                    {
                        for (int k = 0; k + 2 < idx.Length; k += 3)  // go through the triangles
                        {
                            int a = first + idx[k], b = first + idx[k + 1], c = first + idx[k + 2];  // its three corners
                            var n = Vector3.Cross(o.P[b] - o.P[a], o.P[c] - o.P[a]);  // the direction of the triangle
                            o.N[a] += n; o.N[b] += n; o.N[c] += n;  // add it to its corners
                        }
                        // make the directions 1 long
                        for (int k = first; k < o.N.Count; k++) o.N[k] = (o.N[k] * 1e6f).normalized;
                    }
                    o.T.AddRange(idx.Select(v => first + v));  // add the triangles
                }
            foreach (var c in node.Get("children").List) Visit((int)c.Number, m);  // then go through the parts below it
        }
        var scenes = g.Get("scenes").List;  // the scenes in the file
        // begin with the parts at the top
        if (scenes.Count > 0) foreach (var n in scenes[g.Int("scene")].Get("nodes").List) Visit((int)n.Number, Matrix4x4.identity);
        if (parts.Count == 0) throw new Exception("it has no 3D shape in it");  // the file is empty

        var upright = Turned(turn);  // the same turns as turnModel() in nova3d.js
        foreach (var part in parts.Values)  // go through all materials
            // turn every corner
            for (int k = 0; k < part.P.Count; k++) { part.P[k] = upright.MultiplyPoint3x4(part.P[k]); part.N[k] = upright.MultiplyVector(part.N[k]); }

        // in the middle, at most 1 from the centre (like the models built in code), and z flipped for Unity
        var box = new Bounds(parts.Values.First().P[0], Vector3.zero);
        foreach (var part in parts.Values) foreach (var p in part.P) box.Encapsulate(p);  // make the box as big as the model
        // the farthest corner from the middle
        float far = parts.Values.Max(part => part.P.Max(p => (p - box.center).magnitude));
        // the new shape
        var mesh = new Mesh { name = "NOVA " + name, indexFormat = IndexFormat.UInt32, subMeshCount = parts.Count };
        var all = parts.Values.ToList();  // all materials in a list
        // the places, in the middle and in the right size
        mesh.SetVertices(all.SelectMany(q => q.P).Select(p => (p - box.center) / far).Select(p => new Vector3(p.x, p.y, -p.z)).ToList());
        mesh.SetNormals(all.SelectMany(q => q.N).Select(n => new Vector3(n.x, n.y, -n.z)).ToList());  // the directions
        mesh.SetColors(all.SelectMany(q => q.C).ToList());  // the colors
        mesh.SetUVs(0, all.SelectMany(q => q.U).ToList());  // the places in the picture
        var mats = new List<Material>();  // one material for each part
        int before = 0;  // how many corners were used already
        foreach (var (key, part) in parts.Select(k => (k.Key, k.Value)))  // go through all materials
        {
            mesh.SetTriangles(part.T, mats.Count, true, before);  // its triangles
            before += part.P.Count;  // count its corners
            // its picture, or plain white
            mats.Add(new Material(look) { mainTexture = Picture(g, Mat(key), d, bin) ?? (Texture)Texture2D.whiteTexture });
        }
        mesh.RecalculateBounds();  // how big the shape is
        return new NovaModel { Mesh = mesh, Materials = mats.ToArray() };  // give back both
    }

    static Matrix4x4 Turned(float[] t)  // round x, then y, then z, the way glTF counts angles
    {
        // from degrees to what Unity needs
        float x = t[0] * Mathf.Deg2Rad, y = t[1] * Mathf.Deg2Rad, z = t[2] * Mathf.Deg2Rad;
        // three turns that change nothing yet
        Matrix4x4 X = Matrix4x4.identity, Y = Matrix4x4.identity, Z = Matrix4x4.identity;
        X.m11 = X.m22 = Mathf.Cos(x); X.m12 = -Mathf.Sin(x); X.m21 = Mathf.Sin(x);  // the turn round x
        Y.m00 = Y.m22 = Mathf.Cos(y); Y.m02 = Mathf.Sin(y); Y.m20 = -Mathf.Sin(y);  // the turn round y
        Z.m00 = Z.m11 = Mathf.Cos(z); Z.m01 = -Mathf.Sin(z); Z.m10 = Mathf.Sin(z);  // the turn round z
        return Z * Y * X;  // all three together
    }

    // A screen is often saved as light, not as color: then its light is what is shown, and it glows.
    static bool Lit(Json mat)
    {
        var pbr = mat.Get("pbrMetallicRoughness");  // how the material looks
        bool dark = pbr.Floats("baseColorFactor", 1, 1, 1, 1).Take(3).All(v => v < 0.1f);  // is its own color black
        // it has a picture that shines
        return mat.Has("emissiveTexture") && mat.Floats("emissiveFactor", 0, 0, 0).Any(v => v > 0.1f)
               // and no other picture
               && (dark || !pbr.Has("baseColorTexture") || pbr.Get("baseColorTexture").Int("index") == mat.Get("emissiveTexture").Int("index"));
    }

    static Texture2D Picture(Json g, Json mat, byte[] d, int bin)  // a material's color picture
    {
        var old = mat.Get("extensions").Get("KHR_materials_pbrSpecularGlossiness");  // an older way to save a material
        // the picture that is shown
        var tex = Lit(mat) ? mat.Get("emissiveTexture") : mat.Get("pbrMetallicRoughness").Has("baseColorTexture") ? mat.Get("pbrMetallicRoughness").Get("baseColorTexture") : old.Get("diffuseTexture");
        if (!tex.Has("index")) return null;  // it has none
        var img = g.Get("images").List[g.Get("textures").List[tex.Int("index")].Int("source")];  // which picture it is
        if (!img.Has("bufferView")) return null;  // it is not in the file
        var v = g.Get("bufferViews").List[img.Int("bufferView")];  // where it is
        var bytes = new byte[v.Int("byteLength")];  // room for it
        Buffer.BlockCopy(d, bin + v.Int("byteOffset"), bytes, 0, bytes.Length);  // copy it out of the file
        var t = new Texture2D(2, 2, TextureFormat.RGBA32, true);  // an empty picture
        return t.LoadImage(bytes) ? t : null;  // open it
    }
}
