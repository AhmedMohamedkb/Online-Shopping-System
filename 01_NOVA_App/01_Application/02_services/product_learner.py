"""Learns to recognize your own products from short videos of them (recorded by 03_tools/teach_products.py).

YOLO describes each small patch of the picture as a list of numbers. The patches of a new picture are compared
with the patches seen in the videos: a product wins when many patches look like its videos and NOT like the
"nothing" videos. So your face, hands and room, which are in every video, cancel out.

Clips: 04_data/product_dataset/<product>/sample_NN.mp4, where "nothing" is the empty room and empty hands.
The patches read from the videos are kept in 04_data/product_patches_cache.npz, only to start faster.
"""
import cv2  # OpenCV: runs YOLO and reads videos
import numpy as np  # math on arrays

from paths import DATA, YOLO_MODEL  # the data folder and the YOLO model

DATASET = DATA / "product_dataset"  # folder of product videos
SOURCE = DATASET / "camera.txt"  # "phone" or "laptop": the camera the clips were recorded with


def taught_with():
    """The camera the products were taught with: "phone", "laptop" or None (not known)."""
    try:
        return SOURCE.read_text(encoding="utf-8").strip() or None
    except OSError:  # no file
        return None
CACHE = DATA / "product_patches_cache.npz"  # saved patches, so videos are not read again
PRODUCTS = ["phone", "laptop", "mouse", "watch", "tv", "headphones", "charger", "cable",  # the 9 store products
            "tablet"]
NOTHING = "nothing"  # name of the "no product" clips
GUIDE = 0.9  # the product goes in a square this much of the picture's height, in the middle  # the product goes in a middle square this much of the picture's height
LAYERS = ["output0", "/model.6/cv2/act/Mul_output_0", "/model.9/cv2/act/Mul_output_0"]  # outputs of the ONNX file  # YOLO outputs we read: the boxes and two inner layers
CELLS = 20                 # the picture is 20 x 20 patches ...
TOP, LEFT = 1, 2           # ... without this many at the edges
EVERY = 4                  # use every 4th picture of a clip, also mirrored
PATCHES, PATCHES_NOTHING = 3500, 8000  # patches kept from each clip
UNUSUAL = 0.6              # of a product's patches, keep this share: the ones least like "nothing"
BEST = 12                  # a product is judged by its 12 best patches
ENOUGH = 0.075             # below this it is "nothing"


def load_net():
    """Loads the YOLO model with OpenCV."""
    if not YOLO_MODEL.exists():
        raise FileNotFoundError(f"The model file {YOLO_MODEL.name} is missing from 04_data/models.")
    return cv2.dnn.readNetFromONNX(str(YOLO_MODEL))


def guide(frame):
    """The guide square in a picture: (left, top, size) in pixels."""
    h, w = frame.shape[:2]
    size = round(h * GUIDE)
    return (w - size) // 2, (h - size) // 2, size  # centred


def look(net, frame):
    """The guide square -> (YOLO's raw output, one description per patch)."""
    x, y, s = guide(frame)
    net.setInput(cv2.dnn.blobFromImage(cv2.resize(frame[y:y + s, x:x + s], (640, 640)), 1 / 255, swapRB=True))  # cut the square, resize to 640, scale to 0..1, BGR->RGB
    out, a, b = net.forward(LAYERS)  # run YOLO and read the three outputs
    a = a[0].reshape(256, CELLS, 2, CELLS, 2).mean((2, 4))  # 40 x 40 patches -> 20 x 20 (average of each 2 x 2)
    parts = [m / (np.linalg.norm(m, axis=0) + 1e-6) for m in (a, b[0])]  # make each patch description 1 long
    cells = np.concatenate(parts).transpose(1, 2, 0)[TOP:CELLS - TOP, LEFT:CELLS - LEFT]  # join both layers, drop the edges
    return out, cells.reshape(-1, cells.shape[2]).astype(np.float32)  # one row per patch


def clips(name):
    """The video files of one product, sorted by name."""
    return sorted((DATASET / name).glob("sample_*.mp4"))


def pictures(video, every=EVERY):
    """Every `every`-th picture of a video."""
    cap, i = cv2.VideoCapture(str(video)), 0
    while True:
        ok, frame = cap.read()
        if not ok:  # end of the video
            break
        if i % every == 0:
            yield frame
        i += 1
    cap.release()


def clip_patches(net, video, keep):
    """A random choice of `keep` patches from a clip (pictures and their mirror images)."""
    cells = [look(net, f)[1] for p in pictures(video) for f in (p, cv2.flip(p, 1))]
    if not cells:  # empty video
        return np.zeros((0, 0), np.float16)
    cells = np.concatenate(cells)
    pick = np.random.default_rng(0).choice(len(cells), min(keep, len(cells)), replace=False)  # same choice every time
    return cells[pick].astype(np.float16)  # float16 keeps the cache small


