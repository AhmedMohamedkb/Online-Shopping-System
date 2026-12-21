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
public static class NovaSceneBuilder  // a tool for the Unity editor, not a part of the app
{
    const string ScenePath = "Assets/Scenes/NovaAR.unity";   // where the scene is saved
    const string MaterialPath = "Assets/NOVA/NovaProduct.mat"; // the material that uses the NOVA/Product shader

    static NovaSceneBuilder()  // runs when the editor loads
    {
        EditorApplication.delayCall += () =>  // wait until the editor has finished loading
        {
            CopyLicenseKey();                            // put the license key into Vuforia's settings
            if (!File.Exists(ScenePath)) Build();        // no scene yet: build it
            // the open scene was never saved
            else if (SceneManager.GetActiveScene().path != ScenePath && string.IsNullOrEmpty(SceneManager.GetActiveScene().path)
                     && !EditorApplication.isPlayingOrWillChangePlaymode)  // and nobody is playing
                EditorSceneManager.OpenScene(ScenePath); // an empty untitled scene is open: open ours instead
        };
    }

    // Vuforia starts before any scene script runs, with the key saved in its configuration asset; without one it
    // uses a trial key that cannot load target databases. So copy the key from vuforia_license.txt into it here.
    [MenuItem("NOVA/Copy license key from vuforia_license.txt")]
    public static void CopyLicenseKey()  // also in the NOVA menu
    {
        if (!File.Exists("vuforia_license.txt")) return;   // no key file
        string key = null;  // the key from the file
        foreach (var raw in File.ReadAllLines("vuforia_license.txt"))  // the first line that is not empty or a # comment
        {
            var line = raw.Trim();  // without spaces
            // not empty and not a comment: this is the key
            if (line.Length > 0 && !line.StartsWith("#")) { key = line; break; }
        }
        var cfg = VuforiaConfiguration.Instance;           // Vuforia's settings asset
        if (string.IsNullOrEmpty(key) || cfg == null || cfg.Vuforia.LicenseKey == key) return;  // nothing to change
        cfg.Vuforia.LicenseKey = key;  // save the key
        EditorUtility.SetDirty(cfg);                       // mark it changed
        AssetDatabase.SaveAssets();                        // and save it
        Debug.Log("NOVA AR: copied the Vuforia license key from vuforia_license.txt.");  // say what was done
    }

    // In the project the viewer reads the web store's catalog folder. A built app needs its own copy.
    [MenuItem("NOVA/Copy the products for a build")]
    public static void CopyProducts()  // also in the NOVA menu
    {
        // from the store to the app
        string from = NovaCatalog.Folder(), to = Path.Combine(Application.streamingAssetsPath, "Products");
        // there is nothing to copy
        if (Path.GetFullPath(from) == Path.GetFullPath(to)) { Debug.LogWarning("NOVA AR: the store's catalog folder was not found."); return; }
        FileUtil.DeleteFileOrDirectory(to);  // an older copy
        FileUtil.CopyFileOrDirectory(from, to);  // copy the whole folder
        AssetDatabase.Refresh();  // show the new files in Unity
        Debug.Log("NOVA AR: copied the products to " + to);  // say what was done
    }

    [MenuItem("NOVA/Rebuild AR scene")]  // the name in the menu
    public static void Build()  // makes the scene
    {
        if (EditorApplication.isPlayingOrWillChangePlaymode) return;  // never while playing
        Directory.CreateDirectory("Assets/Scenes");  // make the folder if it is missing

        var mat = AssetDatabase.LoadAssetAtPath<Material>(MaterialPath);  // the product material
        if (mat == null)  // missing: create it
        {
            mat = new Material(Shader.Find("NOVA/Product"));  // make it with our shader
            AssetDatabase.CreateAsset(mat, MaterialPath);  // save it as a file
        }

        var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);  // a new empty scene

        var camGo = new GameObject("ARCamera") { tag = "MainCamera" };  // the AR camera (Lab 10: Vuforia > AR Camera)
        var cam = camGo.AddComponent<Camera>();  // it can see
        cam.clearFlags = CameraClearFlags.SolidColor;  // without a sky
        cam.backgroundColor = Color.black;  // a black background
        cam.nearClipPlane = 0.05f;       // see things close to the camera
        cam.farClipPlane = 5000;  // see things far away too
        camGo.AddComponent<AudioListener>();  // it can hear
        camGo.AddComponent<VuforiaBehaviour>();  // makes it a Vuforia camera

        var light = new GameObject("Directional Light").AddComponent<Light>();  // a sun-like light
        light.type = LightType.Directional;  // the light comes from one side
        light.transform.rotation = Quaternion.Euler(50, -30, 0);  // from above and a little from the side

        var viewer = new GameObject("NOVA AR").AddComponent<NovaARViewer>();  // the NOVA script (NovaARViewer.cs)
        viewer.productMaterial = mat;  // what the products are drawn with

        EditorSceneManager.SaveScene(scene, ScenePath);  // save the scene
        EditorBuildSettings.scenes = new[] { new EditorBuildSettingsScene(ScenePath, true) };  // the only scene in a build
        AssetDatabase.SaveAssets();  // save everything
        Debug.Log("NOVA AR: built " + ScenePath + ". Press Play.");  // say what was done
    }
}
