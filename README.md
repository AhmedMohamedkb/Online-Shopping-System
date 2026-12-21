# NOVA · Smart Electronics Store

A desktop web store you control with **hand gestures in front of a webcam**: no mouse, no touch.
HCI course project (CS484, Fall 2026), plus an AR viewer built in Unity.

![NOVA home page](03_Documentation/05_App_Design_Screens/06_Home_Evening.png)

## Folders

```
01_NOVA_App/                      the gesture-controlled web store
├─ 1_START_NOVA.bat               start the store (http://localhost:8000)
├─ 2_START_NOVA_PHONE.bat         start it with the phone (IP Webcam) as the face camera
├─ 3_RECORD_GESTURES.bat          record + train/test the hand-gesture dataset (Lab 5)
├─ 4_TEACH_PRODUCTS.bat           teach NOVA your own products
├─ 5_TEST_CONTROL_OBJECT.bat      learn + test the color of the control object
├─ 6_ANOVA_RESULTS.bat            ANOVA of the comparison test
└─ 01_Application/
   ├─ 01_interface/               the web store (HTML, CSS, JavaScript, SVG icons)
   ├─ 02_services/                the Python services (hub, gestures, Bluetooth, face, YOLO, context ...)
   ├─ 03_tools/                   recording, teaching and results tools
   ├─ 04_data/models/             MediaPipe and YOLO model files
   ├─ 05_python-env/              Python 3.10 with every library (built on your PC, not on GitHub)
   ├─ requirements.txt
   └─ requirements-face.txt
02_NOVA_AR_Unity/                 Unity 6000.5.2f1 + Vuforia AR viewer (Labs 9 and 10)
├─ START_AR.bat                   open the project in Unity
├─ Assets/NOVA/                   scripts, shader, material
├─ Assets/StreamingAssets/Vuforia/  the NOVA target database
└─ Targets/                       the cards to show the camera and the scripts that draw them
03_Documentation/                 everything written for the course
├─ 01_Requirements/
├─ 02_Survey_and_Critique/
├─ 03_PACT_Analysis_and_User_Scenario/
├─ 04_Application_Design_and_HCI_Principles/
├─ 05_App_Design_Screens/         24 screens of the app, named by page (01_Welcome … 24_My_Orders)
├─ 06_Project_Report/             the project report (.docx + .pdf)
├─ 07_Experiments/                experiment with 5 users and its ANOVA results
├─ 08_Heuristic_Evaluation/
├─ 09_Final_Paper/                the final paper (IEEE format, LaTeX files for Overleaf)
└─ 10_Presentation/               the presentation slides (.pptx: download to view, GitHub cannot preview it)
```

## Setup (Windows 10/11)

The store needs Python 3.10 with the libraries in `requirements.txt`, in their own folder
`01_NOVA_App/01_Application/05_python-env/`, which every `.bat` file uses by itself.
It is not on GitHub (too big), so build it once on each computer in **Anaconda Prompt**, from the `01_NOVA_App` folder:

```
conda create -p 01_Application\05_python-env python=3.10 -y
01_Application\05_python-env\python.exe -m pip install -r 01_Application\requirements.txt
01_Application\05_python-env\python.exe -m pip install --no-deps -r 01_Application\requirements-face.txt
```

(`--no-deps` because face-recognition asks for `dlib`, which needs a C++ build; `dlib-bin` is the same library prebuilt.)

## Products, orders and the smart camera

- **Products need no code.** Each one is a folder in `01_interface/catalog/` with `product.json` and, if you have them,
  `model.glb` (its 3D model) and `photo.jpg`. Add and change them with the mouse at **http://localhost:8000/admin.html**.
  A product without a `.glb` gets a simple model of its kind. Compressed (Draco) files cannot be read.
