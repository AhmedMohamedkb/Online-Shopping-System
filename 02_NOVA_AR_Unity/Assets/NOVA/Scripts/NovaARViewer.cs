// NOVA AR viewer (Labs 9-10): point the webcam at a NOVA card and the 3D product stands on it, with a floating
// price tag (name, price, specs) that always turns to face you. A standalone Unity app.
//  - Product cards: an image target named after a product id (phone, laptop, ...) always shows that product,
//    like a shelf tag in the store. Several cards can be in view at once.
//  - Section cards (section-audio, ...) show the products of one section of the store, and the platform card shows all
//    of them: left / right arrows change the product on the card you looked at last.
//  - Drag with the mouse: turn the product you looked at last. R: put them all back.
// Without a Vuforia license key (vuforia_license.txt) it runs in Preview mode: the product on a virtual card.
using System;                      // Exception
using System.Collections.Generic;  // List, Dictionary
using System.IO;                   // files
using System.Linq;                 // Where, Select
using UnityEngine;                 // Unity basics
using Vuforia;                     // Vuforia AR

public class NovaARViewer : MonoBehaviour
{
    public Material productMaterial;                         // material with the NOVA/Product shader (set by NovaSceneBuilder)
    [Range(0.1f, 0.6f)] public float sizeOnCard = 0.32f;    // product radius as a part of the card's short side

    enum Mode { Starting, AR, Preview }  // waiting for Vuforia; camera AR; virtual card
    Mode mode = Mode.Starting;
    string status = "Starting...";       // text shown on screen
    int browseIndex;            // product on the browse card(s)

    // One product standing on one card.
    class Rig
    {
        public Transform anchor, spin, tag;   // attached to the card; turns the model; the price tag
        public MeshFilter model;              // the 3D model
        public TextMesh title, details;       // price tag texts
        public int index;                     // which product
        public string section;             // only this section's products (a section card), or null for all
        public MeshRenderer look; public Transform shadow;  // draws the model; the soft shadow under it
        public bool fixedProduct, turnedByHand, seen;  // a product card, turned by hand, in view now
        public float swayStart;               // when the sway animation started
    }
    readonly List<Rig> rigs = new List<Rig>();                                    // every product on every card
    readonly Dictionary<ObserverBehaviour, Rig> rigOf = new Dictionary<ObserverBehaviour, Rig>();  // card -> its product
    Rig lastSeen;  // the product seen last (the mouse turns this one)
    Font font;     // font for the price tags

    // ---------- start ----------

    // Before any scene object wakes up: Vuforia waits for us, so we can give it the key from vuforia_license.txt.
    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
    static void HoldVuforia()
    {
        var cfg = VuforiaConfiguration.Instance;
        if (cfg != null) cfg.Vuforia.DelayedInitialization = true;  // do not start Vuforia by itself
    }

    void Start()
    {
        font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");  // Unity's built-in font
        string key = LicenseKey();
        var cfg = VuforiaConfiguration.Instance;
        if (VuforiaBehaviour.Instance == null || cfg == null)  // no AR camera in the scene
            EnterPreview("Vuforia is not in this scene (use the NOVA menu > Rebuild AR scene).");
        else if (string.IsNullOrEmpty(key))                    // no license key
            EnterPreview("No Vuforia license key yet: paste it into vuforia_license.txt (in the project folder).");
        else
        {
            cfg.Vuforia.LicenseKey = key;
            VuforiaApplication.Instance.OnVuforiaInitialized += OnVuforiaInitialized;  // called when it has started (or failed)
            VuforiaApplication.Instance.OnVuforiaStarted += OnVuforiaStarted;          // called when the camera runs
            if (VuforiaApplication.Instance.IsRunning) OnVuforiaStarted();             // already running
            else if (!VuforiaApplication.Instance.IsInitialized) VuforiaApplication.Instance.Initialize();  // start it now
            status = "Starting the camera...";
            StartCoroutine(GiveUpIfVuforiaHangs());
        }
    }

