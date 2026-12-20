"""Context service: decides what the store shows, from what it knows about the situation.

  who        the signed-in user, and what that person viewed and bought before
  what       the product the camera saw in the last few minutes
  when       morning, afternoon, evening or night
  style      girl / boy / neutral, chosen at the start

It listens on the hub and answers with a `context` message: a greeting, the products in the best order, a
reason for the first ones, and the user's history. History is saved on this computer in 04_data/context.json
(not for guests). The user manages it on the "My history" page (CRUD):
  create   activity viewed / bought / liked / disliked / looked adds a product
  read     every context message carries `history`
  update   liked <-> disliked moves a product; opening it again moves it to the newest place
  delete   activity forget removes products from every list; forget_all empties the history

Usage: python context_service.py          run the service
       python context_service.py --test   self-test
"""
import json  # reads and writes the history file
import sys  # reads the command line
import threading  # a lock, because messages arrive on another thread
import time  # clock and waiting

from bus import BusClient  # connection to the hub
from paths import DATA  # the data folder
from store import Store  # the products

HISTORY = DATA / "context.json"  # file where each user's history is saved
LISTS = ("viewed", "bought", "liked", "disliked", "looked")  # the history lists kept for each user
KIND_PAIRS = {"phone": ["charger", "cable", "headphones"], "laptop": ["mouse", "headphones", "charger"],  # kinds that go well together, best first
              "mouse": ["laptop", "headphones"], "watch": ["phone", "charger"], "tv": ["headphones", "cable"],
              "headphones": ["phone", "charger"], "charger": ["cable", "phone"], "cable": ["charger", "phone"],
              "tablet": ["charger", "headphones"], "speaker": ["phone", "charger"], "powerbank": ["cable", "phone"],
              "gamepad": ["tv", "headphones"], "keyboard": ["mouse", "laptop"], "camera": ["powerbank", "laptop"]}
SAY = {"tv": "TV", "powerbank": "power bank", "gamepad": "game controller"}  # kinds that are not written like their id
PRODUCTS, KIND, NAMES, PAIRS = [], {}, {}, {}  # product ids in the store's order; each one's kind, name and matching products


def load_products(products):
    """Takes over the store's products: [{"id", "kind", "name"}, ...]."""
    PRODUCTS[:] = [p["id"] for p in products]
    for d in (KIND, NAMES, PAIRS):
        d.clear()
    KIND.update({p["id"]: p["kind"] for p in products})
    NAMES.update({p["id"]: SAY.get(p["kind"], p["kind"]) if p["id"] == p["kind"] else p["name"] for p in products})
    for p in products:  # the first product of every matching kind, then the second ones
        kinds = [of_kind(k) for k in KIND_PAIRS.get(p["kind"], [])]
        PAIRS[p["id"]] = [row[i] for i in range(max(map(len, kinds), default=0)) for row in kinds if i < len(row)][:3]


def of_kind(kind):
    """The products of one kind, in the store's order. Suggestions use the first two, so the top of Home stays mixed."""
    return [p for p in PRODUCTS if KIND[p] == kind]


TIMES = {  # name: (greeting, products, reason)  # part of the day: (greeting, products to suggest, reason shown)
    "morning": ("Good morning", ["watch", "laptop"], "Start your day"),
    "afternoon": ("Good afternoon", ["laptop", "mouse"], "For work and study"),
    "evening": ("Good evening", ["tv", "headphones"], "Relax tonight"),
    "night": ("Hello, night owl", ["charger", "cable"], "Charge while you sleep"),
}
STYLES = {"girls": ["watch", "headphones"], "boys": ["mouse", "laptop"]}  # kinds that match each style
SEEN_FOR = 300  # seconds a product found by the camera still counts
SHOW = 4        # how many of the first products get a reason


def part_of_day(hour):
    """Name of the part of the day for an hour 0-23."""
    return "morning" if 5 <= hour < 12 else "afternoon" if 12 <= hour < 17 else "evening" if 17 <= hour < 22 else "night"


def person(name):
    """The name to greet, or '' when the phone is only called after its model."""
    name = (name or "").strip()  # empty text if there is no name
    model = any(w in name.lower() for w in ("phone", "galaxy", "redmi", "pixel", "guest", "controller", "oppo", "huawei"))  # looks like a phone model, not a person
    return "" if model else name


