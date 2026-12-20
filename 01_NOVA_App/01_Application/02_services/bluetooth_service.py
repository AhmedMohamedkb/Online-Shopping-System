"""Bluetooth service: finds nearby devices and signs the user in with their phone.

Every few seconds it runs a classic Bluetooth search (through Windows) and a Bluetooth
Low Energy scan (bleak) and sends the device list. On the Welcome screen the user
points at their phone in that list and pinches; the page sends a `bt_choose` command,
and this service saves the phone in users.json and sends the user's ID (sign-in).
Next time, a registered phone that is nearby signs its user in by itself.

Only phones are offered. Windows lists every device that was ever paired as "present", even when it is
switched off, so a paired phone only counts after it has answered a real connection.

Usage:
  python bluetooth_service.py          run the service
  python bluetooth_service.py --list   list nearby devices once
"""
import re
import argparse  # reads the command-line options
import asyncio  # runs the scans at the same time
import json  # reads and writes users.json
import socket  # Bluetooth connection test
import sys  # platform check and output streams

from bus import BusClient  # connection to the hub

from paths import DATA, USERS_FILE  # the data folder and the registered phones file
SCAN_SECONDS = 6  # length of one scan
SCAN_PAUSE = 2  # pause between scans
CLASSIC_AQS = 'System.Devices.Aep.ProtocolId:="{e0cbf06c-cd8b-4647-bb8a-263b43f0f974}"'  # Windows filter: classic Bluetooth devices only
PROPS = ["System.Devices.Aep.DeviceAddress", "System.Devices.Aep.IsPresent", "System.Devices.Aep.SignalStrength",  # device details we ask Windows for
         "System.Devices.Aep.IsPaired"]


async def scan_classic(seconds):
    """Classic Bluetooth search through the Windows device watcher (phones show their name here)."""
    if sys.platform != "win32":  # Windows only
        return []
    from winrt.system import unbox_boolean, unbox_int32, unbox_string  # turn Windows values into Python values
    from winrt.windows.devices.enumeration import DeviceInformation, DeviceInformationKind

    found = {}  # devices found, by Windows id

    def read(props, key, unbox):
        """One property of a device, or None."""
        try:
            return unbox(props.lookup(key)) if props.has_key(key) else None
        except Exception:
            return None

    def added(_, info):
        """Windows found a device."""
        found[info.id] = {"name": info.name or "", "address": (read(info.properties, PROPS[0], unbox_string) or "").upper(),
                          "present": read(info.properties, PROPS[1], unbox_boolean),
                          "rssi": read(info.properties, PROPS[2], unbox_int32), "kind": "classic",  # rssi = signal strength
                          "paired": bool(read(info.properties, PROPS[3], unbox_boolean))}

    def updated(_, upd):
        """Windows has new details about a device."""
        dev = found.get(upd.id)
        if dev:
            for key, field, unbox in ((PROPS[1], "present", unbox_boolean), (PROPS[2], "rssi", unbox_int32)):
                value = read(upd.properties, key, unbox)
                if value is not None:
                    dev[field] = value

    # winrt 3.x gives each overload its own name; older releases used one overloaded create_watcher.
    create = getattr(DeviceInformation, "create_watcher_with_kind_aqs_filter_and_additional_properties",
                     DeviceInformation.create_watcher)
    try:
        watcher = create(CLASSIC_AQS, PROPS, DeviceInformationKind.ASSOCIATION_ENDPOINT)  # the device watcher
    except Exception as exc:
        print(f"[bluetooth] classic scan failed: {exc}")
        return []
    watcher.add_added(added)  # call added() for each new device
    watcher.add_updated(updated)  # call updated() for changes
    watcher.start()
    await asyncio.sleep(seconds)  # let it search
    watcher.stop()
    return [d for d in found.values() if d["present"] is not False]  # skip devices Windows says are not here


