"""The store's data: products, stock and orders.

Products are folders in 01_interface/catalog/, so a new one needs no code:
    catalog/<id>/product.json   name, brand, kind, price, texts, specs, stock at the start
    catalog/<id>/model.glb      its 3D model (optional; without it the store draws a simple model of that kind)
    catalog/<id>/photo.jpg      a photo (optional; helps the camera tell two products of one kind apart)
catalog/kinds.json lists the kinds of devices the camera knows and the sections of the store.

Stock and orders are in an SQLite database, 04_data/store.db, which stays on this computer.
The admin page (admin.html) and the store reach all this through the hub's web address /api/ (see handle()).

Self-test: python store.py
"""
import json  # product files
import re  # checks product ids
import shutil  # moves a removed product away
import sqlite3  # stock and orders
import time  # dates
from pathlib import Path  # file paths

from paths import CATALOG, DATA, STORE_DB  # folders

ID = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")  # what a product id may look like
SHAPES = ("phone", "tablet", "laptop", "mouse", "watch", "tv", "headphones", "charger", "cable", "speaker", "powerbank", "gamepad")  # kinds that nova3d.js can draw without a file
MODEL_MAX, PHOTO_MAX = 25_000_000, 8_000_000  # bytes


TABLES = """CREATE TABLE IF NOT EXISTS stock (product TEXT PRIMARY KEY, left INTEGER NOT NULL CHECK (left >= 0));
CREATE TABLE IF NOT EXISTS orders (number INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT NOT NULL, made TEXT NOT NULL, total INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS accounts (user TEXT PRIMARY KEY, gender TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS order_lines (number INTEGER NOT NULL REFERENCES orders, product TEXT NOT NULL, name TEXT NOT NULL, price INTEGER NOT NULL, quantity INTEGER NOT NULL);"""


class StoreError(ValueError):
    """Something the person can fix; its text is shown on the page."""


def clean(text, length):
    """Plain text that is safe to put in the page."""
    return re.sub(r'[<>"`\\\x00-\x1f]', "", str(text or "")).strip()[:length]