def decide(user=None, history=None, seen=None, hour=12, style=None):
    """The content for one situation. history: {"visits", "viewed": [...], "bought": [...]}, newest last."""
    history = history or {}  # no history: use an empty one
    viewed, bought = history.get("viewed", []), history.get("bought", [])  # products opened and bought
    score, reason = {p: 0.0 for p in PRODUCTS}, {}  # every product starts at 0 points, no reason yet

    def add(product, points, why):
        """Gives a product points and keeps the reason that gave it the most points."""
        score[product] += points
        if points > reason.get(product, (0,))[0]:  # stronger than its current reason
            reason[product] = (points, why)

    if seen:  # the camera saw this kind of device
        for i, k in enumerate(KIND_PAIRS.get(seen, [])):  # kinds that go with it, best first
            for n, p in enumerate(of_kind(k)[:2]):
                add(p, 20 - 6 * i - n, f"Goes with the {SAY.get(seen, seen)} you showed me")
        for p in of_kind(seen):
            score[p] -= 10  # the user already has one
    if bought:  # the user bought something before
        for i, p in enumerate(PAIRS[bought[-1]]):  # products that go with the newest purchase
            add(p, 12 - 4 * i, f"Goes with your {NAMES[bought[-1]]}")
    for i, p in enumerate(reversed(viewed[-3:])):  # the last 3 products opened, newest first
        if p not in bought:
            add(p, 7 - i, "You opened this before")
    for p in history.get("liked", []):  # the user smiled on this product's page
        add(p, 8, "You smiled at this")
    for p in history.get("looked", []):  # the user looked at it on Home for 2 seconds
        add(p, 5, "You looked at this")
    for p in history.get("disliked", []):  # the user frowned at it or said "Not for me"
        score[p] -= 8
    greeting, products, why = TIMES[part_of_day(hour)]  # suggestions for this time of day
    for i, k in enumerate(products):
        for n, p in enumerate(of_kind(k)[:2]):
            add(p, 4 - i - 0.1 * n, why)
    for k in STYLES.get(style, []):  # suggestions for the chosen style
        for p in of_kind(k)[:2]:
            add(p, 2, "Matches your style")
    for p in set(bought):  # products already bought go to the end
        score[p] -= 15

    order = sorted(PRODUCTS, key=lambda p: -score[p])  # highest score first; equal scores keep the catalogue order
    if history.get("visits", 0) > 1:  # not the first visit
        greeting = "Welcome back"
    name = person((user or {}).get("name"))  # the name to greet, if any
    return {"type": "context", "greeting": f"{greeting}, {name}!" if name else f"{greeting}!", "order": order,  # the message for the page
            "reasons": {p: reason[p][1] for p in order[:SHOW] if p in reason and score[p] > 0}, "pairs": PAIRS}


class ContextService:
    """Keeps the current situation and sends new content when it changes."""

    def __init__(self, bus=None):
        self.bus = bus or BusClient("context", on_message=self.on_message)  # connection to the hub
        self.user, self.style = None, None  # signed-in user and chosen style
        self.seen, self.seen_at = None, 0.0  # product the camera saw, and when
        self.guest = {}  # a guest's history (kept only in memory)
        self._last = None  # the last content sent, to avoid sending the same again
        self._lock = threading.RLock()  # one thread at a time
        try:
            self.saved = json.loads(HISTORY.read_text(encoding="utf-8"))  # load every user's saved history
        except (OSError, ValueError):  # no file yet, or it is broken
            self.saved = {}

    def history(self):
        """The current user's history (a guest's history is not saved)."""
        known = self.user and self.user.get("userId") != "GUEST"  # a real signed-in user
        book = self.saved.setdefault(self.user["userId"], {}) if known else self.guest  # their history (created if new)
        book.setdefault("visits", 0)  # make sure every field exists
        for key in LISTS:
            book[key] = [p for p in book.get(key, []) if p in PRODUCTS]  # skip products the store no longer sells
        return book

    def save(self):
        """Writes all histories to the file."""
        HISTORY.write_text(json.dumps(self.saved, indent=2), encoding="utf-8")

    def on_message(self, msg):
        """Called for every hub message; updates the situation and sends new content."""
        with self._lock:
            kind = msg.get("type")
            if kind == "user" and msg.get("state") == "signed_in":  # someone signed in
                if not self.user or self.user.get("userId") != msg.get("userId"):  # a different person
                    self.user, self.guest = msg, {}
                    self.history()["visits"] += 1  # count the visit
                    self.save()
            elif kind == "scan":  # the camera found a product
                if msg.get("cat") not in KIND_PAIRS:  # not a kind of device we know
                    return
                self.seen, self.seen_at = msg["cat"], time.monotonic()
            elif kind == "catalog":  # a product was added, changed or sold
                load_products(Store().products())
            elif kind == "activity":  # the user did something on the page
                self.activity(msg)
            else:  # other messages do not change the content
                return
            self.publish()

    def activity(self, msg):
        """Updates the history from an activity message (the CRUD part)."""
        what, products = msg.get("what"), [p for p in msg.get("products", []) if p in PAIRS]  # what happened, and to which real products
        if what == "style":  # the user chose a style
            self.style = msg.get("style")
        elif what in LISTS:  # add products to a list (create / update)
            book = self.history()
            opposite = {"liked": "disliked", "disliked": "liked"}.get(what)  # liking removes a dislike and the other way round
            for p in products:
                book[what] = ([x for x in book[what] if x != p] + [p])[-10:]  # move it to the end (newest), keep at most 10
                if opposite:
                    book[opposite] = [x for x in book[opposite] if x != p]
            self.save()
        elif what in ("forget", "forget_all"):  # remove products, or everything (delete)
            book = self.history()
            for key in LISTS:
                book[key] = [] if what == "forget_all" else [x for x in book[key] if x not in products]
            self.save()

    def publish(self):
        """Sends the content if the situation changed it."""
        with self._lock:
            if self.seen and time.monotonic() - self.seen_at > SEEN_FOR:  # the camera's find is too old
                self.seen = None
            book = self.history()
            content = decide(self.user, book, self.seen, time.localtime().tm_hour, self.style)  # work out the content
            content["history"] = {key: book[key] for key in LISTS}  # add the history for the "My history" page (read)
            if content != self._last and self.bus.send(content) is not False:  # only send when it changed, and remember it if sent
                self._last = content

    def run(self):
        """Connects to the hub and refreshes the content every 5 seconds."""
        load_products(Store().products())
        self.bus.start()
        while True:
            time.sleep(5)  # the time of day changes by itself
            self.publish()


