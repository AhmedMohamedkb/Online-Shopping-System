"""TCP client that connects a service to the NOVA hub.

Messages are JSON objects, one per line. Every message a service sends is passed on by the hub
to the web page and to all the other services.
"""
import json  # turns Python dictionaries into text and back
import socket  # network connection to the hub
import threading  # runs the receiving loop in the background
import time  # used to wait before reconnecting

HUB_HOST = "127.0.0.1"  # the hub runs on this same computer
HUB_PORT = 5050  # the hub's TCP port for Python services


class BusClient:  # the class every service uses to talk to the hub
    """One connection to the hub. Reconnects by itself if the hub is not running yet or goes away."""

    # the service gives its name and the function that receives messages
    def __init__(self, name, on_message=None, host=HUB_HOST, port=HUB_PORT):
        self.name = name  # the service's name, shown in the hub's log
        self.on_message = on_message  # function called for every message that arrives
        self.addr = (host, port)  # where the hub is
        self._sock = None  # the open connection (None while not connected)
        self._lock = threading.Lock()  # stops two threads from using the connection at the same time

    def start(self):  # called once by the service
        """Starts connecting and receiving in a background thread."""
        threading.Thread(target=self._run, name=f"bus-{self.name}", daemon=True).start()  # daemon: stops when the program ends

    def send(self, msg):  # called by the service to send a message
        """Sends one message to the hub. Returns False (and drops it) while the hub is unreachable."""
        data = (json.dumps(msg, separators=(",", ":")) + "\n").encode()  # message as compact JSON text + newline, as bytes
        with self._lock:  # only one thread may send at a time
            if self._sock is None:  # not connected
                return False  # the message was not sent
            try:
                self._sock.sendall(data)  # send all the bytes
                return True  # the message was sent
            except OSError:  # the connection broke
                self._close()  # drop the broken connection
                return False  # the message was not sent

    def _close(self):  # closes the connection
        """Closes the connection if it is open."""
        if self._sock is not None:  # there is a connection to close
            try:
                self._sock.close()  # close it
            except OSError:  # already closed: ignore
                pass  # nothing more to do
            self._sock = None  # mark as not connected

    def _run(self):  # runs in the background thread
        """Background loop: connect, read messages line by line, and reconnect when the connection drops."""
        while True:  # forever
            try:
                sock = socket.create_connection(self.addr, timeout=3)  # try to connect (give up after 3 s)
                sock.settimeout(None)  # once connected, wait for messages as long as needed
            except OSError:  # the hub did not answer
                time.sleep(2)  # hub not up yet: try again in 2 seconds
                continue  # go back and try to connect
            with self._lock:  # nobody may send while the connection is being changed
                self._sock = sock  # save the connection so send() can use it
            print(f"[{self.name}] connected to hub {self.addr[0]}:{self.addr[1]}")  # say that we are connected
            self.send({"type": "hello", "name": self.name})  # tell the hub who we are
            try:
                for line in sock.makefile("r", encoding="utf-8"):  # read the connection one text line at a time
                    line = line.strip()  # remove spaces and the newline
                    if not line:  # skip empty lines
                        continue  # go to the next line
                    try:
                        msg = json.loads(line)  # text -> dictionary
                    except json.JSONDecodeError:  # not valid JSON: skip it
                        continue  # go to the next line
                    if self.on_message:  # pass the message to the service
                        self.on_message(msg)  # call the service's own function
            except OSError:  # connection lost while reading
                pass  # leave the reading loop
            with self._lock:  # nobody may send while the connection is being closed
                self._close()  # clean up the old connection
            print(f"[{self.name}] lost hub connection, reconnecting…")  # say that the connection is gone
            time.sleep(1)  # wait a second, then connect again