- **Home** has sections and pages of 9 products. Stock and demo orders are kept in `04_data/store.db` (SQLite, not on GitHub).
- **The camera page knows 14 kinds of devices without being taught.** YOLO finds the held device and follows it with a box; CLIP (`04_data/models/clip_vision.onnx`) compares
  the picture with words (`kinds.npz`). It answers once, when one kind has been clearly ahead for a moment, and otherwise
  asks to move the device closer or turn it. To add a new kind, see `03_tools/make_kinds.py`.
- **Try it on**: watches on the wrist, headphones on the head, and phones, tablets, mice, speakers, controllers, cameras,
  chargers and power banks in the palm at their real size (`cm` in `product.json`). `"wear": false` hides the button.
- **What caught your eye** (heatmap): only the eyes count, never the hand. After signing in, the eyes follow a dot for
  about 12 seconds; then NOVA knows where they look on Home. A fist skips it, and *History > Stop noticing where I look* turns it off and forgets it.
- **New accounts**: *Make a new account*, choose your phone in the Bluetooth list and type a name.
- The 3D models are free models from Sketchfab (CC BY 4.0); their makers are listed in `01_interface/catalog/CREDITS.md`.

## Run the store

Double-click **`01_NOVA_App/1_START_NOVA.bat`**. It starts the hub and all services and opens http://localhost:8000.
Close the window to stop everything.

- `1_START_NOVA.bat --preview` shows the camera with the hand skeleton (nothing is recorded).
- `1_START_NOVA.bat --camera 1` uses another camera.
- No phone? Point at *Continue as a guest* and pinch.
- The mouse and the keyboard are switched off: only the hand, the control object and the camera work. The keys C, N, F
  and X are for the person running a user test.

Session flow: choose **girl, boy or neutral**, then **With my phone** or **With my face**. With the phone, open its
Bluetooth settings so it is visible, point at it in the list and pinch. It is saved to `04_data/users.json`, and next
time it signs you in by itself. Then hold an open palm to enter the store.

### Gestures

| Gesture | How it is recognized | Action |
|---|---|---|
| Open palm + swipe left/right/up/down | MediaPipe hand shape + DollarPy (line) | Move focus |
| Open palm + circle | DollarPy (circle) | Go to Home |
| Point | MediaPipe hand shape | Highlight the item under your fingertip |
| Pinch (thumb + index) | Distance between landmarks 4 and 8 | Select / confirm |
| Closed fist (hold) | MediaPipe hand shape | Back / cancel |

Only a pinch ever confirms. Highlighting, camera detection, gaze and expressions never select or buy anything.

### Optional tools (close NOVA first: only one program can use the camera)

- **`3_RECORD_GESTURES.bat`**: press 1–9 to choose a gesture, hold an open palm until **RECORDING** shows, make the move.
  5 clips per gesture, **U** undo, **Q** quit; then it trains and tests. `--evaluate` only tests.
  Clips go to `04_data/gesture_dataset/`.
- **`4_TEACH_PRODUCTS.bat`** (the older method, kept for the measurements in the paper; the store no longer needs it): two short videos of each product (and two of "nothing"), saved in `04_data/product_dataset/`.
- **`5_TEST_CONTROL_OBJECT.bat`**: learns the color of a held object that then works like a joystick (up = next,
  down = previous, right = select, left = back). Delete `04_data/control_object.npz` to switch it off.
- **`2_START_NOVA_PHONE.bat`**: uses an Android phone running **IP Webcam** as the face camera (same Wi-Fi, phone on a
  stand next to the screen at eye level). Type the address it shows, for example `192.168.1.5:8080`.

### Features

- **Try it on (AR):** on a product page, pinch **Try it on**. A watch sits on your wrist, headphones on your head and a phone in your palm.
- **Face ID and expressions:** after a phone sign-in, pinch **Save my face for next time** on *Session ready*.
  Only 128 numbers are saved in `04_data/faces.json`, never a picture. A smile lights up **Add to cart**, a frown offers other products.
  A face at the top shows your expression on Home and product pages. When you leave a product, Home says whether you
  seemed to like it, and **Undo** takes it back.
