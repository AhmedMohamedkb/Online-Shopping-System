// Builds Assets/Scenes/NovaAR.unity the first time the project is opened (menu: NOVA > Rebuild AR scene).
// It does the lab's steps in code: an AR Camera with Vuforia, a light, and the NOVA viewer, which loads
// the image targets when Vuforia starts.
using System.IO;                    // files and folders
using UnityEditor;                  // editor-only Unity functions
using UnityEditor.SceneManagement;  // creating and saving scenes
using UnityEngine;                  // Unity basics
using UnityEngine.SceneManagement;  // the open scene
using Vuforia;                      // Vuforia AR

[InitializeOnLoad]  // Unity runs the static constructor below every time the editor loads the scripts
public static class NovaSceneBuilder
{
    const string ScenePath = "Assets/Scenes/NovaAR.unity";   // where the scene is saved
    const string MaterialPath = "Assets/NOVA/NovaProduct.mat"; // the material that uses the NOVA/Product shader

    static NovaSceneBuilder()
    {
        EditorApplication.delayCall += () =>  // wait until the editor has finished loading
        {
            CopyLicenseKey();                            // put the license key into Vuforia's settings
            if (!File.Exists(ScenePath)) Build();        // no scene yet: build it
            else if (SceneManager.GetActiveScene().path != ScenePath && string.IsNullOrEmpty(SceneManager.GetActiveScene().path)
                     && !EditorApplication.isPlayingOrWillChangePlaymode)
                EditorSceneManager.OpenScene(ScenePath); // an empty untitled scene is open: open ours instead
        };
    }

    // Vuforia starts before any scene script runs, with the key saved in its configuration asset; without one it
    // uses a trial key that cannot load target databases. So copy the key from vuforia_license.txt into it here.
    [MenuItem("NOVA/Copy license key from vuforia_license.txt")]
    public static void CopyLicenseKey()
    {
        if (!File.Exists("vuforia_license.txt")) return;   // no key file
        string key = null;
        foreach (var raw in File.ReadAllLines("vuforia_license.txt"))  // the first line that is not empty or a # comment
        {
            var line = raw.Trim();
            if (line.Length > 0 && !line.StartsWith("#")) { key = line; break; }
        }
        var cfg = VuforiaConfiguration.Instance;           // Vuforia's settings asset
        if (string.IsNullOrEmpty(key) || cfg == null || cfg.Vuforia.LicenseKey == key) return;  // nothing to change
        cfg.Vuforia.LicenseKey = key;
        EditorUtility.SetDirty(cfg);                       // mark it changed
        AssetDatabase.SaveAssets();                        // and save it
        Debug.Log("NOVA AR: copied the Vuforia license key from vuforia_license.txt.");
    }

    // In the project the viewer reads the web store's catalog folder. A built app needs its own copy.
    [MenuItem("NOVA/Copy the products for a build")]
    public static void CopyProducts()
    {
        string from = NovaCatalog.Folder(), to = Path.Combine(Application.streamingAssetsPath, "Products");
        if (Path.GetFullPath(from) == Path.GetFullPath(to)) { Debug.LogWarning("NOVA AR: the store's catalog folder was not found."); return; }
        FileUtil.DeleteFileOrDirectory(to);  // an older copy
        FileUtil.CopyFileOrDirectory(from, to);
        AssetDatabase.Refresh();
        Debug.Log("NOVA AR: copied the products to " + to);
    }

    [MenuItem("NOVA/Rebuild AR scene")]
    public static void Build()
    {
        if (EditorApplication.isPlayingOrWillChangePlaymode) return;  // never while playing
        Directory.CreateDirectory("Assets/Scenes");

        var mat = AssetDatabase.LoadAssetAtPath<Material>(MaterialPath);  // the product material
        if (mat == null)  // missing: create it
        {
            mat = new Material(Shader.Find("NOVA/Product"));
            AssetDatabase.CreateAsset(mat, MaterialPath);
        }

        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);  // a new empty scene

        var camGo = new GameObject("ARCamera") { tag = "MainCamera" };  // the AR camera (Lab 10: Vuforia > AR Camera)
        var cam = camGo.AddComponent<Camera>();
        cam.clearFlags = CameraClearFlags.SolidColor;
        cam.backgroundColor = Color.black;
        cam.nearClipPlane = 0.05f;       // see things close to the camera
        cam.farClipPlane = 5000;
        camGo.AddComponent<AudioListener>();
        camGo.AddComponent<VuforiaBehaviour>();  // makes it a Vuforia camera

        var light = new GameObject("Directional Light").AddComponent<Light>();  // a sun-like light
        light.type = LightType.Directional;
        light.transform.rotation = Quaternion.Euler(50, -30, 0);

        var viewer = new GameObject("NOVA AR").AddComponent<NovaARViewer>();  // the NOVA script (NovaARViewer.cs)
        viewer.productMaterial = mat;

        EditorSceneManager.SaveScene(scene, ScenePath);
        EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };  // the only scene in a build
        AssetDatabase.SaveAssets();
        Debug.Log("NOVA AR: built " + ScenePath + ". Press Play.");
    }
}