class Store:
    def __init__(self, catalog=CATALOG, db=STORE_DB, bin=DATA / "removed_products"):
        self.catalog, self.db, self.bin = Path(catalog), Path(db), Path(bin)

    def _open(self):
        """A connection that saves at the end of a with-block, or undoes everything after an error."""
        c = sqlite3.connect(self.db, timeout=5, factory=_Connection)
        c.row_factory = sqlite3.Row
        c.executescript(TABLES)  # nothing happens when they are there; a deleted file is made again
        return c

    # ---------- products ----------
    def kinds(self):
        return json.loads((self.catalog / "kinds.json").read_text(encoding="utf-8"))

    def products(self):
        """Every product, in the order of the store, with the stock that is left."""
        with self._open() as c:
            left = {r["product"]: r["left"] for r in c.execute("SELECT * FROM stock")}
        found = []
        for f in self.catalog.glob("*/product.json"):
            try:
                p = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                print(f"[store] {f.parent.name}/product.json is not valid and was skipped")
                continue
            folder = f.parent
            p["id"] = folder.name
            p["stock"] = left.get(folder.name, int(p.get("stock", 10)))
            p["glb"] = int((folder / "model.glb").stat().st_mtime) if (folder / "model.glb").exists() else 0  # its time, so the page sees a new file
            p["photo"] = int((folder / "photo.jpg").stat().st_mtime) if (folder / "photo.jpg").exists() else 0
            found.append(p)
        return sorted(found, key=lambda p: (p.get("place", 999), p["id"]))

    def _folder(self, pid):
        if not ID.fullmatch(str(pid)):
            raise StoreError("The id may only have small English letters, numbers and dashes.")
        return self.catalog / pid

    def save(self, data):
        """Adds a product or changes it. Returns its id."""
        pid = data.get("id") or re.sub(r"[^a-z0-9]+", "-", f"{data.get('brand', '')} {data.get('name', '')}".lower()).strip("-")[:40]
        folder = self._folder(pid)
        kinds = [k["id"] for k in self.kinds()["kinds"]]
        name = clean(data.get("name"), 40)
        if not name:
            raise StoreError("The product needs a name.")
        if data.get("kind") not in kinds:
            raise StoreError("Choose what kind of device it is.")
        try:
            price, stock = int(data.get("price")), int(data.get("stock"))
        except (TypeError, ValueError):
            raise StoreError("Price and stock must be whole numbers.") from None
        if not 1 <= price <= 10_000_000 or not 0 <= stock <= 100_000:
            raise StoreError("The price or the stock is out of range.")
        old = json.loads((folder / "product.json").read_text(encoding="utf-8")) if (folder / "product.json").exists() else {}
        specs = [[clean(a, 24), clean(b, 40)] for a, b in (s for s in data.get("specs", []) if len(s) == 2)]
        new = {"name": name, "brand": clean(data.get("brand"), 24), "kind": data["kind"], "price": price,
               "summary": clean(data.get("summary"), 80), "overview": clean(data.get("overview"), 240),
               "specs": [s for s in specs if s[0] and s[1]][:3], "stock": stock,
               **{k: old[k] for k in ("turn", "wear", "cm", "credit") if k in old},  # how to turn the 3D file, whether it can be tried on, its longest side, and who made it
               "place": old.get("place", max([p.get("place", 0) for p in self.products()] + [0]) + 1)}
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "product.json").write_text(json.dumps(new, indent=1, ensure_ascii=False), encoding="utf-8")
        with self._open() as c:
            c.execute("INSERT INTO stock VALUES (?, ?) ON CONFLICT (product) DO UPDATE SET left = excluded.left", (pid, stock))
        return pid

    def save_file(self, pid, name, data):
        """Saves a product's model.glb or photo.jpg after checking that it is one."""
        folder = self._folder(pid)
        if not (folder / "product.json").exists():
            raise StoreError("Save the product first.")
        if name == "model.glb":
            if data[:4] != b"glTF" or len(data) > MODEL_MAX:
                raise StoreError("This is not a .glb file, or it is over 25 MB.")
        elif name == "photo.jpg":
            import cv2  # only needed here
            import numpy as np
            picture = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if 0 < len(data) <= PHOTO_MAX else None
            if picture is None:
                raise StoreError("This is not a picture, or it is over 8 MB.")
            k = min(1, 800 / max(picture.shape[:2]))
            data = cv2.imencode(".jpg", cv2.resize(picture, None, fx=k, fy=k, interpolation=cv2.INTER_AREA))[1].tobytes()  # saved again, small
        else:
            raise StoreError("Unknown file.")
        (folder / name).write_bytes(data)

    def remove(self, pid):
        """Takes a product out of the store. Its folder is kept in 04_data/removed_products."""
        folder = self._folder(pid)
        if not (folder / "product.json").exists():
            raise StoreError("This product does not exist.")
        self.bin.mkdir(parents=True, exist_ok=True)
        shutil.move(str(folder), str(self.bin / f"{pid}-{time.strftime('%Y%m%d-%H%M%S')}"))

    # ---------- accounts ----------
    GENDERS = ("girls", "boys", "neutral")  # female, male, prefer not to say

    def gender(self, user):
        """The gender saved with an account, or None."""
        with self._open() as c:
            row = c.execute("SELECT gender FROM accounts WHERE user = ?", (user,)).fetchone()
        return row["gender"] if row else None

    def set_gender(self, user, gender):
        """Saves it once. An account that has one keeps it. Returns the one that counts."""
        if gender not in self.GENDERS or not re.fullmatch(r"U[0-9]{3,6}", str(user)):
            raise StoreError("This account cannot be saved.")
        with self._open() as c:
            c.execute("INSERT OR IGNORE INTO accounts VALUES (?, ?)", (user, gender))
        return self.gender(user)

    # ---------- orders ----------
    def order(self, user, items):
        """Places a demo order {product id: quantity} and takes it out of the stock. Returns the order."""
        products, lines = {p["id"]: p for p in self.products()}, []
        for pid, quantity in dict(items).items():
            if pid not in products or not isinstance(quantity, int) or not 1 <= quantity <= 99:
                raise StoreError("The cart has a product that is no longer sold.")
            lines.append((products[pid], quantity))
        if not lines:
            raise StoreError("The cart is empty.")
        total = sum(p["price"] * q for p, q in lines)
        with self._open() as c:
            c.execute("BEGIN IMMEDIATE")  # nobody else can take the last one in between
            for p, q in lines:
                c.execute("INSERT OR IGNORE INTO stock VALUES (?, ?)", (p["id"], p["stock"]))
                if not c.execute("UPDATE stock SET left = left - ? WHERE product = ? AND left >= ?", (q, p["id"], q)).rowcount:
                    left = c.execute("SELECT left FROM stock WHERE product = ?", (p["id"],)).fetchone()[0]
                    raise StoreError(f"Only {left} left of {p['name']}." if left else f"{p['name']} is sold out.")
            number = c.execute("INSERT INTO orders (user, made, total) VALUES (?, ?, ?)",
                               (clean(user, 60) or "GUEST", time.strftime("%Y-%m-%d %H:%M"), total)).lastrowid
            c.executemany("INSERT INTO order_lines VALUES (?, ?, ?, ?, ?)", [(number, p["id"], p["name"], p["price"], q) for p, q in lines])
        return {"number": number, "total": total, "count": sum(q for _, q in lines)}

    def orders(self, user, limit=6):
        """A person's newest orders with their lines."""
        with self._open() as c:
            rows = [dict(r) for r in c.execute("SELECT number, made, total FROM orders WHERE user = ? ORDER BY number DESC LIMIT ?", (user, limit))]
            for r in rows:
                r["lines"] = [dict(x) for x in c.execute("SELECT product, name, price, quantity FROM order_lines WHERE number = ?", (r["number"],))]
        return rows


