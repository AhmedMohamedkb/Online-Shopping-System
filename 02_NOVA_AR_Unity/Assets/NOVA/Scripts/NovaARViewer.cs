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

public class NovaARViewer : MonoBehaviour  // the script of the app
{
    public Material productMaterial;                         // material with the NOVA/Product shader (set by NovaSceneBuilder)
    [Range(0.1f, 0.6f)] public float sizeOnCard = 0.32f;    // product radius as a part of the card's short side

    enum Mode { Starting, AR, Preview }  // waiting for Vuforia; camera AR; virtual card
    Mode mode = Mode.Starting;  // what it is doing now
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
    static void HoldVuforia()  // runs before the scene
    {
        var cfg = VuforiaConfiguration.Instance;  // the settings of Vuforia
        if (cfg != null) cfg.Vuforia.DelayedInitialization = true;  // do not start Vuforia by itself
    }

    void Start()  // runs once when the app starts
    {
        font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");  // Unity's built-in font
        string key = LicenseKey();  // the key of Vuforia
        var cfg = VuforiaConfiguration.Instance;  // the settings of Vuforia
        if (VuforiaBehaviour.Instance == null || cfg == null)  // no AR camera in the scene
            // show the products without the camera
            EnterPreview("Vuforia is not in this scene (use the NOVA menu > Rebuild AR scene).");
        else if (string.IsNullOrEmpty(key))                    // no license key
            // show the products without the camera
            EnterPreview("No Vuforia license key yet: paste it into vuforia_license.txt (in the project folder).");
        else
        {
            cfg.Vuforia.LicenseKey = key;  // give Vuforia the key
            VuforiaApplication.Instance.OnVuforiaInitialized += OnVuforiaInitialized;  // called when it has started (or failed)
            VuforiaApplication.Instance.OnVuforiaStarted += OnVuforiaStarted;          // called when the camera runs
            if (VuforiaApplication.Instance.IsRunning) OnVuforiaStarted();             // already running
            else if (!VuforiaApplication.Instance.IsInitialized) VuforiaApplication.Instance.Initialize();  // start it now
            status = "Starting the camera...";  // the text on the screen
            StartCoroutine(GiveUpIfVuforiaHangs());  // wait, but not forever
        }
    }

    // Vuforia sends no event when it refuses to start (for example when its Developer Agreement was not accepted).
    System.Collections.IEnumerator GiveUpIfVuforiaHangs()
    {
        yield return new WaitForSeconds(15);  // wait 15 seconds
        if (mode == Mode.Starting)            // still not started: show the preview with a hint
            // what the user can do
            EnterPreview("Vuforia did not start. In Unity: Help > Vuforia Engine > Show Developer Agreement > Accept, " +
                         "check no other program is using the webcam, then press Play again.");  // the rest of the text
    }

    // The key from vuforia_license.txt (next to Assets), or the one typed into Vuforia Engine Configuration.
    static string LicenseKey()
    {
        string file = Path.Combine(Application.dataPath, "..", "vuforia_license.txt");  // the file with the key
        if (File.Exists(file))  // it is there
            foreach (var raw in File.ReadAllLines(file))  // the first line that is not empty or a # comment
            {
                var line = raw.Trim();  // without spaces
                if (line.Length > 0 && !line.StartsWith("#")) return line;  // not empty and not a comment
            }
        var cfg = VuforiaConfiguration.Instance;  // the settings of Vuforia
        return cfg != null ? cfg.Vuforia.LicenseKey?.Trim() : null;  // the key that is saved there, or nothing
    }

    void OnVuforiaInitialized(VuforiaInitError error)  // called when Vuforia is ready
    {
        if (error != VuforiaInitError.NONE)  // it failed: preview instead
            // say what went wrong
            EnterPreview("Vuforia could not start (" + error + "). Check the license key and the camera.");
    }

