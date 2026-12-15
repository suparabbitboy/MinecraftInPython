"""OpenMine game entry point: menus, world lifecycle, gameplay and multiplayer."""
import math
import os
import sys
import time
import traceback

import moderngl
import numpy as np
import pygame

from menus import MenuManager
from network import NetworkManager, ServerEntry, ServerList, DEFAULT_PORT
from player import Player
from world import WorldManager, BLOCKS

WIDTH, HEIGHT = 1280, 720
FPS = 60
SAVE_DIRECTORY = "saves"
PLAYER_NAME = os.environ.get("OPENMINE_PLAYER", "Player")[:24]

UI_VERTEX = """#version 330
in vec2 in_vert;
out vec2 uv;
void main() {
    uv = in_vert * 0.5 + 0.5;
    gl_Position = vec4(in_vert, 0.0, 1.0);
}
"""
UI_FRAGMENT = """#version 330
uniform sampler2D ui_texture;
in vec2 uv;
out vec4 fragColor;
void main() { fragColor = texture(ui_texture, uv); }
"""


class UIRenderer:
    def __init__(self, ctx):
        self.ctx = ctx
        self.program = ctx.program(vertex_shader=UI_VERTEX, fragment_shader=UI_FRAGMENT)
        vertices = np.array([-1, -1, 1, -1, -1, 1, 1, 1], dtype="f4")
        self.vbo = ctx.buffer(vertices)
        self.vao = ctx.simple_vertex_array(self.program, self.vbo, "in_vert")
        self.texture = ctx.texture((WIDTH, HEIGHT), 4)
        self.texture.filter = (moderngl.NEAREST, moderngl.NEAREST)
        self.texture.repeat_x = False
        self.texture.repeat_y = False
        self.program["ui_texture"].value = 0

    def draw(self, surface):
        self.texture.write(pygame.image.tostring(surface, "RGBA", True))
        self.texture.use(location=0)
        self.ctx.disable(moderngl.DEPTH_TEST)
        self.ctx.enable(moderngl.BLEND)
        self.ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA)
        self.vao.render(moderngl.TRIANGLE_STRIP)
        self.ctx.disable(moderngl.BLEND)
        self.ctx.enable(moderngl.DEPTH_TEST)

    def release(self):
        for obj in (self.texture, self.vao, self.vbo, self.program):
            try:
                obj.release()
            except Exception:
                pass