- **Gaze heatmap:** follow a dot for about 12 seconds, then the products you look at move up on Home.
  *History > What caught your eye* shows the heatmap.
- **Comparison test + ANOVA:** key **C** compares the hand with the control object. Then run **`6_ANOVA_RESULTS.bat`**.
  Press **C**, type the participant number and press Enter; **N** starts a task, **F** marks it failed. The participant
  rates each technique with the hand. Results: `03_Documentation/07_Experiments/`.
- **9-task user experiment:** key **X** on the store page. See `03_Documentation/07_Experiments/`.
  Results go to `04_data/experiments/results.csv`.

## Where each rubric item lives

| Rubric item | Code (in `01_NOVA_App/01_Application/`) | State |
|---|---|---|
| Figma interface | `01_interface/` (`simple.js`, `simple.css`, products in `data.js`; detailed screens in `app.js`) | Done |
| Skeleton tracking (MediaPipe) + movement (DollarPy) | `02_services/gesture_service.py`, `gestures.py`, `03_tools/record_dataset.py` | Done |
| Bluetooth user ID and discovery | `02_services/bluetooth_service.py` | Done |
| Socket programming | `02_services/hub.py` (TCP + WebSocket server), `bus.py` (TCP client) | Done |
| YOLO object detection and tracking | `02_services/object_finder.py` (YOLOv8s, Open Images V7) | Done |
| $1 recognition for objects | `02_services/object_finder.py` (`ObjectMoves`) | Live check |
| 3D products and styles | `01_interface/nova3d.js`, `features.js`, `themes.css` | Done |
| User ID by face (Lab 6) | `02_services/face_watcher.py` (face_recognition) | Live check |
| Facial expression + adaptive interface | `face_watcher.py` (Face Landmarker blendshapes) | Live check |
| Gaze heatmap + adaptive interface (Lab 7) | `02_services/gaze.py`, `01_interface/features.js` | Live check |
| Display AR object | `02_services/tryon.py`, `01_interface/nova3d.js` | Live check |
| CRUD / load content by context | `02_services/context_service.py` | Live check |
| Experiments with 5 users | `01_interface/compare.js`, `experiment.js`, `02_services/experiment_logger.py` | Done: 5 people, 30 tasks (`03_Documentation/07_Experiments/`) |
| Results with ANOVA | `03_tools/anova_results.py` | Done |
| Heuristic evaluation | `03_Documentation/08_Heuristic_Evaluation/` | Done |

"Live check" means built and tested by program, but a person still has to try it with a real camera.

## How the parts connect

```
gesture_service ─┐
bluetooth_service ├─ TCP 5050 ──> hub.py <── WebSocket 8765 ──> browser (page served on HTTP 8000)
context_service ─┘
```

Every message is one JSON object with a `type`; the hub forwards it to all the other parts.
`gesture_service.py` is the only program that opens the laptop webcam. To add a service:

```python
from bus import BusClient
bus = BusClient("my_service", on_message=lambda m: print(m))  # receives every hub message
bus.start()
bus.send({"type": "my_type", "content": "..."})               # forwarded to everyone else
```

| type | sent by | fields |
|---|---|---|
| `hello` | any service, first message | `name` |
| `camera` | gesture | `state`: on / off / error, `message` |
| `hand` | gesture | `state`: tracked / none |
| `frame` | gesture (15–30 a second) | `pose`, `steady`, `cursor` [x, y], `landmarks` (21 × [x, y]) |
| `gesture` | gesture | `name`: pinch, fist, swipe_left/right/up/down, circle, unrecognized; `score` |
| `scan` | gesture, product camera open | `boxes` [{label, cat, score, box}], `cat`, `image` or `error` |
| `object_gesture` | gesture, product camera open | `name`, `cat`, `score` |
| `tryon` | gesture, "Try it on" open | `image`, `pose` {watch, phone: {x, y, size, R}} |
| `face`, `face_id`, `face_camera` | face watcher | `mood`; `state` + `name` / `message`; `state` |
| `gaze`, `gaze_calibrated` | face watcher | `x`, `y`; `ok`, `error` |
| `control`, `control_move` | gesture | `on`; `name`: up / down / left / right |
| `bt_scan`, `user` | bluetooth | `devices`, `registered`; `state`, `userId`, `name`, `device` |
| `activity` | interface | `what`: viewed / bought / liked / disliked / looked / forget / forget_all / style |
| `context` | context | `greeting`, `order`, `reasons`, `pairs`, `history` |
| `exp_*`, `cmp_*`, `exp_saved` | interface / experiment logger | participant, task and result fields |
| `command` | interface | `cmd`: camera_start/stop, scan_start/stop, bt_scan, bt_choose, bt_auto, tryon_start/stop, face_mode, gaze_start, gaze_point, gaze_fit, face_enroll |

