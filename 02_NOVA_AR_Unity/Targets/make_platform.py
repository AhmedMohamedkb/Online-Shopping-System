"""Draws the NOVA platform card: a two-tier round wooden display platform seen from straight above, on a wooden
plank floor. Used as the browse card (the products stand on it in AR).

Vuforia shrinks the picture to 320 pixels wide and tracks its sharp corners, so fine wood grain is useless:
here the grain is drawn as thick, high-contrast strokes, planks alternate light and dark, and there are big knots
and a "NOVA" mark off-centre so the round platform does not look the same when the card is turned.
Check the result with check_cards.py (aim for about as many corners as the pebble card).

Run:  python make_platform.py   ->  cards/platform.png  (1200 x 840)
"""
import math  # sine for the wavy grain
import random  # random grain, planks and knots
from pathlib import Path  # file paths

from PIL import Image, ImageDraw, ImageFilter, ImageFont  # Pillow: drawing pictures

W, H = 1200, 840  # card size in pixels
rnd = random.Random(11)  # random numbers that are the same every run
OUT = Path(__file__).with_name("cards")  # output folder
DARK = [(70, 40, 20), (92, 56, 30), (110, 70, 40)]  # dark wood colours


def mix(a, b, t):  # mixes two colors
    """Colour between a (t = 0) and b (t = 1)."""
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))  # red, green and blue one by one


def grain_strokes(d, box, horizontal, count, light_tone):  # draws the lines of the wood
    """Thick wavy grain strokes inside box (x0, y0, x1, y1), plus short dark flecks and small knots."""
    x0, y0, x1, y1 = box  # the four sides of the area
    for _ in range(count):  # grain strokes
        length = rnd.randint(60, 220)  # how long the line is
        width = rnd.randint(5, 14)  # how thick it is
        x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)  # start point
        pts, wob = [], rnd.uniform(0, 6.28)  # points of the stroke; random wave start
        for k in range(8):  # 8 points for each line
            t = k / 7 * length  # how far along the line
            off = 10 * math.sin(wob + k * 0.9)  # wavy side-to-side offset
            pts.append((x + t, y + off) if horizontal else (x + off, y + t))  # the next point
        c = rnd.choice(DARK) if rnd.random() < 0.75 else mix(light_tone, (255, 245, 225), 0.6)  # mostly dark, sometimes light
        d.line(pts, fill=c, width=width, joint="curve")  # draw the line
    for _ in range(count // 3):                                   # flecks
        x, y = rnd.uniform(x0, x1), rnd.uniform(y0, y1)  # a place in the area
        # the size of a dark spot
        a, b = (rnd.randint(12, 26), rnd.randint(4, 8)) if horizontal else (rnd.randint(4, 8), rnd.randint(12, 26))
        d.ellipse([x - a, y - b, x + a, y + b], fill=rnd.choice(DARK))  # draw it
    for _ in range(max(1, count // 40)):                          # knots: dark eye with a light ring
        x, y, r = rnd.uniform(x0, x1), rnd.uniform(y0, y1), rnd.randint(14, 26)  # the place and size of a knot
        d.ellipse([x - r * 1.6, y - r, x + r * 1.6, y + r], fill=mix(light_tone, (255, 240, 210), 0.5))  # its light ring
        d.ellipse([x - r, y - r * 0.6, x + r, y + r * 0.6], fill=(60, 34, 16))  # its dark middle


# ---- floor: planks of different tones running left-right ----
img = Image.new("RGB", (W, H))
d = ImageDraw.Draw(img)  # a tool to draw on it
y = 0  # start at the top
while y < H:  # row by row
    h = rnd.randint(95, 140)  # row height
    x = -rnd.randint(0, 300)  # start a little off the left edge so joints do not line up
    while x < W:  # plank by plank
        w = rnd.randint(280, 520)  # plank length
        tone = rnd.choice([(222, 182, 132), (196, 150, 100), (232, 198, 150), (180, 132, 86)])  # plank colour
        d.rectangle([x, y, x + w, y + h], fill=tone)  # one board
        grain_strokes(d, (x, y + 6, x + w - 60, y + h - 6), True, int(w * h / 1600), tone)  # its grain
        d.rectangle([x + w - 4, y, x + w + 4, y + h], fill=(50, 28, 12))   # butt joint
        x += w  # the next board begins here
    d.rectangle([0, y + h - 4, W, y + h + 4], fill=(50, 28, 12))             # seam
    y += h  # the next row begins here

# ---- platform: two round tiers, centre left of the card centre ----
cx, cy = 560, 430  # platform centre
shadow = Image.new("L", (W, H), 0)  # shadow under the platform
# the shadow under the platform
ImageDraw.Draw(shadow).ellipse([cx - 360 + 30, cy - 360 + 34, cx + 360 + 30, cy + 360 + 34], fill=190)
img = Image.composite(Image.new("RGB", (W, H), (40, 22, 10)), img, shadow.filter(ImageFilter.GaussianBlur(18)))  # darken the floor where the blurred shadow is

for radius, tone, count in [(360, (214, 170, 118), 340), (235, (236, 204, 156), 180)]:  # lower tier, then upper tier
    if radius == 235:  # the upper tier casts a shadow on the lower one
        s2 = Image.new("L", (W, H), 0)  # an empty shadow for this ring
        # draw the shadow
        ImageDraw.Draw(s2).ellipse([cx - radius + 20, cy - radius + 24, cx + radius + 20, cy + radius + 24], fill=170)
        # put it on the wood
        img = Image.composite(Image.new("RGB", (W, H), (88, 54, 28)), img, s2.filter(ImageFilter.GaussianBlur(12)))
    size = radius * 2  # the ring is this wide
    tile = Image.new("RGB", (size, size), tone)  # a square of wood
    grain_strokes(ImageDraw.Draw(tile), (-40, -120, size, size), False, count, tone)  # its grain (top to bottom)
    mask = Image.new("L", (size, size), 0)  # only a round part is used
    ImageDraw.Draw(mask).ellipse([0, 0, size - 1, size - 1], fill=255)  # a round mask
    img.paste(tile, (cx - radius, cy - radius), mask)  # paste the wood as a circle
    ImageDraw.Draw(img).ellipse([cx - radius, cy - radius, cx + radius, cy + radius], outline=(45, 25, 10), width=10)  # dark edge

d = ImageDraw.Draw(img)  # a tool to draw on it
# off-centre "NOVA" mark burned into the lower tier, on a light plate so it reads
font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 54)
# the small sign
d.rounded_rectangle([cx + 95, cy + 238, cx + 285, cy + 305], radius=12, fill=(240, 214, 170), outline=(45, 25, 10), width=5)
d.text((cx + 110, cy + 242), "NOVA", font=font, fill=(45, 25, 10))  # its text

d.rectangle([0, 0, W - 1, H - 1], outline=(30, 16, 6), width=14)  # dark border
OUT.mkdir(exist_ok=True)  # make the folder if it is missing
img.save(OUT / "platform.png")  # save the picture
print("made", OUT / "platform.png")  # say where it is