    // The camera runs: load every image target and put a product on each.
    void OnVuforiaStarted()
    {
        if (mode == Mode.AR) return;  // only once
        mode = Mode.AR;  // the camera is used now
        var known = new HashSet<string>();  // names already loaded from a database
        foreach (var (db, name) in DatabaseTargets())  // every target in every database
        {
            ObserverBehaviour target = null;  // nothing found yet
            string error = "";  // what went wrong
            foreach (var path in DatabasePaths(db))  // try each way of naming the database
            {
                try { target = VuforiaBehaviour.Instance.ObserverFactory.CreateImageTarget(path, name); break; }  // Lab 10: Image Target "From database"
                catch (Exception e) { error += "\n  " + path + ": " + e.Message; }  // remember why it failed
            }
            // say why, and go to the next one
            if (target == null) { Debug.LogWarning("NOVA AR: could not load target " + name + error); continue; }
            known.Add(name);  // remember it, so the same card is not added twice
            AddTarget(target, name);  // put a product on it
        }
        // Cards that are not in the database: Vuforia makes a target from the picture itself, so no upload is needed.
        string cards = Path.Combine(Application.streamingAssetsPath, "Cards");  // Assets/StreamingAssets/Cards
        if (Directory.Exists(cards))  // the folder is there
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
                    picture.Apply();  // the picture is ready
                    AddTarget(VuforiaBehaviour.Instance.ObserverFactory.CreateImageTarget(picture, 0.3f, name), name);  // a 0.3 m wide target made at runtime
                }
                catch (Exception e) { Debug.LogWarning("NOVA AR: could not make a target from " + name + ".png: " + e.Message); }  // skip a picture that fails
            }
        status = rigOf.Count > 0  // at least one card works
            ? "Point the camera at a NOVA card."  // tell the user what to do
            // say what is missing
            : "No target database could be loaded. Make one in Vuforia's Target Manager (see README.md in the project folder).";
    }

    // Puts a product on a card target (from the database or made from a picture).
    void AddTarget(ObserverBehaviour target, string name)
    {
        int product = NovaProducts.IndexOf(name);  // a product card if named after a product
        string section = SectionOfCard(name);  // or a card for a section
        var rig = BuildRig(product >= 0 ? product : browseIndex, product >= 0, section);  // the product for this card
        float w = 0.3f, h = 0.21f;  // card size if Vuforia does not say
        // use the real size of the card
        if (target is ImageTargetBehaviour image) { var size = image.GetSize(); w = size.x; h = size.y; }
        Place(rig, target.transform, Mathf.Min(w, h));  // stand the product on the card
        rig.anchor.gameObject.SetActive(false);  // hidden until the card is seen
        rigOf[target] = rig;  // remember which product belongs to it
        target.OnTargetStatusChanged += OnTargetStatusChanged;  // be told when the card is seen or lost
        // say what was loaded
        Debug.Log("NOVA AR: loaded target " + name + (product >= 0 ? " (" + NovaProducts.All[product].Name + " card)" : " (browse card)"));
    }

    // Ways to name a database for Vuforia: relative to StreamingAssets, the full path, and a copy in a folder
    // without spaces (a space in the path can stop the database loading).
    static IEnumerable<string> DatabasePaths(string db)
    {
        yield return db;  // 1: relative
        string full = Path.Combine(Application.streamingAssetsPath, db).Replace('\\', '/');  // with the full folder name
        yield return full;  // 2: full path
        string copyDir = Path.Combine(Path.GetTempPath(), "nova_ar_db");  // a folder for the copy
        string copy = null;  // no copy yet
        try
        {
            Directory.CreateDirectory(copyDir);  // make the folder
            foreach (var ext in new[] { ".xml", ".dat" })  // copy both files of the database
                // copy one file
                File.Copy(Path.ChangeExtension(full, ext), Path.Combine(copyDir, Path.GetFileNameWithoutExtension(full) + ext), true);
            copy = Path.Combine(copyDir, Path.GetFileName(full)).Replace('\\', '/');  // where the copy is
        }
        // say that it did not work
        catch (Exception e) { Debug.LogWarning("NOVA AR: could not copy the database: " + e.Message); }
        if (copy != null && !copy.Contains(" ")) yield return copy;  // 3: the copy, if its path has no spaces
    }

    // Every image target of every Vuforia database in StreamingAssets/Vuforia (the .xml next to each .dat).
    static IEnumerable<(string db, string name)> DatabaseTargets()
    {
        string dir = Path.Combine(Application.streamingAssetsPath, "Vuforia");  // the folder of the databases
        if (!Directory.Exists(dir)) yield break;  // there is none
        foreach (var xml in Directory.GetFiles(dir, "*.xml"))  // each database
            // look for the names in it
            foreach (System.Text.RegularExpressions.Match m in System.Text.RegularExpressions.Regex.Matches(
                         File.ReadAllText(xml), "<ImageTarget[^>]*\\bname=\"([^\"]+)\""))  // each <ImageTarget name="...">
                yield return ("Vuforia/" + Path.GetFileName(xml), m.Groups[1].Value);  // give back the database and the name
    }

    // A card was found or lost: show or hide its product.
    void OnTargetStatusChanged(ObserverBehaviour target, TargetStatus s)
    {
        if (!rigOf.TryGetValue(target, out var rig)) return;  // not one of our cards
        bool seen = s.Status == Status.TRACKED || s.Status == Status.EXTENDED_TRACKED;  // is the card in view
        if (seen == rig.seen) return;  // no change
        rig.seen = seen;  // remember it
        rig.anchor.gameObject.SetActive(seen);  // show it or hide it
        if (seen) lastSeen = rig;  // the mouse and the keys work on this one
    }

    // Preview: the camera looks at a virtual card on a dark background.
    void EnterPreview(string why)
    {
        mode = Mode.Preview;  // no camera is used now
        status = why;  // say why
        var cam = Camera.main;  // the camera of the scene
        if (VuforiaBehaviour.Instance != null) VuforiaBehaviour.Instance.enabled = false;  // switch Vuforia off
        if (cam != null)  // place the camera looking down at the card
        {
            cam.clearFlags = CameraClearFlags.SolidColor;  // without a sky
            cam.backgroundColor = new Color(0.06f, 0.055f, 0.1f);  // a dark background
            cam.fieldOfView = 40;  // how wide it sees
            cam.nearClipPlane = 0.01f;  // see things very close
            cam.farClipPlane = 50;  // and up to here
            // above and in front of the card
            cam.transform.SetPositionAndRotation(new Vector3(0, 0.24f, -0.42f), Quaternion.identity);
            cam.transform.LookAt(new Vector3(0, 0.1f, 0));  // look at the product
        }
        var card = new GameObject("Virtual NOVA card").transform;   // y up, like a Vuforia image target
        var quad = GameObject.CreatePrimitive(PrimitiveType.Quad);   // a flat rectangle for the card picture
        Destroy(quad.GetComponent<Collider>());  // nothing has to touch it
        quad.transform.SetParent(card, false);  // it belongs to the card
        quad.transform.localRotation = Quaternion.Euler(90, 0, 0);  // lay it flat
        quad.transform.localScale = new Vector3(0.3f, 0.21f, 1);    // 30 x 21 cm
        var tex = Resources.Load<Texture2D>("NovaCard");             // the card picture (Assets/NOVA/Resources)
        var shader = Shader.Find("Unlit/Texture");  // a shader without light
        // put the picture on the card
        if (tex != null && shader != null) quad.GetComponent<Renderer>().material = new Material(shader) { mainTexture = tex };
        var rig = BuildRig(browseIndex, false);  // a browse product on it
        Place(rig, card, 0.21f);  // stand it on the card
        rig.seen = true;  // it is always in view
        lastSeen = rig;  // the mouse and the keys work on this one
    }

    // ---------- a product with its price tag ----------

    // Creates the objects for one product: anchor -> spin -> model, and the price tag.
    Rig BuildRig(int index, bool fixedProduct, string section = null)
    {
        var rig = new Rig { fixedProduct = fixedProduct, section = section };  // a new product place
        if (section != null) index = Array.FindIndex(NovaProducts.All, p => p.Section == section);  // its first product
        rig.anchor = new GameObject("Product anchor").transform;  // the part that stays on the card
        rig.spin = new GameObject("Product").transform;  // the part that turns
        rig.spin.SetParent(rig.anchor, false);  // it belongs to the first part
        var go = new GameObject("Model");  // the 3D model itself
        go.transform.SetParent(rig.spin, false);  // it turns with the second part
        rig.model = go.AddComponent<MeshFilter>();  // holds the 3D shape
        var mat = productMaterial != null ? productMaterial : new Material(Shader.Find("NOVA/Product"));  // our material
        rig.look = go.AddComponent<MeshRenderer>();  // draws the shape
        rig.look.sharedMaterial = mat;  // with this material
        BuildShadow(rig);  // the soft shadow
        BuildPriceTag(rig);  // the text above it
        rigs.Add(rig);  // remember it
        SetProduct(rig, index);  // put the product in it
        return rig;  // give it back
    }

    // A dark panel with the name, price and specs, floating above the product (units: product radius = 1).
    void BuildPriceTag(Rig rig)
    {
        rig.tag = new GameObject("Price tag").transform;  // the whole price tag
        rig.tag.SetParent(rig.anchor, false);  // it stays above the product

        var panel = GameObject.CreatePrimitive(PrimitiveType.Quad);  // the dark background
        Destroy(panel.GetComponent<Collider>());  // nothing has to touch it
        panel.name = "Panel";  // its name in Unity
        panel.transform.SetParent(rig.tag, false);  // it belongs to the price tag
        panel.transform.localScale = new Vector3(3.2f, 1.25f, 1);  // how wide and high it is
        var panelMat = new Material(Shader.Find("Sprites/Default")) { color = new Color(0.06f, 0.055f, 0.1f, 0.85f), renderQueue = 3000 };  // see-through dark
        panel.GetComponent<Renderer>().sharedMaterial = panelMat;  // give the panel this color

        rig.title = Text(rig.tag, "Title", new Vector3(-1.48f, 0.55f, -0.01f), 64, 0.045f, Color.white);  // product name
        rig.title.fontStyle = FontStyle.Bold;  // a bold name
        rig.details = Text(rig.tag, "Details", new Vector3(-1.48f, 0.22f, -0.01f), 48, 0.032f, new Color(0.85f, 0.85f, 0.92f));  // price and specs
    }

    // A 3D text object.
    TextMesh Text(Transform parent, string name, Vector3 pos, int size, float charSize, Color color)
    {
        var go = new GameObject(name);  // a new object
        go.transform.SetParent(parent, false);  // it belongs to the price tag
        go.transform.localPosition = pos;  // where it is
        var t = go.AddComponent<TextMesh>();  // it shows text
        t.font = font;  // which letters
        t.fontSize = size;  // how sharp they are
        t.characterSize = charSize;  // how big they are
        t.anchor = TextAnchor.UpperLeft;  // it begins at the top left
        t.color = color;  // its color
        go.GetComponent<MeshRenderer>().sharedMaterial = new Material(font.material) { renderQueue = 3001 };  // drawn after the panel
        return t;  // give it back
    }

    // Shows product number i on this rig (wraps round the list).
    void SetProduct(Rig rig, int i)
    {
        int n = NovaProducts.All.Length;  // how many products there are
        rig.index = ((i % n) + n) % n;  // keep it between 0 and n-1, also for negative i
        var p = NovaProducts.All[rig.index];  // the product
        // its 3D model
        var model = NovaProducts.ModelFor(p, productMaterial != null ? productMaterial : rig.look.sharedMaterial);
        rig.model.sharedMesh = model.Mesh;  // its shape
        rig.look.sharedMaterials = model.Materials;  // its colors and pictures
        rig.title.text = p.Name;  // its name
        rig.title.characterSize = 0.045f;  // the normal size of the name
        float wide = rig.title.GetComponent<MeshRenderer>().localBounds.size.x;  // how wide the name is
        if (wide > 2.9f) rig.title.characterSize *= 2.9f / wide;  // a long name gets smaller, so it stays on the panel
        rig.details.text = "<color=#4bde9f>" + p.PriceText + "</color>\n" + string.Join("\n", p.Specs);  // green price, then specs
        FitOnCard(rig);  // stand it on the card
        ResetTurn(rig);  // start to sway again
    }

    // The section a card is for: "section-audio" -> "Audio", or null for other cards (or a section without products).
    static string SectionOfCard(string name) =>
        // look for the section with this name
        name.StartsWith("section-") ? NovaProducts.All.Select(p => p.Section).FirstOrDefault(s => s.ToLowerInvariant() == name.Substring(8)) : null;

    // Shows the next or previous product on a browse card, within its section.
    void Browse(Rig rig, int step)
    {
        int n = NovaProducts.All.Length, i = rig.index;  // how many there are, and where we are
        // go on until the section is right
        do i = ((i + step) % n + n) % n; while (rig.section != null && NovaProducts.All[i].Section != rig.section && i != rig.index);
        SetProduct(rig, i);  // show this one
        if (rig.section == null) browseIndex = i;  // remember it for the next card
    }

    // A soft dark spot on the card, so the product seems to stand on it.
    static Material shadowLook;
    void BuildShadow(Rig rig)  // makes the shadow
    {
        if (shadowLook == null)  // only once for all products
        {
            // a small picture
            var spot = new Texture2D(64, 64, TextureFormat.RGBA32, false) { wrapMode = TextureWrapMode.Clamp };
            for (int y = 0; y < 64; y++)  // go through the rows
                for (int x = 0; x < 64; x++)  // go through the points of the row
                {
                    float r = new Vector2(x - 31.5f, y - 31.5f).magnitude / 31.5f;  // 0 in the middle, 1 at the edge
                    // dark in the middle, nothing at the edge
                    spot.SetPixel(x, y, new Color(0, 0, 0, 0.55f * Mathf.SmoothStep(1, 0, r)));
                }
            spot.Apply();  // the picture is ready
            // draw it behind the product
            shadowLook = new Material(Shader.Find("Sprites/Default")) { mainTexture = spot, renderQueue = 2900 };
        }
        var quad = GameObject.CreatePrimitive(PrimitiveType.Quad);  // a flat rectangle
        Destroy(quad.GetComponent<Collider>());  // nothing has to touch it
        quad.name = "Shadow";  // its name in Unity
        rig.shadow = quad.transform;  // remember it
        rig.shadow.SetParent(rig.anchor, false);  // it stays on the card
        rig.shadow.localPosition = new Vector3(0, 0.01f, 0);  // just above the card
        rig.shadow.localRotation = Quaternion.Euler(90, 0, 0);  // lay it flat
        quad.GetComponent<Renderer>().sharedMaterial = shadowLook;  // with the shadow picture
    }

    // Stand the product on a card. cardSize: the card's short side in world units.
    void Place(Rig rig, Transform card, float cardSize)
    {
        rig.anchor.SetParent(card, false);  // move with the card
        rig.anchor.localPosition = Vector3.zero;  // in the middle of the card
        rig.anchor.localRotation = Quaternion.identity;  // not turned
        float s = card.lossyScale.x != 0 ? card.lossyScale.x : 1;  // undo the card's own scale
        rig.anchor.localScale = Vector3.one * (sizeOnCard * cardSize / s);  // the right size for this card
        FitOnCard(rig);  // stand it on the card
    }

    // The model's bottom on the card, the tag above its top.
    void FitOnCard(Rig rig)
    {
        // how big the model is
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
        var cam = Camera.main;  // the camera of the scene
        if (rig == null || cam == null) return;  // nothing to turn
        rig.turnedByHand = true;  // stop the sway
        rig.spin.Rotate(cam.transform.up, -yawDeg, Space.World);  // left and right
        rig.spin.Rotate(cam.transform.right, pitchDeg, Space.World);  // up and down
    }

    // ---------- every frame ----------

    void Update()  // runs for every picture
    {
        var cam = Camera.main;  // the camera of the scene
        foreach (var rig in rigs)  // go through all products
        {
            if (!rig.turnedByHand)   // sway, so the front stays in view
                // a little left and right
                rig.spin.localRotation = Quaternion.Euler(0, Mathf.Rad2Deg * 0.6f * Mathf.Sin((Time.time - rig.swayStart) / 1.5f), 0);
            if (cam != null && rig.tag.gameObject.activeInHierarchy)   // the tag always faces the camera
                // turn it to the camera
                rig.tag.rotation = Quaternion.LookRotation(rig.tag.position - cam.transform.position, cam.transform.up);
        }
    }

    // ---------- screen text, mouse and keyboard ----------

    GUIStyle big, small;  // text styles for the on-screen panel

    void OnGUI()  // draws the text and reads the keys
    {
        var e = Event.current;  // what the user did
        if (e.type == EventType.KeyDown)  // a key was pressed
        {
            int step = e.keyCode == KeyCode.RightArrow ? 1 : e.keyCode == KeyCode.LeftArrow ? -1 : 0;  // right = next, left = previous
            if (step != 0)  // it was an arrow
            {
                // the card that is in view
                var card = lastSeen != null && !lastSeen.fixedProduct ? lastSeen : rigs.FirstOrDefault(r => r.seen && !r.fixedProduct);
                if (card != null) Browse(card, step);  // show another product
            }
            else if (e.keyCode == KeyCode.R) foreach (var rig in rigs) ResetTurn(rig);  // R: reset all
        }
        else if (e.type == EventType.MouseDrag) Turn(lastSeen, e.delta.x * 0.5f, e.delta.y * 0.5f);  // drag: turn

        float k = Mathf.Max(1, Screen.height / 720f);  // scale the text with the window
        if (big == null)  // create the styles once
        {
            big = new GUIStyle(GUI.skin.label) { fontStyle = FontStyle.Bold };  // the large bold text
            small = new GUIStyle(GUI.skin.label) { wordWrap = true };  // the small text
        }
        big.fontSize = Mathf.RoundToInt(26 * k);  // the size of the large text
        small.fontSize = Mathf.RoundToInt(15 * k);  // the size of the small text

        var inView = rigs.Where(r => r.seen).Select(r => NovaProducts.All[r.index].Name).ToList();  // names of the products in view
        float w = 440 * k;  // how wide the box is
        GUI.color = new Color(0, 0, 0, 0.55f);  // see-through black box behind the text
        GUI.DrawTexture(new Rect(10 * k, 10 * k, w, 150 * k), Texture2D.whiteTexture);  // draw the box
        GUI.color = Color.white;  // white text
        GUILayout.BeginArea(new Rect(22 * k, 18 * k, w - 24 * k, 140 * k));  // the place for the text
        GUILayout.Label("NOVA AR", big);  // the name of the app
        GUILayout.Label((mode == Mode.Preview ? "Preview mode. " : "") +  // only without the camera
                        // what is on the cards, or what is happening
                        (inView.Count > 0 && mode == Mode.AR ? "On the cards: " + string.Join(", ", inView) : status), small);
        GUILayout.Label("← →: next product on the card · Drag: turn · R: reset", small);  // the keys
        GUILayout.EndArea();  // the end of the text
    }

    // Stop listening to Vuforia when this object goes away.
    void OnDestroy()
    {
        if (VuforiaApplication.Instance != null)  // Vuforia is still there
        {
            VuforiaApplication.Instance.OnVuforiaInitialized -= OnVuforiaInitialized;  // do not call us any more
            VuforiaApplication.Instance.OnVuforiaStarted -= OnVuforiaStarted;  // do not call us any more
        }
        // the same for every card
        foreach (var t in rigOf.Keys) if (t != null) t.OnTargetStatusChanged -= OnTargetStatusChanged;
    }
}
