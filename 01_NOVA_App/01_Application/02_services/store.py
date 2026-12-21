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


# the four tables of the database
TABLES = """CREATE TABLE IF NOT EXISTS stock (product TEXT PRIMARY KEY, left INTEGER NOT NULL CHECK (left >= 0));
CREATE TABLE IF NOT EXISTS orders (number INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT NOT NULL, made TEXT NOT NULL, total INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS accounts (user TEXT PRIMARY KEY, gender TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS order_lines (number INTEGER NOT NULL REFERENCES orders, product TEXT NOT NULL, name TEXT NOT NULL, price INTEGER NOT NULL, quantity INTEGER NOT NULL);"""


class StoreError(ValueError):  # an error with a text for the user
    """Something the person can fix; its text is shown on the page."""


def clean(text, length):  # cleans text that was typed
    """Plain text that is safe to put in the page."""
    # remove dangerous signs, extra spaces and the rest
    return re.sub(r'[<>"`\\\x00-\x1f]', "", str(text or "")).strip()[:length]


class Store:  # the products, the stock and the orders
    def __init__(self, catalog=CATALOG, db=STORE_DB, bin=DATA / "removed_products"):  # receives the folders and the database
        self.catalog, self.db, self.bin = Path(catalog), Path(db), Path(bin)  # remember them

    def _open(self):  # opens the database
        """A connection that saves at the end of a with-block, or undoes everything after an error."""
        c = sqlite3.connect(self.db, timeout=5, factory=_Connection)  # open the file
        c.row_factory = sqlite3.Row  # read the columns by their names
        c.executescript(TABLES)  # nothing happens when they are there; a deleted file is made again
        return c  # give back the connection

    # ---------- products ----------
    def kinds(self):  # the kinds of devices
        return json.loads((self.catalog / "kinds.json").read_text(encoding="utf-8"))  # read them from the file

    def products(self):  # reads all products
        """Every product, in the order of the store, with the stock that is left."""
        with self._open() as c:  # open the database
            left = {r["product"]: r["left"] for r in c.execute("SELECT * FROM stock")}  # how many are left of each product
        found = []  # the products found so far
        for f in self.catalog.glob("*/product.json"):  # go through the product folders
            try:
                p = json.loads(f.read_text(encoding="utf-8"))  # read the file
            except ValueError:  # the file has a mistake
                print(f"[store] {f.parent.name}/product.json is not valid and was skipped")  # say which one
                continue  # go to the next one
            folder = f.parent  # the folder of the product
            p["id"] = folder.name  # the name of the folder is the id
            p["stock"] = left.get(folder.name, int(p.get("stock", 10)))  # what is left, or the stock at the start
            p["glb"] = int((folder / "model.glb").stat().st_mtime) if (folder / "model.glb").exists() else 0  # its time, so the page sees a new file
            # the same for the photo
            p["photo"] = int((folder / "photo.jpg").stat().st_mtime) if (folder / "photo.jpg").exists() else 0
            found.append(p)  # add it to the list
        return sorted(found, key=lambda p: (p.get("place", 999), p["id"]))  # sort by the place in the store

    def _folder(self, pid):  # finds the folder of a product
        if not ID.fullmatch(str(pid)):  # the id has other signs
            raise StoreError("The id may only have small English letters, numbers and dashes.")  # refuse it
        return self.catalog / pid  # the full path

    def save(self, data):  # saves what was typed on the admin page
        """Adds a product or changes it. Returns its id."""
        # make an id from the brand and the name
        pid = data.get("id") or re.sub(r"[^a-z0-9]+", "-", f"{data.get('brand', '')} {data.get('name', '')}".lower()).strip("-")[:40]
        folder = self._folder(pid)  # its folder
        kinds = [k["id"] for k in self.kinds()["kinds"]]  # the kinds that are allowed
        name = clean(data.get("name"), 40)  # the name, at most 40 letters
        if not name:  # no name
            raise StoreError("The product needs a name.")  # refuse it
        if data.get("kind") not in kinds:  # an unknown kind
            raise StoreError("Choose what kind of device it is.")  # refuse it
        try:
            price, stock = int(data.get("price")), int(data.get("stock"))  # text -> whole numbers
        except (TypeError, ValueError):  # not a number
            raise StoreError("Price and stock must be whole numbers.") from None  # refuse it
        if not 1 <= price <= 10_000_000 or not 0 <= stock <= 100_000:  # too small or too big
            raise StoreError("The price or the stock is out of range.")  # refuse it
        # the product as it was before
        old = json.loads((folder / "product.json").read_text(encoding="utf-8")) if (folder / "product.json").exists() else {}
        # clean the specs too
        specs = [[clean(a, 24), clean(b, 40)] for a, b in (s for s in data.get("specs", []) if len(s) == 2)]
        new = {"name": name, "brand": clean(data.get("brand"), 24), "kind": data["kind"], "price": price,  # the new product
               "summary": clean(data.get("summary"), 80), "overview": clean(data.get("overview"), 240),  # the two texts
               "specs": [s for s in specs if s[0] and s[1]][:3], "stock": stock,  # at most 3 specs, and the stock
               **{k: old[k] for k in ("turn", "wear", "cm", "credit") if k in old},  # how to turn the 3D file, whether it can be tried on, its longest side, and who made it
               # a new product goes to the end
               "place": old.get("place", max([p.get("place", 0) for p in self.products()] + [0]) + 1)}
        folder.mkdir(parents=True, exist_ok=True)  # make the folder if it is missing
        # write the file
        (folder / "product.json").write_text(json.dumps(new, indent=1, ensure_ascii=False), encoding="utf-8")
        with self._open() as c:  # open the database
            # save the stock
            c.execute("INSERT INTO stock VALUES (?, ?) ON CONFLICT (product) DO UPDATE SET left = excluded.left", (pid, stock))
        return pid  # give back the id

    def save_file(self, pid, name, data):  # saves a file from the admin page
        """Saves a product's model.glb or photo.jpg after checking that it is one."""
        folder = self._folder(pid)  # its folder
        if not (folder / "product.json").exists():  # there is no such product
            raise StoreError("Save the product first.")  # refuse it
        if name == "model.glb":  # a 3D model
            if data[:4] != b"glTF" or len(data) > MODEL_MAX:  # every .glb file starts with "glTF"
                raise StoreError("This is not a .glb file, or it is over 25 MB.")  # refuse it
        elif name == "photo.jpg":  # a photo
            import cv2  # only needed here
            import numpy as np  # math on arrays
            # try to open it as a picture
            picture = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR) if 0 < len(data) <= PHOTO_MAX else None
            if picture is None:  # it is not a picture
                raise StoreError("This is not a picture, or it is over 8 MB.")  # refuse it
            k = min(1, 800 / max(picture.shape[:2]))  # make big photos smaller
            data = cv2.imencode(".jpg", cv2.resize(picture, None, fx=k, fy=k, interpolation=cv2.INTER_AREA))[1].tobytes()  # saved again, small
        else:
            raise StoreError("Unknown file.")  # no other files are allowed
        (folder / name).write_bytes(data)  # write the file

    def remove(self, pid):  # removes a product
        """Takes a product out of the store. Its folder is kept in 04_data/removed_products."""
        folder = self._folder(pid)  # its folder
        if not (folder / "product.json").exists():  # there is no such product
            raise StoreError("This product does not exist.")  # refuse it
        self.bin.mkdir(parents=True, exist_ok=True)  # make the folder for removed products
        shutil.move(str(folder), str(self.bin / f"{pid}-{time.strftime('%Y%m%d-%H%M%S')}"))  # move it there, with the date

    # ---------- accounts ----------
    GENDERS = ("girls", "boys", "neutral")  # female, male, prefer not to say

    def gender(self, user):  # reads the gender of an account
        """The gender saved with an account, or None."""
        with self._open() as c:  # open the database
            row = c.execute("SELECT gender FROM accounts WHERE user = ?", (user,)).fetchone()  # look for the user
        return row["gender"] if row else None  # the gender, or nothing

    def set_gender(self, user, gender):  # saves the gender of an account
        """Saves it once. An account that has one keeps it. Returns the one that counts."""
        if gender not in self.GENDERS or not re.fullmatch(r"U[0-9]{3,6}", str(user)):  # an unknown gender or a wrong number
            raise StoreError("This account cannot be saved.")  # refuse it
        with self._open() as c:  # open the database
            c.execute("INSERT OR IGNORE INTO accounts VALUES (?, ?)", (user, gender))  # save it if there is none yet
        return self.gender(user)  # give back the saved one

    # ---------- orders ----------
    def order(self, user, items):  # buys what is in the cart
        """Places a demo order {product id: quantity} and takes it out of the stock. Returns the order."""
        products, lines = {p["id"]: p for p in self.products()}, []  # all products by their id
        for pid, quantity in dict(items).items():  # go through the cart
            # unknown product or wrong quantity
            if pid not in products or not isinstance(quantity, int) or not 1 <= quantity <= 99:
                raise StoreError("The cart has a product that is no longer sold.")  # refuse the order
            lines.append((products[pid], quantity))  # add it to the order
        if not lines:  # nothing in the cart
            raise StoreError("The cart is empty.")  # refuse the order
        total = sum(p["price"] * q for p, q in lines)  # the price of everything
        with self._open() as c:  # open the database
            c.execute("BEGIN IMMEDIATE")  # nobody else can take the last one in between
            for p, q in lines:  # go through the order
                # make sure the product has a stock
                c.execute("INSERT OR IGNORE INTO stock VALUES (?, ?)", (p["id"], p["stock"]))
                # take it out only if there is enough
                if not c.execute("UPDATE stock SET left = left - ? WHERE product = ? AND left >= ?", (q, p["id"], q)).rowcount:
                    # how many are left
                    left = c.execute("SELECT left FROM stock WHERE product = ?", (p["id"],)).fetchone()[0]
                    # tell the user, and undo everything
                    raise StoreError(f"Only {left} left of {p['name']}." if left else f"{p['name']} is sold out.")
            number = c.execute("INSERT INTO orders (user, made, total) VALUES (?, ?, ?)",  # save the order
                               # the user, the date and the total
                               (clean(user, 60) or "GUEST", time.strftime("%Y-%m-%d %H:%M"), total)).lastrowid
            # save every line of the order
            c.executemany("INSERT INTO order_lines VALUES (?, ?, ?, ?, ?)", [(number, p["id"], p["name"], p["price"], q) for p, q in lines])
        return {"number": number, "total": total, "count": sum(q for _, q in lines)}  # what the page shows

    def orders(self, user, limit=6):  # reads the orders of a person
        """A person's newest orders with their lines."""
        with self._open() as c:  # open the database
            # the newest orders first
            rows = [dict(r) for r in c.execute("SELECT number, made, total FROM orders WHERE user = ? ORDER BY number DESC LIMIT ?", (user, limit))]
            for r in rows:  # go through the orders
                # add the products of each one
                r["lines"] = [dict(x) for x in c.execute("SELECT product, name, price, quantity FROM order_lines WHERE number = ?", (r["number"],))]
        return rows  # give them back