    // Vuforia sends no event when it refuses to start (for example when its Developer Agreement was not accepted).
    System.Collections.IEnumerator GiveUpIfVuforiaHangs()
    {
        yield return new WaitForSeconds(15);  // wait 15 seconds
        if (mode == Mode.Starting)            // still not started: show the preview with a hint
            EnterPreview("Vuforia did not start. In Unity: Help > Vuforia Engine > Show Developer Agreement > Accept, " +
                         "check no other program is using the webcam, then press Play again.");
    }

    // The key from vuforia_license.txt (next to Assets), or the one typed into Vuforia Engine Configuration.
    static string LicenseKey()
    {
        string file = Path.Combine(Application.dataPath, "..", "vuforia_license.txt");
        if (File.Exists(file))
            foreach (var raw in File.ReadAllLines(file))  // the first line that is not empty or a # comment
            {
                var line = raw.Trim();
                if (line.Length > 0 && !line.StartsWith("#")) return line;
            }
        var cfg = VuforiaConfiguration.Instance;
        return cfg != null ? cfg.Vuforia.LicenseKey?.Trim() : null;
    }

    void OnVuforiaInitialized(VuforiaInitError error)
    {
        if (error != VuforiaInitError.NONE)  // it failed: preview instead
            EnterPreview("Vuforia could not start (" + error + "). Check the license key and the camera.");
    }

    // The camera runs: load every image target and put a product on each.
    void OnVuforiaStarted()
    {
        if (mode == Mode.AR) return;  // only once
        mode = Mode.AR;
        var known = new HashSet<string>();  // names already loaded from a database
        foreach (var (db, name) in DatabaseTargets())  // every target in every database
        {
            ObserverBehaviour target = null;
            string error = "";
            foreach (var path in DatabasePaths(db))  // try each way of naming the database
            {
                try { target = VuforiaBehaviour.Instance.ObserverFactory.CreateImageTarget(path, name); break; }  // Lab 10: Image Target "From database"
                catch (Exception e) { error += "\n  " + path + ": " + e.Message; }
            }
            if (target == null) { Debug.LogWarning("NOVA AR: could not load target " + name + error); continue; }
            known.Add(name);  // remember it, so the same card is not added twice
            AddTarget(target, name);  // put a product on it
        }
        // Cards that are not in the database: Vuforia makes a target from the picture itself, so no upload is needed.
        string cards = Path.Combine(Application.streamingAssetsPath, "Cards");  // Assets/StreamingAssets/Cards
        if (Directory.Exists(cards))
            foreach (var file in Directory.GetFiles(cards, "*.png"))  // every card picture there
            {
                string name = Path.GetFileNameWithoutExtension(file);  // the file name is the product id, e.g. tablet
                if (known.Contains(name)) continue;  // already loaded from the database
                try
                {
                    var png = new Texture2D(2, 2);  // size changes when the picture loads
                    png.LoadImage(File.ReadAllBytes(file));  // read the PNG
                    var picture = new Texture2D(png.width, png.height, TextureFormat.RGB24, false);   // a format Vuforia accepts
                    picture.SetPixels32(png.GetPixels32());  // copy the pixels into it
                    picture.Apply();
                    AddTarget(VuforiaBehaviour.Instance.ObserverFactory.CreateImageTarget(picture, 0.3f, name), name);  // a 0.3 m wide target made at runtime
                }
                catch (Exception e) { Debug.LogWarning("NOVA AR: could not make a target from " + name + ".png: " + e.Message); }  // skip a picture that fails
            }
        status = rigOf.Count > 0
            ? "Point the camera at a NOVA card."
            : "No target database could be loaded. Make one in Vuforia's Target Manager (see README.md in the project folder).";
    }

