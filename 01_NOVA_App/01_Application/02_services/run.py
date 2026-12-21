"""Starts the whole NOVA system: the hub, every service, and the browser.

Usage: 1_START_NOVA.bat  (or: python 01_Application/02_services/run.py [--camera 0] [--preview] [--face-camera ADDRESS])
       2_START_NOVA_PHONE.bat asks for the phone's IP Webcam address and uses it for the face.   Ctrl+C stops everything
"""
import argparse  # reads the options typed after the command
import subprocess  # starts the other Python programs
import sys  # gives the path of the Python that runs this file
import time  # used to wait a little between steps
import webbrowser  # opens the store page in the browser
from pathlib import Path  # handles folder paths

SERVICES = Path(__file__).resolve().parent  # the 02_services folder, where all services live

parser = argparse.ArgumentParser(description="Start the NOVA system")  # create the option reader
parser.add_argument("--camera", default="0", help="camera index for the gesture service")  # which webcam to use
parser.add_argument("--preview", action="store_true", help="show the camera debug window")  # show the skeleton window
parser.add_argument("--product-camera", default="auto", help="camera for products: auto (phone through Iriun), a number, or none")  # camera for products
parser.add_argument("--face-camera", help="the phone's IP Webcam address (192.168.1.5:8080) for Face ID, expressions and gaze")  # phone camera for the face
args = parser.parse_args()  # read the options the user typed

commands = [  # the programs to start, one list per program
    ["hub.py"],  # the hub that passes messages between all parts
    ["gesture_service.py", "--camera", args.camera, "--product-camera", args.product_camera] + (["--preview"] if args.preview else [])  # the camera + hand service
    + (["--face-camera", args.face_camera] if args.face_camera else []),  # add the phone camera option only when given
    ["bluetooth_service.py"],  # finds phones for sign-in
    ["context_service.py"],  # decides what the store shows first
    ["experiment_logger.py"],  # saves the user-test results
]
procs = []  # the running programs
try:
    for cmd in commands:  # start every program
        procs.append(subprocess.Popen([sys.executable, *cmd], cwd=SERVICES))  # run it with this same Python, inside 02_services
        time.sleep(0.8 if cmd[0] == "hub.py" else 0)  # give the hub time to open its ports before the others connect
    time.sleep(1.5)  # let the services connect
    webbrowser.open("http://localhost:8000")  # open the store in the browser
    while all(p.poll() is None for p in procs):  # while every program is still running
        time.sleep(0.5)  # check again in half a second
    print("A service stopped; shutting down.")  # one program ended, so stop all of them
except KeyboardInterrupt:  # the user pressed Ctrl+C
    pass  # nothing to do here, the cleanup is below
finally:  # always runs at the end
    for p in procs:  # ask every program to stop
        p.terminate()  # tell this program to end
    for p in procs:  # wait until each one has stopped
        p.wait()  # wait until it has really ended
    subprocess.run([sys.executable, "camera.py", "--restore"], cwd=SERVICES)  # put the camera's own settings back
