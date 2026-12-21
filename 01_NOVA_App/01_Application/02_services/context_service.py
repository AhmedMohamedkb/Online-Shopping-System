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
  update   liked <-> disliked moves a product, unrate takes it out of both; opening it again moves it to the newest place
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
              # what goes with a mouse, a watch and a TV
              "mouse": ["laptop", "headphones"], "watch": ["phone", "charger"], "tv": ["headphones", "cable"],
              # what goes with headphones, a charger and a cable
              "headphones": ["phone", "charger"], "charger": ["cable", "phone"], "cable": ["charger", "phone"],
              # what goes with a tablet, a speaker and a power bank
              "tablet": ["charger", "headphones"], "speaker": ["phone", "charger"], "powerbank": ["cable", "phone"],
              # what goes with a game controller, a keyboard and a camera
              "gamepad": ["tv", "headphones"], "keyboard": ["mouse", "laptop"], "camera": ["powerbank", "laptop"]}
SAY = {"tv": "TV", "powerbank": "power bank", "gamepad": "game controller"}  # kinds that are not written like their id
PRODUCTS, KIND, NAMES, PAIRS = [], {}, {}, {}  # product ids in the store's order; each one's kind, name and matching products


def load_products(products):  # called at the start and when the products change
    """Takes over the store's products: [{"id", "kind", "name"}, ...]."""
    PRODUCTS[:] = [p["id"] for p in products]  # the ids of all products
    for d in (KIND, NAMES, PAIRS):  # empty the three tables
        d.clear()  # remove the old products
    KIND.update({p["id"]: p["kind"] for p in products})  # the kind of each product
    # the name used in a sentence
    NAMES.update({p["id"]: SAY.get(p["kind"], p["kind"]) if p["id"] == p["kind"] else p["name"] for p in products})
    for p in products:  # the first product of every matching kind, then the second ones
        kinds = [of_kind(k) for k in KIND_PAIRS.get(p["kind"], [])]  # the products of each matching kind
        # the 3 products that go with this one
        PAIRS[p["id"]] = [row[i] for i in range(max(map(len, kinds), default=0)) for row in kinds if i < len(row)][:3]


def of_kind(kind):  # lists the products of one kind
    """The products of one kind, in the store's order. Suggestions use the first two, so the top of Home stays mixed."""
    return [p for p in PRODUCTS if KIND[p] == kind]  # keep only this kind


TIMES = {  # part of the day: (greeting, products to suggest, reason shown)
    "morning": ("Good morning", ["watch", "laptop"], "Start your day"),  # from 5 to 12
    "afternoon": ("Good afternoon", ["laptop", "mouse"], "For work and study"),  # from 12 to 17
    "evening": ("Good evening", ["tv", "headphones"], "Relax tonight"),  # from 17 to 22
    "night": ("Hello, night owl", ["charger", "cable"], "Charge while you sleep"),  # the rest of the night
}
STYLES = {"girls": ["watch", "headphones"], "boys": ["mouse", "laptop"]}  # kinds that match each style
SEEN_FOR = 300  # seconds a product found by the camera still counts
SHOW = 4        # how many of the first products get a reason


def part_of_day(hour):  # turns the hour into a word
    """Name of the part of the day for an hour 0-23."""
    # choose by the hour
    return "morning" if 5 <= hour < 12 else "afternoon" if 12 <= hour < 17 else "evening" if 17 <= hour < 22 else "night"


def person(name):  # finds the name to greet
    """The name to greet, or '' when the phone is only called after its model."""
    name = (name or "").strip()  # empty text if there is no name
    model = any(w in name.lower() for w in ("phone", "galaxy", "redmi", "pixel", "guest", "controller", "oppo", "huawei"))  # looks like a phone model, not a person
    return "" if model else name  # a phone model is not a person's name