    // Puts a product on a card target (from the database or made from a picture).
    void AddTarget(ObserverBehaviour target, string name)
    {
        int product = NovaProducts.IndexOf(name);  // a product card if named after a product
        string section = SectionOfCard(name);
        var rig = BuildRig(product >= 0 ? product : browseIndex, product >= 0, section);
        float w = 0.3f, h = 0.21f;  // card size if Vuforia does not say
        if (target is ImageTargetBehaviour image) { var size = image.GetSize(); w = size.x; h = size.y; }
        Place(rig, target.transform, Mathf.Min(w, h));  // stand the product on the card
        rig.anchor.gameObject.SetActive(false);  // hidden until the card is seen
        rigOf[target] = rig;
        target.OnTargetStatusChanged += OnTargetStatusChanged;  // be told when the card is seen or lost
        Debug.Log("NOVA AR: loaded target " + name + (product >= 0 ? " (" + NovaProducts.All[product].Name + " card)" : " (browse card)"));
    }

    // Ways to name a database for Vuforia: relative to StreamingAssets, the full path, and a copy in a folder
    // without spaces (a space in the path can stop the database loading).
    static IEnumerable<string> DatabasePaths(string db)
    {
        yield return db;  // 1: relative
        string full = Path.Combine(Application.streamingAssetsPath, db).Replace('\\', '/');
        yield return full;  // 2: full path
        string copyDir = Path.Combine(Path.GetTempPath(), "nova_ar_db");
        string copy = null;
        try
        {
            Directory.CreateDirectory(copyDir);
            foreach (var ext in new[] { ".xml", ".dat" })  // copy both files of the database
                File.Copy(Path.ChangeExtension(full, ext), Path.Combine(copyDir, Path.GetFileNameWithoutExtension(full) + ext), true);
            copy = Path.Combine(copyDir, Path.GetFileName(full)).Replace('\\', '/');
        }
        catch (Exception e) { Debug.LogWarning("NOVA AR: could not copy the database: " + e.Message); }
        if (copy != null && !copy.Contains(" ")) yield return copy;  // 3: the copy, if its path has no spaces
    }

    // Every image target of every Vuforia database in StreamingAssets/Vuforia (the .xml next to each .dat).
    static IEnumerable<(string db, string name)> DatabaseTargets()
    {
        string dir = Path.Combine(Application.streamingAssetsPath, "Vuforia");
        if (!Directory.Exists(dir)) yield break;
        foreach (var xml in Directory.GetFiles(dir, "*.xml"))  // each database
            foreach (System.Text.RegularExpressions.Match m in System.Text.RegularExpressions.Regex.Matches(
                         File.ReadAllText(xml), "<ImageTarget[^>]*\\bname=\"([^\"]+)\""))  // each <ImageTarget name="...">
                yield return ("Vuforia/" + Path.GetFileName(xml), m.Groups[1].Value);
    }

    // A card was found or lost: show or hide its product.
    void OnTargetStatusChanged(ObserverBehaviour target, TargetStatus s)
    {
        if (!rigOf.TryGetValue(target, out var rig)) return;
        bool seen = s.Status == Status.TRACKED || s.Status == Status.EXTENDED_TRACKED;
        if (seen == rig.seen) return;  // no change
        rig.seen = seen;
        rig.anchor.gameObject.SetActive(seen);
        if (seen) lastSeen = rig;
    }

    // Preview: the camera looks at a virtual card on a dark background.
    void EnterPreview(string why)
    {
        mode = Mode.Preview;
        status = why;
        var cam = Camera.main;
        if (VuforiaBehaviour.Instance != null) VuforiaBehaviour.Instance.enabled = false;  // switch Vuforia off
        if (cam != null)  // place the camera looking down at the card
        {
            cam.clearFlags = CameraClearFlags.SolidColor;
            cam.backgroundColor = new Color(0.06f, 0.055f, 0.1f);
            cam.fieldOfView = 40;
            cam.nearClipPlane = 0.01f;
            cam.farClipPlane = 50;
            cam.transform.SetPositionAndRotation(new Vector3(0, 0.24f, -0.42f), Quaternion.identity);
            cam.transform.LookAt(new Vector3(0, 0.1f, 0));
        }
        var card = new GameObject("Virtual NOVA card").transform;   // y up, like a Vuforia image target
        var quad = GameObject.CreatePrimitive(PrimitiveType.Quad);   // a flat rectangle for the card picture
        Destroy(quad.GetComponent<Collider>());
        quad.transform.SetParent(card, false);
        quad.transform.localRotation = Quaternion.Euler(90, 0, 0);  // lay it flat
        quad.transform.localScale = new Vector3(0.3f, 0.21f, 1);    // 30 x 21 cm
        var tex = Resources.Load<Texture2D>("NovaCard");             // the card picture (Assets/NOVA/Resources)
        var shader = Shader.Find("Unlit/Texture");
        if (tex != null && shader != null) quad.GetComponent<Renderer>().material = new Material(shader) { mainTexture = tex };
        var rig = BuildRig(browseIndex, false);  // a browse product on it
        Place(rig, card, 0.21f);
        rig.seen = true;
        lastSeen = rig;
    }