async def scan_ble(seconds):
    """Bluetooth Low Energy scan (finds phones running a BLE advertiser app, smartwatches, etc.)."""
    from bleak import BleakScanner
    try:
        found = await BleakScanner.discover(timeout=seconds, return_adv=True)
    except Exception as exc:
        print(f"[bluetooth] BLE scan failed: {exc}")
        return []
    return [{"name": d.name or adv.local_name or "", "address": d.address.upper(), "rssi": adv.rssi, "kind": "ble"}
            for d, adv in found.values()]


def paired_phones():
    """Addresses of paired phones: the paired devices that offer a phone book (service 112F)."""
    if sys.platform != "win32":
        return set()
    import winreg  # the Windows registry
    found = set()

    def children(path):
        """Names of the sub-keys of a registry key."""
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
                return [winreg.EnumKey(key, i) for i in range(winreg.QueryInfoKey(key)[0])]
        except OSError:
            return []

    root = r"SYSTEM\CurrentControlSet\Enum\BTHENUM"  # where Windows lists Bluetooth services
    for service in children(root):
        if service.upper().startswith("{0000112F-"):  # the phone book service
            for device in children(root + "\\" + service):
                address = device.split("&")[-1].split("_")[0].upper()  # e.g. 8&1A9AC012&0&F4DBE3B634A5_C00000000 -> F4DBE3B634A5
                if len(address) == 12:
                    found.add(":".join(address[i:i + 2] for i in range(0, 12, 2)))  # F4:DB:E3:B6:34:A5
    return found


def answers(address):
    """Whether a paired phone is really here: it answers a Bluetooth connection, even by refusing it."""
    away = {10051, 10060, 10064, 10065}  # Windows errors that mean: unreachable, timed out, host down, no route
    with socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM) as s:
        s.settimeout(8)  # wait at most 8 seconds
        try:
            s.connect((address, 1))  # try to connect
            return True
        except TimeoutError:
            return False
        except OSError as exc:  # any other answer (even "refused") means it is here
            return exc.winerror not in away


async def low_energy_phones():
    """Phones paired over Bluetooth Low Energy that answer now."""
    if sys.platform != "win32":
        return []
    from winrt.windows.devices.bluetooth import BluetoothCacheMode, BluetoothLEDevice
    from winrt.windows.devices.enumeration import DeviceInformation
    from winrt.windows.devices.bluetooth.genericattributeprofile import GattCommunicationStatus
    phones = []
    find = getattr(DeviceInformation, "find_all_async_aqs_filter", None) or DeviceInformation.find_all_async  # name differs between winrt versions
    for info in await find(BluetoothLEDevice.get_device_selector_from_pairing_state(True)):  # every paired BLE device
        device = await BluetoothLEDevice.from_id_async(info.id)
        if device is None:
            continue
        try:
            if device.appearance.category == 1:  # 1 = phone
                got = await asyncio.wait_for(device.get_gatt_services_with_cache_mode_async(BluetoothCacheMode.UNCACHED), 8)  # ask the phone itself, not the cache
                if got.status == GattCommunicationStatus.SUCCESS:  # it answered
                    address = f"{device.bluetooth_address:012X}"
                    phones.append({"name": device.name, "address": ":".join(address[i:i + 2] for i in range(0, 12, 2)),
                                   "rssi": None, "kind": "ble", "paired": True})
        except asyncio.TimeoutError:
            pass  # not here
        finally:
            device.close()
    return phones


async def major_class(address):
    """'PHONE', 'AUDIO_VIDEO', 'PERIPHERAL', ... as Windows knows it, or ''."""
    try:
        from winrt.windows.devices.bluetooth import BluetoothDevice
        device = await BluetoothDevice.from_bluetooth_address_async(int(address.replace(":", ""), 16))  # address text -> number
        kind = device.class_of_device.major_class.name if device else ""
        if device:
            device.close()
        return kind
    except Exception:
        return ""


