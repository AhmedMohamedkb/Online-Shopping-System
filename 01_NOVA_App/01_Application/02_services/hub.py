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

from websockets.asyncio.server import serve  # the WebSocket server for the browser

from paths import INTERFACE  # the folder of the web page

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


class WsClient:
    """The browser page connected over WebSocket."""

    def __init__(self, ws):
        self.ws = ws  # the WebSocket connection
        self.name = "web"  # name shown in the log

    async def send(self, text):
        await self.ws.send(text)  # one WebSocket message per hub message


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
            print(f"[hub] {sender.name} -> {json.dumps(msg)[:160]}")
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
            print("[hub] web interface disconnected")


def serve_web():
    """Starts the web server for the page in a background thread."""

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):  # do not print every file request
            pass

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")  # the browser always loads the newest files
            super().end_headers()

    handler = functools.partial(QuietHandler, directory=str(WEB_DIR))  # serve files from the interface folder
    server = http.server.ThreadingHTTPServer(("127.0.0.1", HTTP_PORT), handler)  # only reachable from this computer
    threading.Thread(target=server.serve_forever, daemon=True).start()  # run it in the background


async def main():
    hub = Hub()
    serve_web()  # start the web page server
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
