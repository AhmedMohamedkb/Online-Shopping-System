"""NOVA hub: the message center that connects every part of the project.

- TCP server (port 5050): the Python services connect here and send JSON lines.
- WebSocket server (port 8765): the browser page connects here.
- HTTP server (port 8000): sends the web page files to the browser.

Every message from one part is passed on to all the other parts (publish / subscribe).
"""
import asyncio  # runs many connections at once in one thread
import functools  # used to give the web server its folder
import http.server  # the simple built-in web server
import json  # turns messages into text and back
import threading  # runs the web server in the background
from urllib.parse import parse_qsl, unquote, urlsplit  # reads web addresses

from websockets.asyncio.server import serve  # the WebSocket server for the browser

from paths import INTERFACE  # the folder of the web page
from store import Store, StoreError, handle  # products, stock and orders

TCP_PORT = 5050  # port for the Python services
WS_PORT = 8765  # port for the browser's WebSocket
HTTP_PORT = 8000  # port for the web page
WEB_DIR = INTERFACE  # the folder the web server sends files from

# The newest message of these types is sent again to anyone who connects later,
# so a refreshed browser knows at once who is signed in and whether the camera is on.
STICKY = {"user", "camera", "hand", "bt_scan", "context"}
QUIET = {"frame", "scan", "gaze", "tryon"}  # very frequent messages that are not printed


class TcpClient:
    """A Python service connected over TCP."""

    def __init__(self, writer):
        self.writer = writer  # used to send text to this service
        self.name = "tcp?"  # real name arrives in its "hello" message

    async def send(self, text):
        self.writer.write(text.encode() + b"\n")  # send the message and a newline
        await self.writer.drain()  # wait until it has been sent


SKIPPABLE = tuple('{"type":"%s"' % k for k in ("frame", "scan", "gaze", "tryon"))  # messages that may be skipped for a slow page


class WsClient:
    """The browser page connected over WebSocket. Its messages wait in a queue, so a page that is busy (a dialog is
    open, the tab sleeps) never holds up the hub, the camera or the other services."""

    BEHIND = 30  # this many messages waiting: camera pictures are skipped until the page catches up

    def __init__(self, ws):
        self.ws = ws  # the WebSocket connection
        self.name = "web"  # name shown in the log
        self.queue = asyncio.Queue()  # messages not sent yet
        self.task = asyncio.get_running_loop().create_task(self._pump())

    async def send(self, text):
        if self.queue.qsize() > self.BEHIND and text.startswith(SKIPPABLE):
            return  # an old picture is worthless: the newest one follows
        self.queue.put_nowait(text)

    async def _pump(self):
        try:
            while True:
                await self.ws.send(await self.queue.get())  # one WebSocket message per hub message, in order
        except Exception:  # the page is gone
            pass


class Hub:
    """Keeps the list of connected parts and passes every message on."""

    def __init__(self):
        self.clients = set()  # everyone connected right now
        self.last = {}  # newest message of each STICKY type

    async def publish(self, msg, sender):
        """Sends one message to every client except the one that sent it."""
        kind = msg.get("type")  # the message type, for example "gesture"
        if kind == "hello":  # a service says its name
            sender.name = msg.get("name", sender.name)  # remember the name
            print(f"[hub] {sender.name} joined")
            return  # "hello" is not passed on
        if kind in STICKY:  # keep it for clients that join later
            self.last[kind] = msg
        if kind not in QUIET:  # print it, unless it is too frequent
            print(f"[hub] {sender.name if sender else 'store'} -> {json.dumps(msg)[:160]}")
        text = json.dumps(msg, separators=(",", ":"))  # turn it into compact text once
        for client in list(self.clients):  # copy of the list, because it may change while we send
            if client is sender:  # do not send it back to the sender
                continue
            try:
                await client.send(text)
            except Exception:  # the client is gone: remove it
                self.clients.discard(client)

    async def welcome(self, client):
        """Adds a new client and sends it the newest sticky messages."""
        self.clients.add(client)
        for msg in self.last.values():
            await client.send(json.dumps(msg, separators=(",", ":")))

    async def handle_tcp(self, reader, writer):
        """Runs for each connected Python service until it disconnects."""
        client = TcpClient(writer)
        await self.welcome(client)
        try:
            while line := await reader.readline():  # read one line at a time; an empty line means closed
                try:
                    msg = json.loads(line)  # text -> dictionary
                except json.JSONDecodeError:  # not JSON: skip
                    continue
                await self.publish(msg, client)  # pass it on to everyone else
        except (ConnectionError, asyncio.IncompleteReadError):  # the service disconnected badly
            pass
        finally:  # the service is gone
            self.clients.discard(client)
            print(f"[hub] {client.name} left")
            writer.close()
            if client.name == "gesture":  # the camera stops when the gesture service stops
                await self.publish({"type": "camera", "state": "off"}, client)  # tell the page the camera is off
                await self.publish({"type": "hand", "state": "none"}, client)  # and that no hand is seen

    async def handle_ws(self, ws):
        """Runs for the browser page until it disconnects."""
        client = WsClient(ws)
        await self.welcome(client)
        print("[hub] web interface connected")
        try:
            async for text in ws:  # every message the page sends
                try:
                    msg = json.loads(text)
                except json.JSONDecodeError:
                    continue
                await self.publish(msg, client)
        except Exception:  # page closed or refreshed
            pass
        finally:
            self.clients.discard(client)
            client.task.cancel()
            print("[hub] web interface disconnected")