def _self_test():
    load_products([{"id": k, "kind": k, "name": k} for k in ("phone", "laptop", "mouse", "watch", "tv", "headphones", "charger", "cable", "tablet")])
    """Checks the rules without a camera or hub."""
    first = lambda **k: decide(**k)["order"][0]  # the first product for a situation
    assert first(hour=8) == "watch" and first(hour=14) == "laptop" and first(hour=19) == "tv" and first(hour=1) == "charger"  # time of day
    assert decide(hour=8, style="boys")["order"] != decide(hour=8, style="girls")["order"]  # style changes the order
    got = decide(user={"name": "Sara"}, seen="phone", hour=19)  # the camera saw a phone
    assert got["order"][:2] == ["charger", "cable"] and got["reasons"]["charger"] == "Goes with the phone you showed me"
    assert got["greeting"] == "Good evening, Sara!" and decide(user={"name": "iPhone"}, hour=9)["greeting"] == "Good morning!"  # phone models are not greeted by name
    back = decide(user={"name": "Sara"}, history={"visits": 2, "viewed": ["watch"], "bought": ["laptop"]}, hour=19)  # a returning user
    assert back["greeting"] == "Welcome back, Sara!" and back["order"][0] == "mouse" and back["order"][-1] == "laptop"
    assert back["reasons"]["mouse"] == "Goes with your laptop"
    face = decide(history={"liked": ["tv"], "disliked": ["watch"]}, hour=8)  # morning alone would put the watch first
    assert face["order"][0] == "tv" and face["reasons"]["tv"] == "You smiled at this" and face["order"][-1] == "watch"
    svc = ContextService(bus=type("Bus", (), {"send": lambda self, m: True})())  # a service with a fake hub
    svc.save = lambda: None  # do not write the real file during the test
    svc.on_message({"type": "user", "state": "signed_in", "userId": "GUEST", "name": "Guest"})
    svc.on_message({"type": "activity", "what": "liked", "products": ["tv"]})
    svc.on_message({"type": "activity", "what": "disliked", "products": ["tv"]})
    assert svc.history()["disliked"] == ["tv"] and svc.history()["liked"] == []  # disliking removed the like
    sent = []  # messages the fake hub received
    svc.bus = type("Bus", (), {"send": lambda self, m: sent.append(m)})()
    for what, products in (("viewed", ["tv", "watch"]), ("bought", ["tv"]), ("forget", ["tv", "nonsense"])):
        svc.on_message({"type": "activity", "what": what, "products": products})
    assert all("tv" not in svc.history()[k] for k in LISTS) and svc.history()["viewed"] == ["watch"]  # "forget" removed the TV everywhere
    assert sent[-1]["history"]["viewed"] == ["watch"] and sent[-1]["history"]["bought"] == []
    svc.on_message({"type": "activity", "what": "forget_all"})
    assert all(svc.history()[k] == [] for k in LISTS) and sent[-1]["history"]["viewed"] == []  # everything is empty
    svc.saved = {"U1": {"visits": 3, "viewed": ["gamepad", "tv"], "bought": ["speaker"], "liked": ["powerbank"], "disliked": ["gamepad"]}}  # an old history with products the store no longer sells
    svc.on_message({"type": "user", "state": "signed_in", "userId": "U1", "name": "Sara"})  # saved before these were removed
    assert sent[-1]["history"]["viewed"] == ["tv"] and sent[-1]["history"]["bought"] == []  # only real products are kept
    for seen in (None, *PRODUCTS):  # the order always holds every product once
        assert sorted(decide(seen=seen)["order"]) == sorted(PRODUCTS)
    load_products([{"id": k, "kind": k, "name": k} for k in ("phone", "watch", "charger")] + [{"id": "acme-x", "kind": "phone", "name": "Acme X"}])
    assert PAIRS["watch"] == ["phone", "charger", "acme-x"] and decide(seen="watch", hour=19)["order"][:2] == ["phone", "acme-x"]
    assert decide(seen="speaker", hour=19)["order"]  # a kind the store does not sell
    print("context self-test passed")


if __name__ == "__main__":  # only when this file is run directly
    if "--test" in sys.argv:
        _self_test()
    else:
        try:
            ContextService().run()
        except KeyboardInterrupt:  # Ctrl+C: stop quietly
            pass