class _Connection(sqlite3.Connection):  # a database connection
    """Closes itself after the with-block (sqlite3 only saves)."""

    def __exit__(self, *args):  # called at the end of a with-block
        try:
            return super().__exit__(*args)  # save, or undo after an error
        finally:
            self.close()  # always close it


def handle(store, method, path, query, body):  # answers the requests from the web pages
    """One request to /api/... -> (what to answer, whether the products changed). Raises StoreError for a bad one."""
    parts = path.strip("/").split("/")[1:]  # after "api"
    if method == "GET" and parts == ["products"]:  # the page asks for the products
        # the kinds, the shapes and the products
        return {**store.kinds(), "shapes": SHAPES, "products": store.products()}, False
    if method == "GET" and parts == ["orders"]:  # the page asks for the orders
        return store.orders(query.get("user", "")), False  # the orders of this user
    if method == "GET" and parts == ["account"]:  # the page asks for the account
        return {"gender": store.gender(query.get("user", ""))}, False  # the gender of this user
    if method == "POST" and parts == ["account"]:  # the page saves the account
        data = json.loads(body)  # text -> dictionary
        return {"gender": store.set_gender(data.get("user"), data.get("gender"))}, False  # save the gender
    if method == "POST" and parts == ["orders"]:  # the user orders
        data = json.loads(body)  # text -> dictionary
        return store.order(data.get("user"), data.get("items") or {}), True  # place the order; the stock changed
    if method == "POST" and parts == ["products"]:  # the admin page saves a product
        return {"id": store.save(json.loads(body))}, True  # save it
    if method == "PUT" and len(parts) == 3 and parts[0] == "products":  # the admin page sends a file
        store.save_file(parts[1], parts[2], body)  # save it
        return {"ok": True}, True  # it worked
    if method == "DELETE" and len(parts) == 2 and parts[0] == "products":  # the admin page removes a product
        store.remove(parts[1])  # remove it
        return {"ok": True}, True  # it worked
    raise StoreError("Unknown request.")  # nothing fits


