"""Draws one AR card per NOVA product, for Vuforia's Target Manager (upload each one as an Image target,
width 0.3, named after the product id: phone, laptop, ...).

Vuforia tracks a picture by its sharp corners, so every card is filled with its own random pattern of
high-contrast shapes (never repeating, different per product), with the product name and price on a label.

Run:  python make_cards.py      ->  cards/<id>.png  (1200 x 840, the same 10:7 shape as the 0.30 x 0.21 m card)
"""
import random  # random shapes
from pathlib import Path  # file paths

from PIL import Image, ImageDraw, ImageFont  # Pillow: drawing pictures

PRODUCTS = [  # id, name, price (EGP), card colours (dark, accent)
    ("phone", "Phone", 14999, ("#3b3f58", "#8a6bff")),
    ("laptop", "Laptop", 27999, ("#23232e", "#4bde9f")),
    ("mouse", "Mouse", 499, ("#1b1c28", "#ffb238")),
    ("watch", "Smart Watch", 3499, ("#4d2237", "#ff6fb5")),
    ("tv", "TV", 18999, ("#1c1b26", "#5ab0ff")),
    ("headphones", "Headphones", 2499, ("#2d2a45", "#a190ff")),
    ("charger", "Charger Head", 599, ("#2a2b38", "#ff7a59")),
    ("cable", "Charger Cable", 249, ("#3a1830", "#ff7fb8")),
]
W, H = 1200, 840  # card size in pixels
OUT = Path(__file__).with_name("cards")  # output folder
FONT = "C:/Windows/Fonts/arialbd.ttf"  # Arial Bold (Windows)


def card(pid, name, price, dark, accent, seed):
    """Draws and saves one card. seed: makes the random pattern the same every run."""
    rnd = random.Random(seed)  # its own random numbers
    img = Image.new("RGB", (W, H), "white")  # white picture
    d = ImageDraw.Draw(img)
    colours = [dark, accent, "#000000", "#ffffff", "#7a7a7a"]
    # Busy, non-repeating background: many shapes of random size, place and colour.
    for _ in range(1000):
        x, y, s = rnd.randrange(W), rnd.randrange(H), rnd.randrange(14, 48)  # place and size
        c = rnd.choice(colours)
        kind = rnd.random()  # which shape
        if kind < 0.3:  # circle
            d.ellipse([x, y, x + s, y + s], fill=c)
        elif kind < 0.6:  # triangle
            d.polygon([(x, y), (x + s, y + rnd.randrange(-s, s)), (x + rnd.randrange(-s, s), y + s)], fill=c)
        elif kind < 0.85:  # rectangle
            d.rectangle([x, y, x + s, y + s // 2], fill=c)
        else:  # line
            d.line([x, y, x + rnd.randrange(-120, 120), y + rnd.randrange(-120, 120)], fill=c, width=rnd.randrange(3, 9))
    # Label with the product, off-centre so the card is not symmetric.
    d.rounded_rectangle([60, 520, 820, 790], radius=28, fill=dark, outline=accent, width=10)
    d.text((95, 545), "NOVA", font=ImageFont.truetype(FONT, 48), fill=accent)
    d.text((95, 600), name, font=ImageFont.truetype(FONT, 92), fill="white")
    d.text((95, 712), f"EGP {price:,}", font=ImageFont.truetype(FONT, 58), fill=accent)
    d.rectangle([0, 0, W - 1, H - 1], outline="black", width=14)  # black border
    OUT.mkdir(exist_ok=True)
    img.save(OUT / f"{pid}.png")


if __name__ == "__main__":  # only when this file is run directly
    for i, (pid, name, price, (dark, accent)) in enumerate(PRODUCTS):
        card(pid, name, price, dark, accent, seed=1000 + i)  # a different pattern per product
        print("made", OUT / f"{pid}.png")