def serve_web(hub, loop):
    """Starts the web server for the page in a background thread. /api/ is the store: products, stock and orders."""
    store = Store()

    class Handler(http.server.SimpleHTTPRequestHandler):
        """Sends the page's files without printing every request, and answers /api/."""

        def log_message(self, *args):
            pass

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")  # always the newest files
            super().end_headers()

        def do_GET(self):
            self.api("GET") if self.path.startswith("/api/") else super().do_GET()

        def do_POST(self):
            self.api("POST")

        def do_PUT(self):
            self.api("PUT")

        def do_DELETE(self):
            self.api("DELETE")

        def api(self, method):
            """One store request. Only this computer's own pages may ask: another website cannot send the X-NOVA header."""
            url = urlsplit(self.path)
            own = self.headers.get("Host", "").split(":")[0] in ("localhost", "127.0.0.1")
            size = int(self.headers.get("Content-Length") or 0)
            if not own or (method != "GET" and not self.headers.get("X-NOVA")):
                return self.answer(403, {"error": "Not allowed."})
            if size > 26_000_000:
                self.close_connection = True
                return self.answer(413, {"error": "The file is too big."})
            body = self.rfile.read(size)
            try:
                result, changed = handle(store, method, unquote(url.path), dict(parse_qsl(url.query)), body)
            except (StoreError, json.JSONDecodeError) as exc:
                return self.answer(400, {"error": str(exc)})
            except Exception as exc:  # a broken request must not stop the store
                print(f"[store] {type(exc).__name__}: {exc}")
                return self.answer(500, {"error": "The store could not do that."})
            self.answer(200, result)
            if changed:  # the page and the services load the products again
                asyncio.run_coroutine_threadsafe(hub.publish({"type": "catalog"}, None), loop)

        def answer(self, status, data):
            """Sends JSON."""
            text = json.dumps(data, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(text)))
            self.end_headers()
            self.wfile.write(text)

    handler = functools.partial(Handler, directory=str(WEB_DIR))  # serve files from this folder
    server = http.server.ThreadingHTTPServer(("127.0.0.1", HTTP_PORT), handler)  # only reachable from this computer
    threading.Thread(target=server.serve_forever, daemon=True).start()


async def main():
    hub = Hub()
    serve_web(hub, asyncio.get_running_loop())  # the page and the store
    tcp = await asyncio.start_server(hub.handle_tcp, "127.0.0.1", TCP_PORT)  # start the TCP server for services
    async with serve(hub.handle_ws, "127.0.0.1", WS_PORT):  # start the WebSocket server for the page
        print(f"[hub] services: tcp://127.0.0.1:{TCP_PORT}  web socket: ws://127.0.0.1:{WS_PORT}")
        print(f"[hub] interface: http://localhost:{HTTP_PORT}")
        async with tcp:
            await tcp.serve_forever()  # keep running until the program is stopped


if __name__ == "__main__":  # only when this file is run directly
    try:
        asyncio.run(main())
    except KeyboardInterrupt:  # Ctrl+C: stop quietly
        pass