def decide(user=None, history=None, seen=None, hour=12, style=None):  # chooses the order of the products and the greeting
    """The content for one situation. history: {"visits", "viewed": [...], "bought": [...]}, newest last."""
    history = history or {}  # no history: use an empty one
    viewed, bought = history.get("viewed", []), history.get("bought", [])  # products opened and bought
    score, reason = {p: 0.0 for p in PRODUCTS}, {}  # every product starts at 0 points, no reason yet

    def add(product, points, why):  # used by every rule below
        """Gives a product points and keeps the reason that gave it the most points."""
        score[product] += points  # more points move it further up
        if points > reason.get(product, (0,))[0]:  # stronger than its current reason
            reason[product] = (points, why)  # remember this reason

    if seen:  # the camera saw this kind of device
        for i, k in enumerate(KIND_PAIRS.get(seen, [])):  # kinds that go with it, best first
            for n, p in enumerate(of_kind(k)[:2]):  # the first two products of that kind
                # the best match gets the most points
                add(p, 20 - 6 * i - n, f"Goes with the {SAY.get(seen, seen)} you showed me")
        for p in of_kind(seen):  # the products of the kind that was shown
            score[p] -= 10  # the user already has one
    if bought:  # the user bought something before
        for i, p in enumerate(PAIRS[bought[-1]]):  # products that go with the newest purchase
            add(p, 12 - 4 * i, f"Goes with your {NAMES[bought[-1]]}")  # 20, 8 and 4 points less for the later ones
    for i, p in enumerate(reversed(viewed[-3:])):  # the last 3 products opened, newest first
        if p not in bought:  # not bought yet
            add(p, 7 - i, "You opened this before")  # the newest one gets the most points
    for p in history.get("liked", []):  # the user smiled on this product's page
        add(p, 8, "You smiled at this")  # 8 points
    for p in history.get("looked", []):  # the user looked at it on Home for 2 seconds
        add(p, 5, "You looked at this")  # 5 points
    for p in history.get("disliked", []):  # the user frowned at it or said "Not for me"
        score[p] -= 25  # more than any other rule can give, so it always goes down
    greeting, products, why = TIMES[part_of_day(hour)]  # suggestions for this time of day
    for i, k in enumerate(products):  # go through the kinds of this time of day
        for n, p in enumerate(of_kind(k)[:2]):  # the first two products of that kind
            add(p, 4 - i - 0.1 * n, why)  # up to 4 points
    for k in STYLES.get(style, []):  # suggestions for the chosen style
        for p in of_kind(k)[:2]:  # the first two products of that kind
            add(p, 2, "Matches your style")  # 2 points
    for p in set(bought):  # products already bought go to the end
        score[p] -= 15  # 15 points less

    # What the person showed about a product says more than any other reason, so it is the text on the card.
    for p in history.get("liked", []):  # they smiled at it
        reason[p] = (100, "You smiled at this")  # stronger than "Goes with your tablet"
    for p in history.get("disliked", []):  # they did not like it
        reason.pop(p, None)  # do not recommend it with any reason

    order = sorted(PRODUCTS, key=lambda p: -score[p])  # highest score first; equal scores keep the catalogue order
    if history.get("visits", 0) > 1:  # not the first visit
        greeting = "Welcome back"  # greet a user who came back
    name = person((user or {}).get("name"))  # the name to greet, if any
    return {"type": "context", "greeting": f"{greeting}, {name}!" if name else f"{greeting}!", "order": order,  # the message for the page
            # the reasons for the first products, and what goes together
            "reasons": {p: reason[p][1] for i, p in enumerate(order) if p in reason and (p in history.get("liked", []) or i < SHOW and score[p] > 0)}, "pairs": PAIRS}