def _self_test():  # tests the store
    """A whole life of a product in a temporary folder."""
    import tempfile  # temporary folder for the test
    with tempfile.TemporaryDirectory() as d:  # it is deleted after the test
        d = Path(d)  # the path of the folder
        (d / "catalog").mkdir()  # make a catalog
        (d / "catalog/kinds.json").write_text('{"sections": [], "kinds": [{"id": "watch"}]}')  # with one kind
        s = Store(d / "catalog", d / "s.db", d / "bin")  # an empty store
        # a product with a strange name
        good = {"brand": "Acme", "name": 'Time <b>"1"', "kind": "watch", "price": "100", "stock": 2, "specs": [["Screen", "Big"], ["", "x"]]}
        pid = s.save(good)  # save it
        p = s.products()[0]  # read it again
        # the name and the specs were cleaned
        assert pid == "acme-time-b-1" and p["name"] == "Time b1" and p["specs"] == [["Screen", "Big"]] and p["stock"] == 2, p
        # four wrong products
        for bad in ({**good, "kind": "car"}, {**good, "price": "x"}, {**good, "id": "../x"}, {**good, "name": "<>"}):
            try:
                s.save(bad)  # try to save it
                raise AssertionError(bad)  # it must not work
            except StoreError:  # it was refused
                pass  # that is right
        assert s.order("U1", {pid: 2})["total"] == 200 and s.products()[0]["stock"] == 0  # buy both; nothing is left
        try:
            s.order("U1", {pid: 1})  # buy one more
            raise AssertionError("sold what is not there")  # it must not work
        except StoreError as e:  # it was refused
            assert "sold out" in str(e)  # the text must say why
        # one order with two pieces
        assert len(s.orders("U1")) == 1 and s.orders("U1")[0]["lines"][0]["quantity"] == 2 and s.orders("U2") == []
        for name, data in (("model.glb", b"nope"), ("photo.jpg", b"nope"), ("x.html", b"glTF")):  # three wrong files
            try:
                s.save_file(pid, name, data)  # try to save it
                raise AssertionError(name)  # it must not work
            except StoreError:  # it was refused
                pass  # that is right
        s.save_file(pid, "model.glb", b"glTF....")  # a file that starts like a model
        assert s.products()[0]["glb"]  # the product has a model now
        assert s.gender("U001") is None and s.set_gender("U001", "boys") == "boys" and s.set_gender("U001", "girls") == "boys"  # it stays
        s.remove(pid)  # remove the product
        assert s.products() == [] and len(list((d / "bin").iterdir())) == 1  # it is out of the store, but its folder is kept
    print("store self-test passed")  # all checks passed


if __name__ == "__main__":  # only when this file is run directly
    _self_test()  # run the test