# Low Energy devices do not always say what they are, but their names do.
NOT_PHONE = re.compile(r"watch|band\b|buds|pods|headphone|headset|speaker|soundcore|jbl|\btv\b|keyboard|mouse|printer", re.I)


async def find_phones(seconds=SCAN_SECONDS):
    """Phones that are really nearby: discoverable ones, and paired ones that answer."""
    devices = [d for d in await scan(seconds) if d["name"] and not NOT_PHONE.search(d["name"])]  # every named device that can be a phone
    known = paired_phones()
    here, asked = [], []  # phones surely here; paired phones we must ask
    for d in devices:
        if d["kind"] == "ble":
            here.append(d)
        elif d["address"] in known:
            asked.append(d)
        elif not d.get("paired") and await major_class(d["address"]) == "PHONE":  # a discoverable phone
            here.append(d)
    # Asking takes a few seconds, so ask them all at the same time.
    low_energy, *replies = await asyncio.gather(
        low_energy_phones(), *(asyncio.to_thread(answers, d["address"]) for d in asked), return_exceptions=True)
    here += [d for d, yes in zip(asked, replies) if yes is True]  # paired phones that answered
    if isinstance(low_energy, Exception):
        print(f"[bluetooth] low energy phones: {low_energy!r}")
        low_energy = []
    have = {d["address"] for d in here}
    return here + [d for d in low_energy if d["address"] not in have]  # add BLE phones not already listed


async def scan(seconds=SCAN_SECONDS):
    """Classic and BLE scans together, one entry per device, strongest signal first."""
    classic, ble = await asyncio.gather(scan_classic(seconds), scan_ble(seconds))  # both at the same time
    devices = {}
    for d in classic + ble:
        devices.setdefault(d["address"] or d["name"], d)  # keep the first entry of each device
    return sorted(devices.values(), key=lambda d: -(d["rssi"] if isinstance(d["rssi"], int) and d["rssi"] < -1 else -999))


def load_users():
    """The registered users from users.json."""
    try:
        return json.loads(USERS_FILE.read_text(encoding="utf-8")).get("users", [])
    except FileNotFoundError:
        return []