    // ---------- a product with its price tag ----------

    // Creates the objects for one product: anchor -> spin -> model, and the price tag.
    Rig BuildRig(int index, bool fixedProduct, string section = null)
    {
        var rig = new Rig { fixedProduct = fixedProduct, section = section };
        if (section != null) index = Array.FindIndex(NovaProducts.All, p => p.Section == section);  // its first product
        rig.anchor = new GameObject("Product anchor").transform;
        rig.spin = new GameObject("Product").transform;
        rig.spin.SetParent(rig.anchor, false);
        var go = new GameObject("Model");
        go.transform.SetParent(rig.spin, false);
        rig.model = go.AddComponent<MeshFilter>();  // holds the 3D shape
        var mat = productMaterial != null ? productMaterial : new Material(Shader.Find("NOVA/Product"));
        rig.look = go.AddComponent<MeshRenderer>();
        rig.look.sharedMaterial = mat;
        BuildShadow(rig);
        BuildPriceTag(rig);
        rigs.Add(rig);
        SetProduct(rig, index);
        return rig;
    }

    // A dark panel with the name, price and specs, floating above the product (units: product radius = 1).
    void BuildPriceTag(Rig rig)
    {
        rig.tag = new GameObject("Price tag").transform;
        rig.tag.SetParent(rig.anchor, false);

        var panel = GameObject.CreatePrimitive(PrimitiveType.Quad);  // the dark background
        Destroy(panel.GetComponent<Collider>());
        panel.name = "Panel";
        panel.transform.SetParent(rig.tag, false);
        panel.transform.localScale = new Vector3(3.2f, 1.25f, 1);
        var panelMat = new Material(Shader.Find("Sprites/Default")) { color = new Color(0.06f, 0.055f, 0.1f, 0.85f), renderQueue = 3000 };  // see-through dark
        panel.GetComponent<Renderer>().sharedMaterial = panelMat;

        rig.title = Text(rig.tag, "Title", new Vector3(-1.48f, 0.55f, -0.01f), 64, 0.045f, Color.white);  // product name
        rig.title.fontStyle = FontStyle.Bold;
        rig.details = Text(rig.tag, "Details", new Vector3(-1.48f, 0.22f, -0.01f), 48, 0.032f, new Color(0.85f, 0.85f, 0.92f));  // price and specs
    }

    // A 3D text object.
    TextMesh Text(Transform parent, string name, Vector3 pos, int size, float charSize, Color color)
    {
        var go = new GameObject(name);
        go.transform.SetParent(parent, false);
        go.transform.localPosition = pos;
        var t = go.AddComponent<TextMesh>();
        t.font = font;
        t.fontSize = size;
        t.characterSize = charSize;
        t.anchor = TextAnchor.UpperLeft;
        t.color = color;
        go.GetComponent<MeshRenderer>().sharedMaterial = new Material(font.material) { renderQueue = 3001 };  // drawn after the panel
        return t;
    }