class ContextService:  # the service itself
    """Keeps the current situation and sends new content when it changes."""

    def __init__(self, bus=None):  # starts with nobody signed in
        self.bus = bus or BusClient("context", on_message=self.on_message)  # connection to the hub
        self.user, self.style = None, None  # signed-in user and chosen style
        self.seen, self.seen_at = None, 0.0  # product the camera saw, and when
        self.guest = {}  # a guest's history (kept only in memory)
        self._last = None  # the last content sent, to avoid sending the same again
        self._lock = threading.RLock()  # one thread at a time
        try:
            self.saved = json.loads(HISTORY.read_text(encoding="utf-8"))  # load every user's saved history
        except (OSError, ValueError):  # no file yet, or it is broken
            self.saved = {}  # start with an empty history

    def history(self):  # gives the history that is in use
        """The current user's history (a guest's history is not saved)."""
        known = self.user and self.user.get("userId") != "GUEST"  # a real signed-in user
        book = self.saved.setdefault(self.user["userId"], {}) if known else self.guest  # their history (created if new)
        book.setdefault("visits", 0)  # make sure every field exists
        for key in LISTS:  # go through all the lists
            book[key] = [p for p in book.get(key, []) if p in PRODUCTS]  # skip products the store no longer sells
        return book  # give it back

    def save(self):  # keeps the history after NOVA closes
        """Writes all histories to the file."""
        HISTORY.write_text(json.dumps(self.saved, indent=2), encoding="utf-8")  # write it as text

    def on_message(self, msg):  # called for every message from the hub
        """Called for every hub message; updates the situation and sends new content."""
        with self._lock:  # one message at a time
            kind = msg.get("type")  # what the message is about
            if kind == "user" and msg.get("state") == "signed_in":  # someone signed in
                if not self.user or self.user.get("userId") != msg.get("userId"):  # a different person
                    self.user, self.guest = msg, {}  # start with this person, and empty the guest's history
                    self.history()["visits"] += 1  # count the visit
                    self.save()  # write the file
            elif kind == "scan":  # the camera found a product
                if msg.get("cat") not in KIND_PAIRS:  # not a kind of device we know
                    return  # do nothing
                self.seen, self.seen_at = msg["cat"], time.monotonic()  # remember the kind and the time
            elif kind == "catalog":  # a product was added, changed or sold
                load_products(Store().products())  # load the products again
            elif kind == "activity":  # the user did something on the page
                self.activity(msg)  # change the history
            else:  # other messages do not change the content
                return  # do nothing
            self.publish()  # send the new content

    def activity(self, msg):  # changes the history
        """Updates the history from an activity message (the CRUD part)."""
        what, products = msg.get("what"), [p for p in msg.get("products", []) if p in PAIRS]  # what happened, and to which real products
        if what == "style":  # the user chose a style
            self.style = msg.get("style")  # remember the style
        elif what in LISTS:  # add products to a list (create / update)
            book = self.history()  # this user's history
            opposite = {"liked": "disliked", "disliked": "liked"}.get(what)  # liking removes a dislike and the other way round
            for p in products:  # every product in the message
                book[what] = ([x for x in book[what] if x != p] + [p])[-10:]  # move it to the end (newest), keep at most 10
                if opposite:  # the product was liked or disliked
                    book[opposite] = [x for x in book[opposite] if x != p]  # remove it from the opposite list
            self.save()  # write the file
        elif what == "unrate":  # neither liked nor disliked any more ("Undo" on Home)
            book = self.history()  # this user's history
            for key in ("liked", "disliked"):  # only these two lists
                book[key] = [x for x in book[key] if x not in products]  # take the products out
            self.save()  # write the file
        elif what in ("forget", "forget_all"):  # remove products, or everything (delete)
            book = self.history()  # this user's history
            for key in LISTS:  # go through all the lists
                # empty the list, or remove only these products
                book[key] = [] if what == "forget_all" else [x for x in book[key] if x not in products]
            self.save()  # write the file

    def publish(self):  # sends the content to the page
        """Sends the content if the situation changed it."""
        with self._lock:  # one at a time
            if self.seen and time.monotonic() - self.seen_at > SEEN_FOR:  # the camera's find is too old
                self.seen = None  # forget what the camera saw
            book = self.history()  # this user's history
            content = decide(self.user, book, self.seen, time.localtime().tm_hour, self.style)  # work out the content
            content["history"] = {key: book[key] for key in LISTS}  # add the history for the "My history" page (read)
            if content != self._last and self.bus.send(content) is not False:  # only send when it changed, and remember it if sent
                self._last = content  # remember what was sent

    def run(self):  # repeats until NOVA stops
        """Connects to the hub and refreshes the content every 5 seconds."""
        load_products(Store().products())  # load the products
        self.bus.start()  # connect to the hub
        while True:  # repeat forever
            time.sleep(5)  # the time of day changes by itself
            self.publish()  # send the content if it changed


