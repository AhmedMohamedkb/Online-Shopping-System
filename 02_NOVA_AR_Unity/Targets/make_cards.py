"""Draws one AR card per NOVA product, for Vuforia's Target Manager (upload each one as an Image target,
width 0.3, named after the product id: phone, laptop, ...).

Vuforia tracks a picture by its sharp corners, so every card is filled with its own random pattern of
high-contrast shapes (never repeating, different per product), with the product name on a label.

Run:  python make_cards.py      ->  cards/<id>.png  (1200 x 840, the same 10:7 shape as the 0.30 x 0.21 m card)
"""
import random  # random shapes
import shutil  # copies the section cards to the app
from pathlib import Path  # file paths

from PIL import Image, ImageDraw, ImageFont  # Pillow: drawing pictures

PRODUCTS = [  # id, name, card colours (dark, accent). No price: the AR tag shows the one in the store today
    ("phone", "Phone", ("#3b3f58", "#8a6bff")),  # id, name, and two colors
    ("laptop", "Laptop", ("#23232e", "#4bde9f")),  # the laptop card
    ("mouse", "Mouse", ("#1b1c28", "#ffb238")),  # the mouse card
    ("watch", "Smart Watch", ("#4d2237", "#ff6fb5")),  # the watch card
    ("tv", "TV", ("#1c1b26", "#5ab0ff")),  # the TV card
    ("headphones", "Headphones", ("#2d2a45", "#a190ff")),  # the headphones card
    ("charger", "Charger Head", ("#2a2b38", "#ff7a59")),  # the charger card
    ("cable", "Charger Cable", ("#3a1830", "#ff7fb8")),  # the cable card
    ("tablet", "Tablet", ("#20304d", "#5ec8ff")),  # not in the Vuforia database: the app reads this card from its Cards folder
]
# A card for every section of the store: the arrow keys change the product on it, so it also shows products added later.
SECTIONS = {"Phones": ("#3b3f58", "#8a6bff"), "Computers": ("#23232e", "#4bde9f"), "Audio": ("#2d2a45", "#a190ff"), "Watches": ("#4d2237", "#ff6fb5"),
            # the other four sections
            "TV": ("#1c1b26", "#5ab0ff"), "Power": ("#2a2b38", "#ff7a59"), "Gaming": ("#1d3a2c", "#7be05c"), "Cameras": ("#3d2f12", "#ffc83d")}
W, H = 1200, 840  # card size in pixels
OUT = Path(__file__).with_name("cards")  # output folder
APP = Path(__file__).resolve().parent.parent / "Assets/StreamingAssets/Cards"  # the app makes targets from the cards in here
FONT = "C:/Windows/Fonts/arialbd.ttf"  # Arial Bold (Windows)


def card(pid, name, line, dark, accent, seed):  # draws one card
    """Draws and saves one card. line: the small text. seed: makes the random pattern the same every run."""
    rnd = random.Random(seed)  # its own random numbers
    img = Image.new("RGB", (W, H), "white")  # white picture
    d = ImageDraw.Draw(img)  # a tool to draw on it
    colours = [dark, accent, "#000000", "#ffffff", "#7a7a7a"]  # the colors of the shapes
    # Busy, non-repeating background: many shapes of random size, place and colour.
    for _ in range(1000):
        x, y, s = rnd.randrange(W), rnd.randrange(H), rnd.randrange(14, 48)  # place and size
        c = rnd.choice(colours)  # one of the colors
        kind = rnd.random()  # which shape
        if kind < 0.3:  # circle
            d.ellipse([x, y, x + s, y + s], fill=c)  # a circle
        elif kind < 0.6:  # triangle
            d.polygon([(x, y), (x + s, y + rnd.randrange(-s, s)), (x + rnd.randrange(-s, s), y + s)], fill=c)  # a triangle
        elif kind < 0.85:  # rectangle
            d.rectangle([x, y, x + s, y + s // 2], fill=c)  # a rectangle
        else:  # line
            # a line
            d.line([x, y, x + rnd.randrange(-120, 120), y + rnd.randrange(-120, 120)], fill=c, width=rnd.randrange(3, 9))
    # Label with the product, off-centre so the card is not symmetric.
    d.rounded_rectangle([60, 520, 820, 790], radius=28, fill=dark, outline=accent, width=10)
    d.text((95, 545), "NOVA", font=ImageFont.truetype(FONT, 48), fill=accent)  # the name of the store
    d.text((95, 600), name, font=ImageFont.truetype(FONT, 92), fill="white")  # the name of the product
    d.text((95, 712), line, font=ImageFont.truetype(FONT, 58), fill=accent)  # the small text
    d.rectangle([0, 0, W - 1, H - 1], outline="black", width=14)  # black border
    OUT.mkdir(exist_ok=True)  # make the folder if it is missing
    img.save(OUT / f"{pid}.png")  # save the card


if __name__ == "__main__":  # only when this file is run directly
    for i, (pid, name, (dark, accent)) in enumerate(PRODUCTS):  # one card for each product
        card(pid, name, "See it in 3D", dark, accent, seed=1000 + i)  # a different pattern per product
        if pid == "tablet":  # the app also needs this one
            APP.mkdir(parents=True, exist_ok=True)  # make the folder if it is missing
            shutil.copy(OUT / "tablet.png", APP / "tablet.png")  # copy it
        print("made", OUT / f"{pid}.png")  # say which one was made
    APP.mkdir(parents=True, exist_ok=True)  # make the folder if it is missing
    for i, (name, (dark, accent)) in enumerate(SECTIONS.items()):  # one card for each section
        pid = f"section-{name.lower()}"  # the id of the section
        card(pid, name, "Use the arrow keys", dark, accent, seed=2000 + i)  # draw it
        shutil.copy(OUT / f"{pid}.png", APP / f"{pid}.png")  # copy it into the app
        print("made", OUT / f"{pid}.png")  # say which one was made