## Tests

Run from `01_NOVA_App`. Each one prints "... self-test passed" (no camera needed).

```
01_Application\05_python-env\python.exe 01_Application\02_services\gestures.py
01_Application\05_python-env\python.exe 01_Application\02_services\context_service.py --test
01_Application\05_python-env\python.exe 01_Application\02_services\face_watcher.py
01_Application\05_python-env\python.exe 01_Application\02_services\object_finder.py
01_Application\05_python-env\python.exe 01_Application\02_services\gaze.py
01_Application\05_python-env\python.exe 01_Application\02_services\tryon.py
01_Application\05_python-env\python.exe 01_Application\02_services\experiment_logger.py --test
```

## NOVA AR viewer (Unity + Vuforia)

Point the webcam at a NOVA card and the 3D product stands on it with a price tag that turns to face you.
Product cards (`Targets/cards/phone.png`, `laptop.png`, ...) always show their product; the **platform** card is the
browse card (left / right arrows change the product). Drag with the mouse to turn a product, **R** resets.

**Section cards** (`section-audio.png`, `section-phones.png`, ...) show the products of one section; the arrows change the
product on the card you looked at last. The products come from the store's folder (`01_interface/catalog/`), with their
`model.glb` if they have one, so a product added on the admin page is in the viewer the next time you press Play. Before
building an app, use the menu *NOVA > Copy the products for a build*.

1. **Once per computer / Vuforia account:**
   - Get a Basic license key at https://developer.vuforia.com and paste it in `02_NOVA_AR_Unity/vuforia_license.txt`.
     The editor copies it into `Assets/Resources/VuforiaConfiguration.asset` (menu *NOVA > Copy license key*).
   - In Unity: *Help > Vuforia Engine > Show Developer Agreement > Accept*.
   - The target database (`Assets/StreamingAssets/Vuforia/NOVA.xml` + `.dat`) is already made. To rebuild it, add
     every picture in `Targets/cards/` in the Target Manager, named after its file, and download it for Unity.
   - A new card needs no upload: put its picture, named after the product id (for example `tablet.png`), in
     `Assets/StreamingAssets/Cards/`. The viewer makes a target from it when it starts.
2. Double-click **`02_NOVA_AR_Unity/START_AR.bat`**, or add the folder in Unity Hub (Unity 6000.5.2f1).
   The scene `Assets/Scenes/NovaAR.unity` is built the first time (menu *NOVA > Rebuild AR scene*).
3. Press **Play** and show a card to the webcam, 30–40 cm away, flat and well lit.

Without a key the viewer runs in Preview mode (a virtual card, no camera). Products, prices and specs are in
`Assets/NOVA/Scripts/NovaProducts.cs`; the cards are drawn by `Targets/make_cards.py` and `Targets/make_platform.py`.

## Privacy

Face pictures are never saved, only a 128-number description in `04_data/faces.json`. That file, the registered
phones (`users.json`), the shopping history (`context.json`) and experiment results stay on the laptop and are kept
out of git by `.gitignore`. Never commit them. Empty `vuforia_license.txt` and the key in
`VuforiaConfiguration.asset` before making the repository public.
