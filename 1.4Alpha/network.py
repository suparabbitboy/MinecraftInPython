"""OpenMine multiplayer networking.

The host is authoritative for world edits. TCP packets use a four-byte length
prefix; LAN discovery uses UDP broadcasts. Network threads never call renderer
methods and expose received changes through NetworkManager.poll_events().
"""
from __future__ import annotations

import base64
import json
import math
import os
import queue
import socket
import struct
import threading
import time
import uuid
import zlib

DEFAULT_PORT = 25565
DISCOVERY_PORT = 25566
MAX_PLAYERS = 8
MAX_PACKET_SIZE = 2 * 1024 * 1024
PROTOCOL_VERSION = 2
DISCOVERY_INTERVAL = 2.0
CONNECTION_TIMEOUT = 8.0


def get_local_ip():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        sock.close()


def encode_packet(data):
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).encode("utf-8")
    if len(payload) > MAX_PACKET_SIZE:
        raise ValueError("Packet too large")
    return struct.pack("!I", len(payload)) + payload


def decode_packet(data):
    return json.loads(data.decode("utf-8"))


def receive_exact(sock, size):
    result = bytearray()
    while len(result) < size:
        chunk = sock.recv(size - len(result))
        if not chunk:
            raise ConnectionError("Connection closed by remote host")
        result.extend(chunk)
    return bytes(result)


def receive_packet(sock):
    length = struct.unpack("!I", receive_exact(sock, 4))[0]
    if length <= 0 or length > MAX_PACKET_SIZE:
        raise ValueError("Invalid packet length")
    return decode_packet(receive_exact(sock, length))


def send_packet(sock, data, lock=None):
    packet = encode_packet(data)
    if lock is None:
        sock.sendall(packet)
    else:
        with lock:
            sock.sendall(packet)


class ServerEntry:
    def __init__(self, name, address, port=DEFAULT_PORT):
        self.name, self.address, self.port = str(name), str(address), int(port)
        self.status, self.players, self.max_players, self.ping = "Unknown", 0, MAX_PLAYERS, -1

    def to_dict(self):
        return {"name": self.name, "address": self.address, "port": self.port}

    @classmethod
    def from_dict(cls, data):
        return cls(data["name"], data["address"], data.get("port", DEFAULT_PORT))


class ServerList:
    def __init__(self, path="servers.json"):
        self.path = path
        self.servers = []
        self.load()

    def add(self, name, address, port=DEFAULT_PORT):
        entry = ServerEntry(name, address, port)
        self.servers.append(entry)
        self.save()
        return entry

    def remove(self, index):
        if 0 <= index < len(self.servers):
            self.servers.pop(index)
            self.save()

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                self.servers = [ServerEntry.from_dict(x) for x in json.load(f)]
        except (OSError, ValueError, KeyError, TypeError):
            self.servers = []

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump([s.to_dict() for s in self.servers], f, indent=2)
        except OSError as exc:
            print("Could not save server list:", exc)


class LANDiscovery:
    def __init__(self):
        self.servers = {}
        self.running = False
        self.socket = None
        self.thread = None
        self.lock = threading.Lock()

    def start(self):
        if self.running:
            return
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        try:
            sock.bind(("", DISCOVERY_PORT))
        except OSError:
            sock.close()
            raise
        sock.settimeout(0.5)
        self.socket, self.running = sock, True
        self.thread = threading.Thread(target=self._listen, daemon=True)
        self.thread.start()
        self.broadcast()

    def broadcast(self):
        if self.socket:
            try:
                self.socket.sendto(json.dumps({"type": "DISCOVER", "protocol": PROTOCOL_VERSION}).encode(),
                                   ("255.255.255.255", DISCOVERY_PORT))
            except OSError:
                pass

    def _listen(self):
        while self.running and self.socket:
            try:
                raw, address = self.socket.recvfrom(4096)
                msg = json.loads(raw.decode("utf-8"))
                if msg.get("type") == "ANNOUNCE" and msg.get("protocol") == PROTOCOL_VERSION:
                    with self.lock:
                        self.servers[address[0]] = {
                            "name": str(msg.get("name", "LAN World")), "address": address[0],
                            "port": int(msg.get("port", DEFAULT_PORT)),
                            "players": int(msg.get("players", 0)),
                            "max_players": int(msg.get("max_players", MAX_PLAYERS)),
                        }
            except socket.timeout:
                continue
            except (OSError, ValueError, TypeError):
                continue

    def get_servers(self):
        with self.lock:
            return list(self.servers.values())

    def stop(self):
        self.running = False
        if self.socket:
            try:
                self.socket.close()
            except OSError:
                pass
            self.socket = None
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1)
        self.thread = None
        with self.lock:
            self.servers.clear()