class OpenMineGame:
    def __init__(self):
        os.makedirs(SAVE_DIRECTORY, exist_ok=True)
        pygame.init()
        pygame.display.set_caption("OpenMine")
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_DOUBLEBUFFER, 1)
        pygame.display.set_mode((WIDTH, HEIGHT), pygame.OPENGL | pygame.DOUBLEBUF)
        self.ctx = moderngl.create_context()
        self.ctx.enable(moderngl.DEPTH_TEST)
        self.ui_renderer = UIRenderer(self.ctx)
        self.clock = pygame.time.Clock()
        self.ui_surface = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.font = pygame.font.SysFont("Arial", 20)
        self.small_font = pygame.font.SysFont("Arial", 15)

        self.network = NetworkManager(PLAYER_NAME)
        self.server_list = []
        self.world = None
        self.player = None
        self.world_is_remote = False
        self.menu_surface = pygame.Surface((WIDTH, HEIGHT))
        self.menu = MenuManager(
            self.menu_surface,
            on_create_world=self.create_world,
            on_load_world=self.load_world,
            on_join_server=self.join_server,
            on_save=self.save_world,
            on_quit=self.request_quit,
            on_resume=self.resume_game,
            on_open_to_lan=self.open_world_to_lan,
            on_options_changed=self.apply_options,
        )
        self.menu.refresh_worlds()
        self.saved_servers = ServerList()
        self.menu.set_servers([entry.to_dict() for entry in self.saved_servers.servers], [])
        self._server_signature = tuple((x.name, x.address, x.port) for x in self.saved_servers.servers)
        self.running = True
        self.chat_lines = []
        self.chat_input = None
        self.last_position_send = 0.0
        self.last_lan_refresh = 0.0
        self.last_block_action = 0.0
        self.selected_slot = 0
        self.hotbar = [1, 2, 3, 4, 5, 6, 7, 8, 9]
        self.status = ""
        self.world_chunks_received = 0
        self.world_chunks_total = 0
        self.menu_recovery_menu = None

    # ---------------------------- loading and menu callbacks -----------------
    def show_loading_screen(self, message, progress=None):
        self.ctx.clear(0.04, 0.04, 0.04)
        self.menu_surface.fill((35, 35, 35))
        tile = self.menu.dirt_texture
        if tile is not None:
            tile = pygame.transform.scale(tile, (48, 48))
            for x in range(0, WIDTH, 48):
                for y in range(0, HEIGHT, 48):
                    self.menu_surface.blit(tile, (x, y))
            shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            shade.fill((0, 0, 0, 115))
            self.menu_surface.blit(shade, (0, 0))
        title = self.font.render("Loading World", True, (255, 255, 255))
        self.menu_surface.blit(title, title.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 48)))
        label = self.small_font.render(str(message), True, (225, 225, 225))
        self.menu_surface.blit(label, label.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 2)))
        bar = pygame.Rect(WIDTH // 2 - 220, HEIGHT // 2 + 34, 440, 18)
        pygame.draw.rect(self.menu_surface, (15, 15, 15), bar)
        pygame.draw.rect(self.menu_surface, (185, 185, 185), bar, 2)
        if progress is not None:
            fill = bar.copy()
            fill.width = max(0, min(bar.width, int(bar.width * progress)))
            pygame.draw.rect(self.menu_surface, (170, 170, 170), fill.inflate(-4, -4))
        self.ui_renderer.draw(self.menu_surface)
        pygame.display.flip()
        pygame.event.pump()

    def resume_game(self):
        self._lock_mouse(True)

    def apply_options(self, options):
        if self.player:
            self.player.fov = float(options.get("fov", self.player.fov))
        sensitivity = max(0.0005, min(0.006, float(options.get("mouse_sensitivity", 50)) / 50 * 0.0025))
        if self.player:
            self.player.mouse_sensitivity = sensitivity
        # The fullscreen toggle is retained in settings; changing an active
        # OpenGL display mode requires rebuilding the ModernGL context and is
        # deliberately deferred until a dedicated display-reset path exists.

    def open_world_to_lan(self):
        if not self.world:
            raise RuntimeError("There is no singleplayer world to open.")
        if self.network.is_host and self.network.server:
            return f"Already open to LAN on port {self.network.server.port}."
        if self.network.connected:
            raise RuntimeError("Disconnect from the current server before hosting.")
        try:
            info = self.network.host(self.world, name=self.world.name)
        except OSError as exc:
            raise RuntimeError(f"Could not start LAN server: {exc}") from exc
        return f"LAN game hosted on {info['address']}:{info['port']}"

    # ---------------------------- world lifecycle ----------------------------
    def create_world(self, name, seed="", host_server=False):
        self._close_world()
        self.show_loading_screen("Preparing world...", 0.02)
        world = WorldManager(name=name, multiplayer=bool(host_server))
        world.progress_callback = lambda value, text: self.show_loading_screen(text, value)
        world.create()
        world.progress_callback = None
        self.world = world
        self.world_is_remote = False
        self.player = Player(world)
        self.player.position = world.get_spawn_position()
        if host_server:
            try:
                self.network.host(world, name=name)
                self.chat_lines.append(("Server", f"Hosting on {self.network.server.port}"))
            except OSError as exc:
                self.status = f"Could not host: {exc}"
                self.menu.current_menu = "create_server"
                self.menu.status_message = self.status
                self.menu_recovery_menu = "create_server"
                return
        self._lock_mouse(True)

    def load_world(self, entry):
        self._close_world()
        name = entry.get("name", "World")
        self.show_loading_screen("Loading saved world...", 0.02)
        world = WorldManager(name=name)
        world.progress_callback = lambda value, text: self.show_loading_screen(text, value)
        loaded = world.load()
        world.progress_callback = None
        if not loaded:
            self.menu.status_message = "Could not load that world."
            self.menu_recovery_menu = "worlds"
            return
        self.world = world
        self.world_is_remote = False
        self.player = Player(world)
        player_file = os.path.join(world.world_dir, "player.json")
        try:
            import json
            with open(player_file, "r", encoding="utf-8") as f:
                self.player.load_save_data(json.load(f))
        except (OSError, ValueError, KeyError, TypeError):
            self.player.position = world.get_spawn_position()
        self._lock_mouse(True)

    def join_server(self, entry):
        address = str(entry.get("address", "")).strip()
        port = int(entry.get("port", DEFAULT_PORT))
        try:
            welcome = self.network.connect(address, port, PLAYER_NAME)
            info = welcome.get("world", {})
            size = tuple(info.get("size", (1000, 128, 1000)))
            world = WorldManager(name=info.get("name", "Multiplayer World"),
                                 world_size=size,
                                 chunk_size=int(info.get("chunk_size", 16)), multiplayer=True)
            world.spawn_position = np.array(info.get("spawn", [size[0]/2, 30, size[2]/2]), dtype=np.float32)
            world.day_time = float(info.get("day_time", 0.0))
            world.build_chunk_index()
            self.world = world
            self.world_is_remote = True
            self.player = Player(world)
            self.player.position = world.get_spawn_position()
            self.status = "Downloading world..."
            self.menu.current_menu = "game"
            self._lock_mouse(True)
        except Exception as exc:
            self.network.disconnect()
            self.menu.status_message = f"Connection failed: {exc}"
            self.menu.current_menu = "multiplayer"

    def _close_world(self):
        was_remote = self.world_is_remote
        self.network.disconnect()
        if self.world and not was_remote:
            try:
                self.save_world()
            except Exception as exc:
                print("World save error:", exc)
        if self.world:
            try:
                self.world.release()
            except Exception:
                pass
        self.world = self.player = None
        self.world_is_remote = False

    def save_world(self):
        if not self.world:
            return
        if self.world_is_remote or (self.network.connected and not self.network.is_host):
            self.menu.status_message = "Only the host can save this world."
            return
        self.world.save()
        if self.player:
            import json
            try:
                with open(os.path.join(self.world.world_dir, "player.json"), "w", encoding="utf-8") as f:
                    json.dump(self.player.get_save_data(), f, indent=2)
            except OSError as exc:
                self.menu.status_message = f"Save failed: {exc}"

    def request_quit(self):
        self._close_world()
        self.menu.refresh_worlds()

    # ---------------------------- input and gameplay -------------------------
    def _lock_mouse(self, locked):
        pygame.event.set_grab(bool(locked))
        pygame.mouse.set_visible(not locked)
        if locked:
            pygame.mouse.set_pos((WIDTH // 2, HEIGHT // 2))

    def _raycast(self, max_distance=6.0):
        if not self.player or not self.world:
            return None
        origin = self.player.get_eye_position().astype(float)
        direction = self.player.get_forward().astype(float)
        direction /= max(np.linalg.norm(direction), 1e-9)
        cell = np.floor(origin).astype(int)
        step = np.sign(direction).astype(int)
        t_delta = np.where(np.abs(direction) < 1e-9, np.inf, np.abs(1.0 / direction))
        next_boundary = cell + (step > 0)
        t_max = np.where(np.abs(direction) < 1e-9, np.inf,
                         (next_boundary - origin) / np.where(np.abs(direction) < 1e-9, 1, direction))
        previous = tuple(cell)
        distance = 0.0
        while distance <= max_distance:
            x, y, z = (int(v) for v in cell)
            block = self.world.get_block(x, y, z)
            if block:
                return (x, y, z), previous, block
            previous = (x, y, z)
            axis = int(np.argmin(t_max))
            distance = float(t_max[axis])
            cell[axis] += step[axis]
            t_max[axis] += t_delta[axis]
        return None

    def _edit_block(self, break_block):
        hit = self._raycast()
        if not hit:
            return
        block_pos, adjacent, old_id = hit
        if break_block:
            x, y, z = block_pos
            block_id = 0
        else:
            x, y, z = adjacent
            block_id = self.hotbar[self.selected_slot]
            if self.world.get_block(x, y, z) != 0:
                return
            # Do not place a block inside the local player's collision box.
            p = self.player.position
            if (x + 1 > p[0] - 0.3 and x < p[0] + 0.3 and
                y + 1 > p[1] and y < p[1] + 1.8 and
                z + 1 > p[2] - 0.3 and z < p[2] + 0.3):
                return
        if self.network.connected and not self.network.is_host:
            self.network.set_block(x, y, z, block_id)
        else:
            if self.world.set_block(x, y, z, block_id):
                if self.network.is_host:
                    self.network.set_block(x, y, z, block_id)
                if self.world.initialized:
                    self.world.update_gpu_block(x, y, z)

    def _process_network(self):
        for event in self.network.poll_events():
            kind = event.get("type")
            if kind == "CONNECTED":
                self.chat_lines.append(("System", f"Connected to {self.network.server_name}"))
            elif kind == "WORLD_BEGIN":
                self.world_chunks_total = int(event.get("chunks", 0))
                self.world_chunks_received = 0
                self.status = f"Receiving world (0/{self.world_chunks_total} chunks)..."
            elif kind == "CHUNK_DATA" and self.world:
                try:
                    import base64, zlib
                    raw = zlib.decompress(base64.b64decode(event["data"], validate=True))
                    shape = tuple(int(v) for v in event["shape"])
                    data = np.frombuffer(raw, dtype=np.uint8)
                    if data.size != math.prod(shape):
                        raise ValueError("Chunk data size mismatch")
                    chunk = self.world.chunks[(int(event["cx"]), int(event["cz"]))]
                    if chunk.shape != shape:
                        raise ValueError("Chunk dimensions do not match")
                    chunk[:] = data.reshape(shape)
                    self.world_chunks_received += 1
                    self.status = f"Receiving world ({self.world_chunks_received}/{self.world_chunks_total} chunks)..."
                except Exception as exc:
                    self.status = f"World transfer error: {exc}"
            elif kind == "WORLD_READY":
                self.status = ""
                self.chat_lines.append(("System", "World downloaded."))
            elif kind == "BLOCK_CHANGED" and self.world:
                if self.world.set_block(event["x"], event["y"], event["z"], event["block_id"]):
                    if self.world.initialized:
                        self.world.update_gpu_block(event["x"], event["y"], event["z"])
            elif kind == "CHAT":
                self.chat_lines.append((event.get("name", "Player"), event.get("message", "")))
                self.chat_lines = self.chat_lines[-6:]
            elif kind == "PLAYER_JOINED":
                p = event.get("player", {})
                self.chat_lines.append(("System", f"{p.get('name', 'A player')} joined."))
            elif kind == "PLAYER_LEFT":
                self.chat_lines.append(("System", "A player left."))
            elif kind == "DISCONNECTED":
                self.chat_lines.append(("System", f"Disconnected: {event.get('reason', 'connection lost')}"))
                if self.world and not self.network.is_host:
                    self.menu.pause()
                    self.menu.status_message = "Disconnected from server."
                    self._lock_mouse(False)

    def _handle_game_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE and self.chat_input is not None:
                self.chat_input = None
                self._lock_mouse(True)
            elif event.key == pygame.K_ESCAPE:
                self.menu.pause()
                self._lock_mouse(False)
            elif event.key == pygame.K_t and self.network.connected:
                self.chat_input = ""
                self._lock_mouse(False)
            elif pygame.K_1 <= event.key <= pygame.K_9:
                self.selected_slot = event.key - pygame.K_1
            elif event.key == pygame.K_RETURN and self.chat_input is not None:
                if self.chat_input.strip():
                    self.network.send_chat(self.chat_input)
                self.chat_input = None
                self._lock_mouse(True)
            elif event.key == pygame.K_BACKSPACE and self.chat_input is not None:
                self.chat_input = self.chat_input[:-1]
        elif event.type == pygame.TEXTINPUT and self.chat_input is not None:
            self.chat_input += event.text
        elif event.type == pygame.MOUSEBUTTONDOWN and self.chat_input is None:
            if event.button in (1, 3) and time.time() - self.last_block_action > 0.12:
                self._edit_block(event.button == 1)
                self.last_block_action = time.time()
            elif event.button == 4:
                self.selected_slot = (self.selected_slot - 1) % 9
            elif event.button == 5:
                self.selected_slot = (self.selected_slot + 1) % 9

    # ---------------------------- rendering ----------------------------------
    def _draw_game_overlay(self):
        s = self.ui_surface
        s.fill((0, 0, 0, 0))
        cx, cy = WIDTH // 2, HEIGHT // 2
        pygame.draw.line(s, (255, 255, 255), (cx - 7, cy), (cx + 7, cy), 2)
        pygame.draw.line(s, (255, 255, 255), (cx, cy - 7), (cx, cy + 7), 2)
        slot_size, gap = 42, 4
        total = 9 * slot_size + 8 * gap
        left = (WIDTH - total) // 2
        top = HEIGHT - 58
        for i, block_id in enumerate(self.hotbar):
            rect = pygame.Rect(left + i * (slot_size + gap), top, slot_size, slot_size)
            pygame.draw.rect(s, (20, 20, 20, 190), rect, border_radius=4)
            pygame.draw.rect(s, (255, 220, 80) if i == self.selected_slot else (190, 190, 190), rect, 2, border_radius=4)
            label = self.small_font.render(str(block_id), True, (255, 255, 255))
            s.blit(label, (rect.x + 4, rect.y + 3))
        y = 18
        for name, message in self.chat_lines[-5:]:
            image = self.small_font.render(f"<{name}> {message}", True, (255, 255, 255))
            s.blit(image, (12, y))
            y += 20
        if self.status:
            image = self.font.render(self.status, True, (255, 230, 120))
            s.blit(image, (WIDTH // 2 - image.get_width() // 2, 70))
        if self.chat_input is not None:
            pygame.draw.rect(s, (0, 0, 0, 180), (12, HEIGHT - 100, 500, 34))
            image = self.font.render("Chat: " + self.chat_input, True, (255, 255, 255))
            s.blit(image, (20, HEIGHT - 96))
        if self.network.connected:
            label = self.small_font.render(f"{len(self._remote_players()) + 1} player(s)", True, (255, 255, 255))
            s.blit(label, (WIDTH - label.get_width() - 12, 12))

    def _remote_players(self):
        if self.network.is_host and self.network.server:
            return [p for p in self.network.server.get_players() if p["id"] != "host"]
        return list(self.network.remote_players.values())

    def _draw_remote_nameplates(self):
        # A simple projected voxel-player silhouette. The network protocol carries
        # positions/rotations; this placeholder renderer can later be replaced by
        # a textured player model without changing multiplayer code.
        if not self.player:
            return
        forward = self.player.get_forward()
        right = self.player.get_right()
        up = self.player.get_up()
        eye = self.player.get_eye_position()
        fov_scale = math.tan(math.radians(self.player.fov) / 2)
        aspect = WIDTH / HEIGHT
        for remote in self._remote_players():
            feet = np.array(remote.get("position", [0, 0, 0]), dtype=float)
            center = feet + np.array([0.0, 0.9, 0.0])
            rel = center - eye
            z = float(np.dot(rel, forward))
            if z <= 0.2:
                continue
            nx = float(np.dot(rel, right)) / (z * fov_scale * aspect)
            ny = float(np.dot(rel, up)) / (z * fov_scale)
            if abs(nx) > 1.15 or abs(ny) > 1.15:
                continue
            x = int((nx + 1) * WIDTH / 2)
            y = int((1 - ny) * HEIGHT / 2)
            height = max(8, min(180, int((1.8 / (z * fov_scale)) * HEIGHT / 2)))
            width = max(4, int(height * 0.34))
            body = pygame.Rect(x - width // 2, y - height // 2 + height // 5, width, height * 4 // 5)
            head = pygame.Rect(x - width // 3, body.y - height // 5, width * 2 // 3, height // 5)
            pygame.draw.rect(self.ui_surface, (55, 125, 210), body)
            pygame.draw.rect(self.ui_surface, (205, 170, 130), head)
            pygame.draw.rect(self.ui_surface, (25, 35, 55), body, 1)
            label = self.small_font.render(remote.get("name", "Player"), True, (255, 255, 255))
            self.ui_surface.blit(label, (x - label.get_width() // 2, head.y - 18))

    def _draw_menu(self):
        surface = pygame.Surface((WIDTH, HEIGHT))
        surface.fill((25, 25, 25))
        self.menu.draw()
        self.ui_renderer.draw(self.menu_surface)

    def run(self):
        pygame.key.start_text_input()
        try:
            while self.running and self.menu.running:
                dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
                now = time.time()
                signature = tuple((str(x.get("name", "")), str(x.get("address", "")),
                                   int(x.get("port", DEFAULT_PORT))) for x in self.menu.servers)
                if signature != self._server_signature:
                    self.saved_servers.servers = [
                        ServerEntry(name, address, port) for name, address, port in signature
                    ]
                    self.saved_servers.save()
                    self._server_signature = signature
                if self.menu.current_menu == "multiplayer":
                    if not self.network.discovery.running:
                        try:
                            self.network.start_discovery()
                        except OSError as exc:
                            self.menu.status_message = f"LAN discovery unavailable: {exc}"
                    if now - self.last_lan_refresh > 2:
                        self.menu.set_servers(self.menu.servers, self.network.get_lan_servers())
                        self.last_lan_refresh = now
                self._process_network()
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        self.menu.quit_game()
                        self.running = False
                    elif self.menu.current_menu == "game":
                        self._handle_game_event(event)
                    else:
                        self.menu.handle_event(event)
                        if self.menu.current_menu == "game":
                            self._lock_mouse(True)
                if self.menu_recovery_menu:
                    self.menu.current_menu = self.menu_recovery_menu
                    self.menu_recovery_menu = None
                if self.menu.current_menu == "game" and self.world and self.player:
                    if self.status.startswith(("Downloading world", "Receiving world")):
                        self.ctx.clear(0.04, 0.04, 0.04)
                        self.ui_surface.fill((0, 0, 0, 0))
                        label = self.font.render(self.status, True, (255, 255, 255))
                        self.ui_surface.blit(label, (WIDTH // 2 - label.get_width() // 2, HEIGHT // 2))
                        self.ui_renderer.draw(self.ui_surface)
                    else:
                        if self.chat_input is None:
                            mouse_delta = pygame.mouse.get_rel()
                            keys = pygame.key.get_pressed()
                            self.player.update(dt, keys, mouse_delta)
                        self.world.update(dt, self.player.position)
                        if self.network.connected and now - self.last_position_send >= 0.05:
                            self.network.send_position(self.player.position.tolist(), [self.player.yaw, self.player.pitch])
                            self.last_position_send = now
                        self.world.render(self.ctx, self.player)
                        self._draw_game_overlay()
                        self._draw_remote_nameplates()
                        self.ui_renderer.draw(self.ui_surface)
                else:
                    self.ctx.clear(0.04, 0.04, 0.04)
                    self.menu.draw()
                    self.ui_renderer.draw(self.menu_surface)
                pygame.display.flip()
        finally:
            self._lock_mouse(False)
            was_client = self.world_is_remote
            self.network.close()
            if self.world and not was_client:
                try:
                    self.save_world()
                except Exception:
                    pass
            if self.world:
                try:
                    self.world.release()
                except Exception:
                    pass
            self.ui_renderer.release()
            pygame.quit()


def main():
    try:
        OpenMineGame().run()
    except Exception:
        traceback.print_exc()
        try:
            pygame.quit()
        except Exception:
            pass
        raise


if __name__ == "__main__":
    main()