    // Shows product number i on this rig (wraps round the list).
    void SetProduct(Rig rig, int i)
    {
        int n = NovaProducts.All.Length;
        rig.index = ((i % n) + n) % n;  // keep it between 0 and n-1, also for negative i
        var p = NovaProducts.All[rig.index];
        var model = NovaProducts.ModelFor(p, productMaterial != null ? productMaterial : rig.look.sharedMaterial);
        rig.model.sharedMesh = model.Mesh;
        rig.look.sharedMaterials = model.Materials;
        rig.title.text = p.Name;
        rig.title.characterSize = 0.045f;
        float wide = rig.title.GetComponent<MeshRenderer>().localBounds.size.x;
        if (wide > 2.9f) rig.title.characterSize *= 2.9f / wide;  // a long name gets smaller, so it stays on the panel
        rig.details.text = "<color=#4bde9f>" + p.PriceText + "</color>\n" + string.Join("\n", p.Specs);  // green price, then specs
        FitOnCard(rig);
        ResetTurn(rig);
    }

    // The section a card is for: "section-audio" -> "Audio", or null for other cards (or a section without products).
    static string SectionOfCard(string name) =>
        name.StartsWith("section-") ? NovaProducts.All.Select(p => p.Section).FirstOrDefault(s => s.ToLowerInvariant() == name.Substring(8)) : null;

    // Shows the next or previous product on a browse card, within its section.
    void Browse(Rig rig, int step)
    {
        int n = NovaProducts.All.Length, i = rig.index;
        do i = ((i + step) % n + n) % n; while (rig.section != null && NovaProducts.All[i].Section != rig.section && i != rig.index);
        SetProduct(rig, i);
        if (rig.section == null) browseIndex = i;
    }

    // A soft dark spot on the card, so the product seems to stand on it.
    static Material shadowLook;
    void BuildShadow(Rig rig)
    {
        if (shadowLook == null)
        {
            var spot = new Texture2D(64, 64, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp };
            for (int y = 0; y < 64; y++)
                for (int x = 0; x < 64; x++)
                {
                    float r = new Vector2(x - 31.5f, y - 31.5f).magnitude / 31.5f;  // 0 in the middle, 1 at the edge
                    spot.SetPixel(x, y, new Color(0, 0, 0, 0.55f * Mathf.SmoothStep(1, 0, r)));
                }
            spot.Apply();
            shadowLook = new Material(Shader.Find("Sprites/Default")) { mainTexture = spot, renderQueue = 2900 };
        }
        var quad = GameObject.CreatePrimitive(PrimitiveType.Quad);
        Destroy(quad.GetComponent<Collider>());
        quad.name = "Shadow";
        rig.shadow = quad.transform;
        rig.shadow.SetParent(rig.anchor, false);
        rig.shadow.localPosition = new Vector3(0, 0.01f, 0);  // just above the card
        rig.shadow.localRotation = Quaternion.Euler(90, 0, 0);
        quad.GetComponent<Renderer>().sharedMaterial = shadowLook;
    }

    // Stand the product on a card. cardSize: the card's short side in world units.
    void Place(Rig rig, Transform card, float cardSize)
    {
        rig.anchor.SetParent(card, false);  // move with the card
        rig.anchor.localPosition = Vector3.zero;
        rig.anchor.localRotation = Quaternion.identity;
        float s = card.lossyScale.x != 0 ? card.lossyScale.x : 1;  // undo the card's own scale
        rig.anchor.localScale = Vector3.one * (sizeOnCard * cardSize / s);
        FitOnCard(rig);
    }

    // The model's bottom on the card, the tag above its top.
    void FitOnCard(Rig rig)
    {
        var b = rig.model.sharedMesh != null ? rig.model.sharedMesh.bounds : new Bounds(Vector3.zero, Vector3.one * 2);
        rig.spin.localPosition = new Vector3(0, -b.min.y, 0);                    // bottom on the card
        rig.tag.localPosition = new Vector3(0, b.size.y + 1.05f, 0);            // the price tag floats above it
        rig.shadow.localScale = new Vector3(b.size.x * 1.35f + 0.25f, b.size.z * 1.35f + 0.25f, 1);  // as wide as the product
    }