class _Connection(sqlite3.Connection):
    """Closes itself after the with-block (sqlite3 only saves)."""

    def __exit__(self, *args):
        try:
            return super().__exit__(*args)
        finally:
            self.close()


def handle(store, method, path, query, body):
    """One request to /api/... -> (what to answer, whether the products changed). Raises StoreError for a bad one."""
    parts = path.strip("/").split("/")[1:]  # after "api"
    if method == "GET" and parts == ["products"]:
        return {**store.kinds(), "shapes": SHAPES, "products": store.products()}, False
    if method == "GET" and parts == ["orders"]:
        return store.orders(query.get("user", "")), False
    if method == "GET" and parts == ["account"]:
        return {"gender": store.gender(query.get("user", ""))}, False
    if method == "POST" and parts == ["account"]:
        data = json.loads(body)
        return {"gender": store.set_gender(data.get("user"), data.get("gender"))}, False
    if method == "POST" and parts == ["orders"]:
        data = json.loads(body)
        return store.order(data.get("user"), data.get("items") or {}), True
    if method == "POST" and parts == ["products"]:
        return {"id": store.save(json.loads(body))}, True
    if method == "PUT" and len(parts) == 3 and parts[0] == "products":
        store.save_file(parts[1], parts[2], body)
        return {"ok": True}, True
    if method == "DELETE" and len(parts) == 2 and parts[0] == "products":
        store.remove(parts[1])
        return {"ok": True}, True
    raise StoreError("Unknown request.")


def _self_test():
    """A whole life of a product in a temporary folder."""
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / "catalog").mkdir()
        (d / "catalog/kinds.json").write_text('{"sections": [], "kinds": [{"id": "watch"}]}')
        s = Store(d / "catalog", d / "s.db", d / "bin")
        good = {"brand": "Acme", "name": 'Time <b>"1"', "kind": "watch", "price": "100", "stock": 2, "specs": [["Screen", "Big"], ["", "x"]]}
        pid = s.save(good)
        p = s.products()[0]
        assert pid == "acme-time-b-1" and p["name"] == "Time b1" and p["specs"] == [["Screen", "Big"]] and p["stock"] == 2, p
        for bad in ({**good, "kind": "car"}, {**good, "price": "x"}, {**good, "id": "../x"}, {**good, "name": "<>"}):
            try:
                s.save(bad)
                raise AssertionError(bad)
            except StoreError:
                pass
        assert s.order("U1", {pid: 2})["total"] == 200 and s.products()[0]["stock"] == 0
        try:
            s.order("U1", {pid: 1})
            raise AssertionError("sold what is not there")
        except StoreError as e:
            assert "sold out" in str(e)
        assert len(s.orders("U1")) == 1 and s.orders("U1")[0]["lines"][0]["quantity"] == 2 and s.orders("U2") == []
        for name, data in (("model.glb", b"nope"), ("photo.jpg", b"nope"), ("x.html", b"glTF")):
            try:
                s.save_file(pid, name, data)
                raise AssertionError(name)
            except StoreError:
                pass
        s.save_file(pid, "model.glb", b"glTF....")
        assert s.products()[0]["glb"]
        assert s.gender("U001") is None and s.set_gender("U001", "boys") == "boys" and s.set_gender("U001", "girls") == "boys"  # it stays
        s.remove(pid)
        assert s.products() == [] and len(list((d / "bin").iterdir())) == 1
    print("store self-test passed")


if __name__ == "__main__":
    _self_test()