def _self_test():  # tests the rules
    # a small store for the test
    load_products([{"id": k, "kind": k, "name": k} for k in ("phone", "laptop", "mouse", "watch", "tv", "headphones", "charger", "cable", "tablet")])
    """Checks the rules without a camera or hub."""
    first = lambda **k: decide(**k)["order"][0]  # the first product for a situation
    assert first(hour=8) == "watch" and first(hour=14) == "laptop" and first(hour=19) == "tv" and first(hour=1) == "charger"  # time of day
    assert decide(hour=8, style="boys")["order"] != decide(hour=8, style="girls")["order"]  # style changes the order
    got = decide(user={"name": "Sara"}, seen="phone", hour=19)  # the camera saw a phone
    # a charger and a cable go with a phone
    assert got["order"][:2] == ["charger", "cable"] and got["reasons"]["charger"] == "Goes with the phone you showed me"
    assert got["greeting"] == "Good evening, Sara!" and decide(user={"name": "iPhone"}, hour=9)["greeting"] == "Good morning!"  # phone models are not greeted by name
    back = decide(user={"name": "Sara"}, history={"visits": 2, "viewed": ["watch"], "bought": ["laptop"]}, hour=19)  # a returning user
    # the mouse goes with the laptop, and the bought laptop is last
    assert back["greeting"] == "Welcome back, Sara!" and back["order"][0] == "mouse" and back["order"][-1] == "laptop"
    assert back["reasons"]["mouse"] == "Goes with your laptop"  # the reason must say so
    face = decide(history={"liked": ["tv"], "disliked": ["watch"]}, hour=8)  # morning alone would put the watch first
    # the liked TV is first and the disliked watch is last
    assert face["order"][0] == "tv" and face["reasons"]["tv"] == "You smiled at this" and face["order"][-1] == "watch"
    both = decide(history={"bought": ["tablet"], "liked": ["charger"]}, hour=19)  # it goes with the tablet, and they smiled at it
    assert both["order"][0] == "charger" and both["reasons"]["charger"] == "You smiled at this"  # the smile is the text on the card
    both = decide(history={"bought": ["tablet"], "disliked": ["charger"]}, hour=19)  # it goes with the tablet, but they frowned at it
    assert "charger" not in both["reasons"] and both["order"][-2:] == ["charger", "tablet"]  # no reason, and only the bought tablet comes after it
    svc = ContextService(bus=type("Bus", (), {"send": lambda self, m: True})())  # a service with a fake hub
    svc.save = lambda: None  # do not write the real file during the test
    svc.on_message({"type": "user", "state": "signed_in", "userId": "GUEST", "name": "Guest"})  # a guest signs in
    svc.on_message({"type": "activity", "what": "liked", "products": ["tv"]})  # the guest likes the TV
    svc.on_message({"type": "activity", "what": "disliked", "products": ["tv"]})  # then the guest dislikes it
    assert svc.history()["disliked"] == ["tv"] and svc.history()["liked"] == []  # disliking removed the like
    svc.on_message({"type": "activity", "what": "unrate", "products": ["tv"]})  # "Undo" on Home
    assert svc.history()["disliked"] == [] and svc.history()["liked"] == []  # neither of the two is left
    sent = []  # messages the fake hub received
    svc.bus = type("Bus", (), {"send": lambda self, m: sent.append(m)})()  # a fake hub that keeps every message
    # look at two products, buy one, then forget it
    for what, products in (("viewed", ["tv", "watch"]), ("bought", ["tv"]), ("forget", ["tv", "nonsense"])):
        svc.on_message({"type": "activity", "what": what, "products": products})  # send each activity
    assert all("tv" not in svc.history()[k] for k in LISTS) and svc.history()["viewed"] == ["watch"]  # "forget" removed the TV everywhere
    assert sent[-1]["history"]["viewed"] == ["watch"] and sent[-1]["history"]["bought"] == []  # only the watch is left
    svc.on_message({"type": "activity", "what": "forget_all"})  # empty the history
    assert all(svc.history()[k] == [] for k in LISTS) and sent[-1]["history"]["viewed"] == []  # everything is empty
    svc.saved = {"U1": {"visits": 3, "viewed": ["gamepad", "tv"], "bought": ["speaker"], "liked": ["powerbank"], "disliked": ["gamepad"]}}  # an old history with products the store no longer sells
    svc.on_message({"type": "user", "state": "signed_in", "userId": "U1", "name": "Sara"})  # saved before these were removed
    assert sent[-1]["history"]["viewed"] == ["tv"] and sent[-1]["history"]["bought"] == []  # only real products are kept
    for seen in (None, *PRODUCTS):  # the order always holds every product once
        assert sorted(decide(seen=seen)["order"]) == sorted(PRODUCTS)  # no product is missing and none is there twice
    # a small store with two phones
    load_products([{"id": k, "kind": k, "name": k} for k in ("phone", "watch", "charger")] + [{"id": "acme-x", "kind": "phone", "name": "Acme X"}])
    # the first phone comes before the second one
    assert PAIRS["watch"] == ["phone", "charger", "acme-x"] and decide(seen="watch", hour=19)["order"][:2] == ["phone", "acme-x"]
    assert decide(seen="speaker", hour=19)["order"]  # a kind the store does not sell
    print("context self-test passed")  # all checks passed


if __name__ == "__main__":  # only when this file is run directly
    if "--test" in sys.argv:  # started with --test
        _self_test()  # only run the test
    else:
        try:
            ContextService().run()  # run the service
        except KeyboardInterrupt:  # Ctrl+C: stop quietly
            pass  # nothing more to do