def load(net):
    """{product: [patches of clip 1, patches of clip 2, ...]} for everything taught so far."""
    try:
        with np.load(CACHE) as f:
            cache = dict(f)
    except Exception:  # missing or damaged: rebuild it from the videos
        cache = {}
    before, data, used = set(cache), {}, {}  # cache keys before; result; cache entries still in use
    for name in [NOTHING, *PRODUCTS]:
        for video in clips(name):
            stat = video.stat()
            key = f"{name}|{video.stem}|{stat.st_mtime_ns}|{stat.st_size}"  # changes if the video changes
            if key not in cache:  # new or changed: read it
                print(f"[products] learning {name}/{video.name}")
                cache[key] = clip_patches(net, video, PATCHES_NOTHING if name == NOTHING else PATCHES)
            if len(cache[key]):
                used[key] = cache[key]
                data.setdefault(name, []).append(cache[key])
    if used and set(used) != before:  # something changed: save the cache
        np.savez(CACHE, **used)
    return data


class Classifier:
    """Compares a picture's patches with each product's patches."""

    def __init__(self, data):
        """data: {product: [patches, ...]}"""
        self.names = [n for n in data if n != NOTHING]  # the taught products
        nothing = np.concatenate(data[NOTHING]).astype(np.float32).T  # all "nothing" patches
        self._banks = [nothing]  # first bank: nothing; then one per product
        for name in self.names:
            cells = np.concatenate(data[name]).astype(np.float32)
            order = np.argsort((cells @ nothing).max(1))  # sort by how much each patch looks like "nothing"
            self._banks.append(cells[order[:round(len(cells) * UNUSUAL)]].T)  # keep the least "nothing"-like ones

    def scores(self, cells):
        """How well each product matches one picture, and where: (one number per product, one per product and patch)."""
        like = np.array([(cells @ bank).max(1) for bank in self._banks])  # best similarity of each patch with each bank
        gain = np.clip(like[1:] - like[0], 0, None)  # looks like the product and not like "nothing"
        return np.sort(gain, 1)[:, -BEST:].mean(1), gain  # average of the best patches per product

    def predict(self, cells):
        """The product in one picture, or "nothing"."""
        top, _ = self.scores(cells)
        return self.names[int(top.argmax())] if top.max() >= ENOUGH else NOTHING


class Tracker:
    """Follows the product from picture to picture, so one blurred or hidden view does not lose it."""

    BLEND = 0.25        # how much a new picture counts against the ones before
    FOUND, GONE = 0.08, 0.05  # it appears above the first and disappears below the second
    LEAD = 0.02         # it must beat the next best product by this much
    PATIENCE = 4        # pictures below GONE before it is dropped

    def __init__(self, model):
        self._model, self._average, self._now, self._weak = model, None, None, 0  # classifier; smoothed scores; product shown; weak pictures in a row

    def update(self, cells):
        """(product or None, how sure 0..1, box in the guide square 0..1) after one more picture."""
        top, gain = self._model.scores(cells)
        first = self._average is None
        self._average = top if first else self._average + self.BLEND * (top - self._average)  # smooth the scores
        e = self._average
        order = np.argsort(e)  # products from worst to best
        best, lead = int(order[-1]), e[order[-1]] - (e[order[-2]] if len(e) > 1 else 0)  # best product and its lead over the second
        if self._now is None:  # nothing shown yet
            if e[best] >= self.FOUND and lead >= self.LEAD and not first:
                self._now, self._weak = best, 0
        else:
            if best != self._now and e[best] >= self.FOUND and e[best] - e[self._now] >= self.LEAD * 1.5:  # clearly another product
                self._now, self._weak = best, 0
            self._weak = self._weak + 1 if e[self._now] < self.GONE else 0  # count weak pictures
            if self._weak > self.PATIENCE:  # gone for long enough
                self._now = None
        if self._now is None:
            return None, 0.0, None
        p = np.exp((e - e.max()) / 0.025)  # softmax: turn scores into shares
        grid = gain[self._now].reshape(CELLS - 2 * TOP, CELLS - 2 * LEFT)  # where in the picture the product matched
        rows, cols = np.where(grid >= max(grid.max() * 0.7, 0.03))  # the strongest patches
        box = (0.15, 0.15, 0.85, 0.85) if not len(rows) else \
            ((cols.min() + LEFT) / CELLS, (rows.min() + TOP) / CELLS, (cols.max() + 1 + LEFT) / CELLS, (rows.max() + 1 + TOP) / CELLS)  # box around them
        return self._model.names[self._now], float(p[self._now] / p.sum()), box


def train(net):
    """A classifier for what has been taught, or None. It needs "nothing" and at least one product."""
    data = load(net)
    return Classifier(data) if NOTHING in data and len(data) > 1 else None


def evaluate(net):
    """Learns from all clips but one and tests on that one, for every clip. Returns (right, total) clips."""
    data, right, total = load(net), 0, 0
    for name, runs in data.items():
        for i, video in enumerate(clips(name)[:len(runs)]):
            rest = {n: [r for j, r in enumerate(rs) if (n, j) != (name, i)] for n, rs in data.items()}  # all clips except this one
            if not all(rest.values()) or len(rest) < 2:
                continue  # its only clip: nothing to learn it from
            model, got = Classifier(rest), []
            for picture in pictures(video, 5):  # test every 5th picture
                got.append(model.predict(look(net, picture)[1]))
            best = max(set(got), key=got.count)  # the most common answer
            right, total = right + (best == name), total + 1
            print(f"  {'OK ' if best == name else 'BAD'} {name:11s} clip {i + 1}: {got.count(name)}/{len(got)} pictures right"
                  + ("" if best == name else f", taken for {best}"), flush=True)
    if total:
        print(f"Products recognized: {right}/{total} clips = {100 * right / total:.0f}%")
    return right, total
