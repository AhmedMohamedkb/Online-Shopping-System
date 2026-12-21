"""Rough check of how trackable each card is, before uploading it to Vuforia's Target Manager.

Vuforia shrinks a picture to 320 pixels wide and looks for sharp corners in it, so this does the same: it counts
corner features (FAST) on the 320-pixel version, and how evenly they spread over the card (9 x 6 grid).
The pebble card from Lab 10 (card_8q9pe.png) tracks well and is printed for comparison.

Run:  python check_cards.py
"""
from pathlib import Path  # file paths

import cv2  # OpenCV: reads pictures and finds corners
import numpy as np  # math on arrays

HERE = Path(__file__).parent  # the Targets folder


def score(path):  # measures one card
    """(number of corners, share of the 9 x 6 grid cells that have a corner) for one card picture."""
    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)  # read in grey
    h, w = img.shape  # the size of the picture
    small = cv2.resize(img, (320, round(320 * h / w)), interpolation=cv2.INTER_AREA)  # 320 pixels wide, like Vuforia
    pts = cv2.FastFeatureDetector_create(threshold=25).detect(small)  # find the corners
    cells = set((int(p.pt[0] * 9 / small.shape[1]), int(p.pt[1] * 6 / small.shape[0])) for p in pts)  # grid cells that have a corner
    return len(pts), len(cells) / 54  # 54 = 9 x 6 cells


if __name__ == "__main__":  # only when this file is run directly
    files = [HERE / "card_8q9pe.png"] + sorted((HERE / "cards").glob("*.png"))  # the Lab 10 card first, then ours
    for f in files:  # go through the cards
        n, spread = score(f)  # measure it
        print(f"{f.name:18} corners {n:5}   spread {spread:4.0%}")  # show the result