def old_ids():
    """Every user number that has a saved history."""
    try:
        return list(json.loads((DATA / "context.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):  # no history yet
        return []


def owner(device, users):
    """The registered user this device belongs to, or None. The address decides; the name is only used for Low Energy
    devices, which change their address. So two people whose phones have the same name get two accounts."""
    for user in users:
        if device["address"] in {k.upper() for k in user.get("devices", [])}:
            return user
    if device.get("kind") != "classic" and device["name"]:
        for user in users:
            if device["name"].upper() in {k.upper() for k in user.get("devices", [])}:
                return user
    return None


def register(device, called=None):
    """Saves the device in users.json (a new account unless it is already registered) and returns its user.
    called: the name the person typed for a new account."""
    users = load_users()
    user = owner(device, users)
    if user is None:  # a new user
        name = device["name"] or "Guest"
        name = called or (name.split("'s ")[0] if "'s " in name else name)  # "Adham's Galaxy" -> "Adham"
        ids = [u["userId"] for u in users] + old_ids()  # a deleted account's number is not used again while its history is there
        user = {"userId": f"U{max([int(i[1:]) for i in ids if i[1:].isdigit()] + [0]) + 1:03}", "name": name, "devices": []}  # U001, U002, ...
        users.append(user)
    user["devices"] = sorted(set(user["devices"]) | {device["address"]} | ({device["name"]} if device["name"] else set()))  # add address and name
    USERS_FILE.write_text(json.dumps({"users": users}, indent=2), encoding="utf-8")
    return user


def match(devices, users):
    """(user, device) for the first registered device that is nearby."""
    for d in devices:
        user = owner(d, users)
        if user:
            return user, d
    return None, None


class BluetoothService:
    """Scans in a loop, sends the device list, and signs users in."""

    def __init__(self):
        self.bus = BusClient("bluetooth", on_message=self.on_message)  # connection to the hub
        self.user = None  # the signed-in user
        self.auto = False  # registered phones sign in by themselves only on the phone sign-in screen (bt_auto)
        self.loop = None  # the asyncio loop
        self.rescan = None  # set to scan again at once

    def on_message(self, msg):
        """Handles hub messages."""
        if msg.get("type") == "user" and msg.get("state") == "signed_in":
            self.user = msg  # signed in another way (Face ID, guest): no phone sign-in on top of it
        if msg.get("type") != "command":
            return
        if msg.get("cmd") == "bt_auto":  # turn automatic sign-in on or off
            self.auto = bool(msg.get("on"))
        elif msg.get("cmd") == "bt_scan" and self.loop:  # scan again now
            self.loop.call_soon_threadsafe(self.rescan.set)
        elif msg.get("cmd") == "bt_choose" and msg.get("address"):  # the user pinched their phone
            device = {"name": msg.get("name") or "", "address": msg["address"].upper(), "rssi": msg.get("rssi"), "kind": msg.get("kind")}
            called = "".join(c for c in str(msg.get("as") or "") if c.isalnum() or c in " -_.").strip()[:20]
            self.sign_in(register(device, called), device)

    def sign_in(self, user, device):
        """Sends the sign-in message."""
        self.user = user
        print(f"[bluetooth] {user['name']} signed in with {device['name'] or device['address']}")
        self.bus.send({"type": "user", "state": "signed_in", "userId": user["userId"], "name": user["name"],
                       "device": device["name"] or device["address"], "rssi": device["rssi"]})

    async def run(self):
        """The scan loop."""
        self.loop = asyncio.get_running_loop()
        self.rescan = asyncio.Event()
        self.bus.start()  # connect to the hub
        print(f"[bluetooth] scanning every {SCAN_SECONDS + SCAN_PAUSE}s; registered users: "
              f"{[u.get('name') for u in load_users()] or 'none yet (choose your phone on the Welcome screen)'}")
        while True:
            try:
                devices = await find_phones()
            except Exception as exc:  # e.g. Bluetooth switched off: keep trying
                print(f"[bluetooth] scan failed: {exc}")
                devices = []
            users = load_users()
            for d in devices:  # mark devices that belong to a registered user
                d["userId"] = (owner(d, users) or {}).get("userId")
            self.bus.send({"type": "bt_scan", "devices": devices[:12], "registered": len(users)})  # send at most 12
            user, device = match(devices, users)
            # Sign-in only; the session is not ended when the phone stops being discoverable
            # (phones are only discoverable while their Bluetooth settings screen is open).
            if user and self.user is None and self.auto:
                self.sign_in(user, device)
            try:
                await asyncio.wait_for(self.rescan.wait(), timeout=SCAN_PAUSE)  # pause, unless a rescan is asked
            except asyncio.TimeoutError:
                pass
            self.rescan.clear()


def print_devices(devices):
    """Prints a numbered device list."""
    for i, d in enumerate(devices, 1):
        print(f"{i:2}. {d['name'] or '(no name)':32} {d['address']:20} {d['kind']:7} rssi {d['rssi']}")


if __name__ == "__main__":  # only when this file is run directly
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="replace")  # phone names can hold emoji, which would crash the service
    parser = argparse.ArgumentParser(description="NOVA Bluetooth sign-in service")
    parser.add_argument("--list", action="store_true", help="list nearby devices once and exit")
    args = parser.parse_args()
    try:
        if args.list:  # just list devices
            print("All devices Windows knows:")
            print_devices(asyncio.run(scan(8)))
            print("\nPhones that are really here (shown in NOVA):")
            print_devices(asyncio.run(find_phones(8)))
        else:
            asyncio.run(BluetoothService().run())
    except KeyboardInterrupt:  # Ctrl+C: stop quietly
        pass