class MultiplayerServer:
    """Authoritative TCP server for one WorldManager instance."""
    def __init__(self, world_manager, name="OpenMine Server", port=DEFAULT_PORT):
        self.world, self.name, self.port = world_manager, str(name), int(port)
        self.running = False
        self.socket = None
        self.clients = {}
        self.lock = threading.RLock()
        self.server_id = str(uuid.uuid4())
        self.host_state = {"id": "host", "name": "Host", "position": [0.0, 30.0, 0.0], "rotation": [0.0, 0.0]}
        self.events = queue.Queue()
        self.accept_thread = self.announce_thread = None

    def start(self):
        if self.running:
            return True
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("0.0.0.0", self.port))
            sock.listen(MAX_PLAYERS)
            sock.settimeout(0.5)
        except OSError as exc:
            print("Server startup failed:", exc)
            sock.close()
            return False
        self.socket, self.running = sock, True
        # Port 0 requests an available ephemeral port; always publish the actual port.
        self.port = int(sock.getsockname()[1])
        self.accept_thread = threading.Thread(target=self._accept_clients, daemon=True)
        self.announce_thread = threading.Thread(target=self._announce_lan, daemon=True)
        self.accept_thread.start()
        self.announce_thread.start()
        print(f"OpenMine server listening on {self.port}")
        return True

    def _accept_clients(self):
        while self.running:
            try:
                client, address = self.socket.accept()
                with self.lock:
                    full = len(self.clients) >= MAX_PLAYERS
                if full:
                    try:
                        send_packet(client, {"type": "REJECT", "reason": "Server is full."})
                    except OSError:
                        pass
                    client.close()
                    continue
                threading.Thread(target=self._handle_client, args=(client, address), daemon=True).start()
            except socket.timeout:
                continue
            except OSError:
                break

    def _announce_lan(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        while self.running:
            with self.lock:
                count = len(self.clients)
            msg = {"type": "ANNOUNCE", "protocol": PROTOCOL_VERSION, "name": self.name,
                   "port": self.port, "players": count, "max_players": MAX_PLAYERS}
            try:
                sock.sendto(json.dumps(msg).encode(), ("255.255.255.255", DISCOVERY_PORT))
            except OSError:
                pass
            time.sleep(DISCOVERY_INTERVAL)
        sock.close()

    def _handle_client(self, client, address):
        player_id = str(uuid.uuid4())
        send_lock = threading.Lock()
        registered = False
        try:
            client.settimeout(CONNECTION_TIMEOUT)
            request = receive_packet(client)
            if request.get("type") != "JOIN":
                return
            if request.get("protocol") != PROTOCOL_VERSION:
                send_packet(client, {"type": "REJECT", "reason": "Incompatible game protocol."}, send_lock)
                return
            name = str(request.get("name", "Player"))[:24].strip() or "Player"
            with self.lock:
                if len(self.clients) >= MAX_PLAYERS:
                    send_packet(client, {"type": "REJECT", "reason": "Server is full."}, send_lock)
                    return
                self.clients[player_id] = {"socket": client, "send_lock": send_lock, "address": address,
                                           "name": name, "position": [0.0, 30.0, 0.0], "rotation": [0.0, 0.0]}
                registered = True
            client.settimeout(None)
            send_packet(client, {"type": "WELCOME", "player_id": player_id, "server_name": self.name,
                                 "players": self.get_players(),
                                 "world": {"name": self.world.name,
                                           "size": [self.world.size_x, self.world.size_y, self.world.size_z],
                                           "chunk_size": self.world.chunk_size,
                                           "spawn": self.world.get_spawn_position().tolist(),
                                           "day_time": float(self.world.day_time)}}, send_lock)
            joined = {"id": player_id, "name": name, "position": [0.0, 30.0, 0.0], "rotation": [0.0, 0.0]}
            self.broadcast({"type": "PLAYER_JOINED", "player": joined}, exclude=player_id)
            self.events.put({"type": "PLAYER_JOINED", "player": joined})
            self._send_world_snapshot(client, send_lock)
            self._client_loop(player_id)
        except (OSError, ValueError, ConnectionError, TypeError) as exc:
            if self.running:
                print("Client connection ended:", exc)
        finally:
            if registered:
                self._remove_client(player_id)
            try:
                client.close()
            except OSError:
                pass

    def _send_world_snapshot(self, client, send_lock):
        """Send compact compressed chunk payloads; no giant monolithic packet."""
        if not self.world.chunks:
            self.world.build_chunk_index()
        keys = list(self.world.chunks.keys())
        send_packet(client, {"type": "WORLD_BEGIN", "chunks": len(keys)}, send_lock)
        for cx, cz in keys:
            if not self.running:
                return
            chunk = self.world.chunks[(cx, cz)]
            raw = chunk.tobytes(order="C")
            packed = base64.b64encode(zlib.compress(raw, 6)).decode("ascii")
            send_packet(client, {"type": "CHUNK_DATA", "cx": cx, "cz": cz,
                                 "shape": list(chunk.shape), "data": packed}, send_lock)
        send_packet(client, {"type": "WORLD_READY"}, send_lock)

    def _client_loop(self, player_id):
        with self.lock:
            info = self.clients.get(player_id)
        if not info:
            return
        sock = info["socket"]
        while self.running:
            packet = receive_packet(sock)
            kind = packet.get("type")
            if kind == "POSITION":
                pos, rot = packet.get("position"), packet.get("rotation")
                if not (isinstance(pos, list) and len(pos) == 3 and isinstance(rot, list) and len(rot) == 2):
                    continue
                try:
                    pos = [float(v) for v in pos]
                    rot = [float(v) for v in rot]
                    if not all(math.isfinite(v) for v in pos + rot):
                        continue
                except (TypeError, ValueError):
                    continue
                with self.lock:
                    if player_id not in self.clients:
                        return
                    self.clients[player_id]["position"] = pos
                    self.clients[player_id]["rotation"] = rot
                self.broadcast({"type": "PLAYER_POSITION", "id": player_id, "position": pos, "rotation": rot}, exclude=player_id)
            elif kind == "CHAT":
                message = str(packet.get("message", ""))[:256].strip()
                if message:
                    chat_event = {"type": "CHAT", "id": player_id, "name": info["name"], "message": message}
                    self.events.put(chat_event)
                    self.broadcast(chat_event)
            elif kind == "BLOCK_SET":
                try:
                    x, y, z, block_id = (int(packet[k]) for k in ("x", "y", "z", "block_id"))
                except (KeyError, TypeError, ValueError):
                    continue
                if block_id < 0 or block_id > 255:
                    continue
                if self.world.set_block(x, y, z, block_id):
                    changed = {"type": "BLOCK_CHANGED", "x": x, "y": y, "z": z, "block_id": block_id}
                    self.events.put(changed)
                    self.broadcast(changed)
            elif kind == "PING":
                self._send_to(player_id, {"type": "PONG", "time": packet.get("time")})

    def get_players(self):
        with self.lock:
            players = [{"id": pid, "name": d["name"], "position": list(d["position"]),
                        "rotation": list(d["rotation"])} for pid, d in self.clients.items()]
            players.append({**self.host_state, "position": list(self.host_state["position"]),
                            "rotation": list(self.host_state["rotation"])})
            return players

    def _send_to(self, player_id, packet):
        with self.lock:
            data = self.clients.get(player_id)
        if not data:
            return
        try:
            send_packet(data["socket"], packet, data["send_lock"])
        except OSError:
            self._remove_client(player_id)

    def broadcast(self, packet, exclude=None):
        with self.lock:
            clients = list(self.clients.items())
        dead = []
        for pid, data in clients:
            if pid == exclude:
                continue
            try:
                send_packet(data["socket"], packet, data["send_lock"])
            except OSError:
                dead.append(pid)
        for pid in dead:
            self._remove_client(pid)

    def _remove_client(self, player_id):
        with self.lock:
            data = self.clients.pop(player_id, None)
        if data:
            try:
                data["socket"].shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                data["socket"].close()
            except OSError:
                pass
            left = {"type": "PLAYER_LEFT", "id": player_id}
            self.events.put(left)
            self.broadcast(left)

    def stop(self):
        if not self.running:
            return
        self.running = False
        with self.lock:
            ids = list(self.clients)
        for pid in ids:
            self._remove_client(pid)
        if self.socket:
            try:
                self.socket.close()
            except OSError:
                pass
            self.socket = None
        for thread in (self.accept_thread, self.announce_thread):
            if thread and thread.is_alive() and thread is not threading.current_thread():
                thread.join(timeout=1)
        print("OpenMine server stopped")


class NetworkManager:
    """Client/host facade. poll_events() is consumed by the game thread."""
    def __init__(self, player_name="Player"):
        self.player_name = str(player_name)[:24]
        self.client_socket = None
        self.client_send_lock = threading.Lock()
        self.receive_thread = None
        self.running = False
        self.connected = False
        self.is_host = False
        self.player_id = None
        self.server_name = None
        self.server = None
        self.events = queue.Queue()
        self.remote_players = {}
        self.discovery = LANDiscovery()

    def start_discovery(self):
        if not self.discovery.running:
            self.discovery.start()

    def get_lan_servers(self):
        return self.discovery.get_servers()

    def connect(self, address, port=DEFAULT_PORT, player_name=None, timeout=CONNECTION_TIMEOUT):
        if self.connected:
            self.disconnect()
        address = str(address).strip()
        if ":" in address and address.count(":") == 1 and port == DEFAULT_PORT:
            host, maybe_port = address.rsplit(":", 1)
            if maybe_port.isdigit():
                address, port = host, int(maybe_port)
        sock = socket.create_connection((address, int(port)), timeout=timeout)
        sock.settimeout(timeout)
        send_packet(sock, {"type": "JOIN", "protocol": PROTOCOL_VERSION,
                           "name": (player_name or self.player_name)[:24]})
        response = receive_packet(sock)
        if response.get("type") == "REJECT":
            sock.close()
            raise ConnectionError(response.get("reason", "Connection rejected"))
        if response.get("type") != "WELCOME":
            sock.close()
            raise ConnectionError("Invalid server handshake")
        self.client_socket = sock
        self.client_socket.settimeout(None)
        self.player_id = response["player_id"]
        self.server_name = response.get("server_name", "Server")
        self.remote_players = {p["id"]: p for p in response.get("players", []) if p.get("id") != self.player_id}
        self.connected = self.running = True
        self.is_host = False
        self.events.put({"type": "CONNECTED", "welcome": response})
        self.receive_thread = threading.Thread(target=self._receive_loop, daemon=True)
        self.receive_thread.start()
        return response

    def host(self, world_manager, name=None, port=DEFAULT_PORT):
        if self.connected:
            self.disconnect()
        self.server = MultiplayerServer(world_manager, name or world_manager.name, port)
        if not self.server.start():
            # A busy default port should not make Open to LAN fail outright.
            if int(port) == DEFAULT_PORT:
                self.server = MultiplayerServer(world_manager, name or world_manager.name, 0)
                if not self.server.start():
                    self.server = None
                    raise OSError("Could not start a LAN server on the default or an available port.")
            else:
                self.server = None
                raise OSError(f"Could not start server on port {port}")
        self.connected = self.running = self.is_host = True
        self.player_id = "host"
        self.server_name = self.server.name
        self.server.host_state["name"] = self.player_name
        return {"address": get_local_ip(), "port": self.server.port}

    def _receive_loop(self):
        try:
            while self.running and self.client_socket:
                packet = receive_packet(self.client_socket)
                kind = packet.get("type")
                if kind == "PLAYER_POSITION":
                    player = self.remote_players.get(packet["id"], {"id": packet["id"], "name": "Player"})
                    player.update(position=packet.get("position", player.get("position")),
                                  rotation=packet.get("rotation", player.get("rotation")))
                    self.remote_players[packet["id"]] = player
                elif kind == "PLAYER_JOINED":
                    player = packet.get("player", {})
                    if player.get("id"):
                        self.remote_players[player["id"]] = player
                elif kind == "PLAYER_LEFT":
                    self.remote_players.pop(packet.get("id"), None)
                self.events.put(packet)
        except (OSError, ValueError, ConnectionError) as exc:
            if self.running:
                self.events.put({"type": "DISCONNECTED", "reason": str(exc)})
        finally:
            self.running = False
            self.connected = False

    def poll_events(self, limit=500):
        result = []
        if self.is_host and self.server:
            for _ in range(limit):
                try:
                    result.append(self.server.events.get_nowait())
                except queue.Empty:
                    break
        for _ in range(max(0, limit - len(result))):
            try:
                result.append(self.events.get_nowait())
            except queue.Empty:
                break
        return result

    def send(self, packet):
        if not self.connected:
            return False
        if self.is_host:
            return False
        try:
            send_packet(self.client_socket, packet, self.client_send_lock)
            return True
        except OSError as exc:
            self.events.put({"type": "DISCONNECTED", "reason": str(exc)})
            return False

    def send_position(self, position, rotation):
        packet = {"type": "POSITION", "position": [float(v) for v in position],
                  "rotation": [float(v) for v in rotation]}
        if self.is_host and self.server:
            # The host is local; broadcast the host state to connected clients.
            self.server.host_state["position"] = packet["position"]
            self.server.host_state["rotation"] = packet["rotation"]
            self.server.broadcast({"type": "PLAYER_POSITION", "id": "host",
                                   "position": packet["position"], "rotation": packet["rotation"]})
            return True
        return self.send(packet)

    def send_chat(self, message):
        message = str(message).strip()[:256]
        if not message:
            return False
        if self.is_host and self.server:
            self.server.broadcast({"type": "CHAT", "id": "host", "name": self.player_name, "message": message})
            self.events.put({"type": "CHAT", "id": "host", "name": self.player_name, "message": message})
            return True
        return self.send({"type": "CHAT", "message": message})

    def set_block(self, x, y, z, block_id):
        packet = {"type": "BLOCK_SET", "x": int(x), "y": int(y), "z": int(z), "block_id": int(block_id)}
        if self.is_host and self.server:
            if self.server.world.set_block(packet["x"], packet["y"], packet["z"], packet["block_id"]):
                self.server.broadcast({"type": "BLOCK_CHANGED", **{k: packet[k] for k in ("x", "y", "z", "block_id")}})
                return True
            return False
        return self.send(packet)

    def disconnect(self):
        self.running = False
        self.connected = False
        if self.server:
            self.server.stop()
            self.server = None
        if self.client_socket:
            try:
                self.client_socket.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                self.client_socket.close()
            except OSError:
                pass
            self.client_socket = None
        if self.receive_thread and self.receive_thread.is_alive() and self.receive_thread is not threading.current_thread():
            self.receive_thread.join(timeout=1)
        self.receive_thread = None
        self.remote_players.clear()
        self.player_id = None
        self.is_host = False

    def close(self):
        self.disconnect()
        self.discovery.stop()
