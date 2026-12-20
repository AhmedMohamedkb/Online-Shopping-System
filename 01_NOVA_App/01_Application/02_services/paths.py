"""All the folders and files the app uses. Every service and tool takes its paths from here.

01_Application/
  01_interface/              the web store (HTML, CSS, JS, icons)
  01_interface/catalog/      the products: one folder each, read by the page and the services
  02_services/               the Python parts that talk through the hub
  03_tools/                  helper programs (record gestures, teach products, results)
  04_data/models/            the MediaPipe, CLIP and YOLO model files
  04_data/faces.json         saved face descriptions for Face ID (no pictures)
  04_data/gesture_dataset/   your recorded gesture videos
  04_data/users.json         phones registered over Bluetooth
  05_python-env/             Python 3.10 with all the libraries
"""
from pathlib import Path  # Path makes it easy to join folder and file names

APP = Path(__file__).resolve().parent.parent  # the 01_Application folder (two levels up from this file)
INTERFACE = APP / "01_interface"  # folder of the web page
SERVICES = APP / "02_services"  # folder of the Python services
DATA = APP / "04_data"  # folder for saved data and models
HAND_MODEL = DATA / "models" / "hand_landmarker.task"  # MediaPipe model that finds the 21 hand points
YOLO_MODEL = DATA / "models" / "yolov8s-oiv7.onnx"  # YOLO model that finds products in the camera picture
FACE_MODEL = DATA / "models" / "face_landmarker.task"  # MediaPipe model that finds the 478 face points
FACES_FILE = DATA / "faces.json"  # saved face descriptions for Face ID
GESTURE_DATASET = DATA / "gesture_dataset"  # folder of recorded gesture videos
USERS_FILE = DATA / "users.json"  # phones registered over Bluetooth
CLIP_MODEL = DATA / "models" / "clip_vision.onnx"  # CLIP's picture half: what kind of device is held up (smart_finder.py)
KINDS_FILE = DATA / "models" / "kinds.npz"  # the kinds of devices as numbers, made by 03_tools/make_kinds.py
CATALOG = INTERFACE / "catalog"  # the store: kinds.json, and one folder per product (product.json, model.glb, photo)
STORE_DB = DATA / "store.db"  # stock and orders (SQLite)