    // Back to the swaying start position.
    void ResetTurn(Rig rig) { rig.turnedByHand = false; rig.swayStart = Time.time; rig.spin.localRotation = Quaternion.identity; }

    // Turns a product around the camera's own axes (mouse drag).
    void Turn(Rig rig, float yawDeg, float pitchDeg)
    {
        var cam = Camera.main;
        if (rig == null || cam == null) return;
        rig.turnedByHand = true;  // stop the sway
        rig.spin.Rotate(cam.transform.up, -yawDeg, Space.World);
        rig.spin.Rotate(cam.transform.right, pitchDeg, Space.World);
    }

    // ---------- every frame ----------

    void Update()
    {
        var cam = Camera.main;
        foreach (var rig in rigs)
        {
            if (!rig.turnedByHand)   // sway, so the front stays in view
                rig.spin.localRotation = Quaternion.Euler(0, Mathf.Rad2Deg * 0.6f * Mathf.Sin((Time.time - rig.swayStart) / 1.5f), 0);
            if (cam != null && rig.tag.gameObject.activeInHierarchy)   // the tag always faces the camera
                rig.tag.rotation = Quaternion.LookRotation(rig.tag.position - cam.transform.position, cam.transform.up);
        }
    }

    // ---------- screen text, mouse and keyboard ----------

    GUIStyle big, small;  // text styles for the on-screen panel

    void OnGUI()
    {
        var e = Event.current;
        if (e.type == EventType.KeyDown)
        {
            int step = e.keyCode == KeyCode.RightArrow ? 1 : e.keyCode == KeyCode.LeftArrow ? -1 : 0;  // right = next, left = previous
            if (step != 0)
            {
                var card = lastSeen != null && !lastSeen.fixedProduct ? lastSeen : rigs.FirstOrDefault(r => r.seen && !r.fixedProduct);
                if (card != null) Browse(card, step);
            }
            else if (e.keyCode == KeyCode.R) foreach (var rig in rigs) ResetTurn(rig);  // R: reset all
        }
        else if (e.type == EventType.MouseDrag) Turn(lastSeen, e.delta.x * 0.5f, e.delta.y * 0.5f);  // drag: turn

        float k = Mathf.Max(1, Screen.height / 720f);  // scale the text with the window
        if (big == null)  // create the styles once
        {
            big = new GUIStyle(GUI.skin.label) { fontStyle = FontStyle.Bold };
            small = new GUIStyle(GUI.skin.label) { wordWrap = true };
        }
        big.fontSize = Mathf.RoundToInt(26 * k);
        small.fontSize = Mathf.RoundToInt(15 * k);

        var inView = rigs.Where(r => r.seen).Select(r => NovaProducts.All[r.index].Name).ToList();  // names of the products in view
        float w = 440 * k;
        GUI.color = new Color(0, 0, 0, 0.55f);  // see-through black box behind the text
        GUI.DrawTexture(new Rect(10 * k, 10 * k, w, 150 * k), Texture2D.whiteTexture);
        GUI.color = Color.white;
        GUILayout.BeginArea(new Rect(22 * k, 18 * k, w - 24 * k, 140 * k));
        GUILayout.Label("NOVA AR", big);
        GUILayout.Label((mode == Mode.Preview ? "Preview mode. " : "") +
                        (inView.Count > 0 && mode == Mode.AR ? "On the cards: " + string.Join(", ", inView) : status), small);
        GUILayout.Label("← →: next product on the card · Drag: turn · R: reset", small);
        GUILayout.EndArea();
    }

    // Stop listening to Vuforia when this object goes away.
    void OnDestroy()
    {
        if (VuforiaApplication.Instance != null)
        {
            VuforiaApplication.Instance.OnVuforiaInitialized -= OnVuforiaInitialized;
            VuforiaApplication.Instance.OnVuforiaStarted -= OnVuforiaStarted;
        }
        foreach (var t in rigOf.Keys) if (t != null) t.OnTargetStatusChanged -= OnTargetStatusChanged;
    }
}
