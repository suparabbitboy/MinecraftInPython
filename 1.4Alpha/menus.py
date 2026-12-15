
import os
import pygame
import time


# ============================================================
# CONFIGURATION
# ============================================================

WIDTH = 1280
HEIGHT = 720

TEXTURE_DIRECTORY = "textures"

TITLE_IMAGE = "title.png"
BACKGROUND_IMAGE = "background.png"
DIRT_TEXTURE = os.path.join(TEXTURE_DIRECTORY, "dirt.png")

WHITE = (255, 255, 255)
GRAY = (170, 170, 170)
DARK = (35, 35, 35)
BLACK = (0, 0, 0)
GREEN = (100, 220, 100)
RED = (220, 80, 80)


# ============================================================
# MENU MANAGER
# ============================================================

class MenuManager:

    def __init__(
        self,
        screen,
        on_create_world=None,
        on_load_world=None,
        on_join_server=None,
        on_save=None,
        on_quit=None,
        on_options_changed=None,
        on_resume=None,
        on_open_to_lan=None
    ):

        self.screen = screen

        self.width, self.height = screen.get_size()

        self.on_create_world = on_create_world
        self.on_load_world = on_load_world
        self.on_join_server = on_join_server
        self.on_save = on_save
        self.on_quit = on_quit
        self.on_options_changed = on_options_changed
        self.on_resume = on_resume
        self.on_open_to_lan = on_open_to_lan

        self.clock = pygame.time.Clock()

        # ----------------------------------------------------
        # MENU STATE
        # ----------------------------------------------------

        self.current_menu = "main"
        self.previous_menu = "main"

        self.running = True

        self.paused = False

        self.worlds = []
        self.servers = []
        self.lan_servers = []

        self.selected_world = None
        self.selected_server = None

        # ----------------------------------------------------
        # INPUT STATE
        # ----------------------------------------------------

        self.world_name = "New World"
        self.server_name = ""
        self.server_address = ""
        self.direct_address = ""

        self.active_input = None

        self.seed = ""

        self.status_message = ""

        # ----------------------------------------------------
        # OPTIONS
        # ----------------------------------------------------

        self.options = {
            "music_volume": 70,
            "sound_volume": 80,
            "mouse_sensitivity": 50,
            "render_distance": 8,
            "fov": 70,
            "fullscreen": False,
            "show_fps": False
        }

        # ----------------------------------------------------
        # FONTS
        # ----------------------------------------------------

        self.font = pygame.font.SysFont(
            "Arial",
            22
        )

        self.small_font = pygame.font.SysFont(
            "Arial",
            16
        )

        self.title_font = pygame.font.SysFont(
            "Arial",
            64,
            bold=True
        )

        self.subtitle_font = pygame.font.SysFont(
            "Arial",
            22
        )

        self.button_font = pygame.font.SysFont(
            "Arial",
            20
        )

        # ----------------------------------------------------
        # ASSETS
        # ----------------------------------------------------

        self.title_image = self.load_image(
            TITLE_IMAGE
        )

        self.background_image = self.load_image(
            BACKGROUND_IMAGE
        )

        self.dirt_texture = self.load_image(
            DIRT_TEXTURE
        )

        # ----------------------------------------------------
        # BUTTONS
        # ----------------------------------------------------

        self.buttons = []

        self.scroll_offset = 0

        self.refresh_worlds()

    # ========================================================
    # ASSET LOADING
    # ========================================================

    def load_image(self, path):

        if not os.path.exists(path):

            print("Missing menu texture:", path)

            return None

        try:

            return pygame.image.load(
                path
            ).convert_alpha()

        except pygame.error as error:

            print("Texture loading error:", error)

            return None

    # ========================================================
    # MENU NAVIGATION
    # ========================================================

    def open_menu(self, menu_name):

        self.previous_menu = self.current_menu

        self.current_menu = menu_name

        self.active_input = None

        self.scroll_offset = 0

        self.buttons.clear()

    def back(self):

        if self.current_menu == "main":
            return

        if self.current_menu == "pause":
            self.resume()
            return

        if self.current_menu in (
            "options",
            "create_world",
            "worlds",
            "multiplayer",
            "add_server",
            "direct_connect",
            "create_server"
        ):

            self.open_menu(
                "pause" if self.paused else "main"
            )

    # ========================================================
    # PAUSE MENU
    # ========================================================

    def pause(self):

        self.paused = True

        self.open_menu("pause")

    def resume(self):

        self.paused = False
        self.current_menu = "game"
        self.buttons.clear()
        self.status_message = ""

        if self.on_resume:
            self.on_resume()

    def save_and_quit(self):

        if self.on_save:
            self.on_save()

        if self.on_quit:
            self.on_quit()

        self.paused = False

        self.current_menu = "main"

    # ========================================================
    # BUTTON HELPER
    # ========================================================

    def add_button(
        self,
        text,
        rect,
        callback,
        enabled=True
    ):

        rect = pygame.Rect(rect)

        self.buttons.append({
            "text": text,
            "rect": rect,
            "callback": callback,
            "enabled": enabled
        })

    def button_rect(self, y, width=300, height=44):

        return pygame.Rect(
            (self.width - width) // 2,
            y,
            width,
            height
        )

    # ========================================================
    # WORLD LIST
    # ========================================================

    def refresh_worlds(self, worlds=None):

        if worlds is not None:

            self.worlds = list(worlds)

            return

        saves_dir = "saves"

        self.worlds = []

        if not os.path.isdir(saves_dir):
            return

        for name in os.listdir(saves_dir):

            path = os.path.join(
                saves_dir,
                name,
                "world.json"
            )

            if os.path.isfile(path):

                self.worlds.append({
                    "name": name,
                    "path": os.path.dirname(path)
                })

    # ========================================================
    # SERVER LIST
    # ========================================================

    def set_servers(
        self,
        servers,
        lan_servers=None
    ):

        self.servers = list(servers)

        if lan_servers is not None:

            self.lan_servers = list(lan_servers)

    def add_server_entry(
        self,
        name,
        address
    ):

        self.servers.append({
            "name": name,
            "address": address,
            "status": "Unknown",
            "players": "Unknown",
            "ping": "Unknown"
        })

    # ========================================================
    # TEXT INPUT
    # ========================================================

    def draw_input(
        self,
        label,
        value,
        rect,
        active=False
    ):

        rect = pygame.Rect(rect)

        pygame.draw.rect(
            self.screen,
            (45, 45, 45),
            rect
        )

        pygame.draw.rect(
            self.screen,
            WHITE if active else GRAY,
            rect,
            2
        )

        label_surface = self.small_font.render(
            label,
            True,
            WHITE
        )

        self.screen.blit(
            label_surface,
            (rect.x, rect.y - 24)
        )

        value_surface = self.font.render(
            value,
            True,
            WHITE
        )

        self.screen.blit(
            value_surface,
            (rect.x + 8, rect.y + 8)
        )

    # ========================================================
    # TEXTURE BACKGROUNDS
    # ========================================================

    def draw_dirt_background(self):

        if self.dirt_texture is None:

            self.screen.fill((90, 65, 45))

            return

        tile = self.dirt_texture

        tile_size = 48
        tile = pygame.transform.scale(tile, (tile_size, tile_size))

        for x in range(0, self.width, tile_size):
            for y in range(0, self.height, tile_size):

                self.screen.blit(
                    tile,
                    (x, y)
                )

        # Dark overlay for readability

        overlay = pygame.Surface(
            (self.width, self.height),
            pygame.SRCALPHA
        )

        overlay.fill((0, 0, 0, 90))

        self.screen.blit(
            overlay,
            (0, 0)
        )

    # ========================================================
    # MAIN MENU BACKGROUND
    # ========================================================

    def draw_main_background(self):

        if self.background_image is None:

            self.screen.fill((80, 140, 190))

            return

        image = pygame.transform.scale(
            self.background_image,
            (self.width, self.height)
        )

        self.screen.blit(
            image,
            (0, 0)
        )

    # ========================================================
    # TEXT HELPER
    # ========================================================

    def draw_centered_text(
        self,
        text,
        y,
        font=None,
        color=WHITE
    ):

        if font is None:
            font = self.font

        surface = font.render(
            str(text),
            True,
            color
        )

        rect = surface.get_rect(
            center=(self.width // 2, y)
        )

        self.screen.blit(
            surface,
            rect
        )

    # ========================================================
    # BUTTON RENDERING
    # ========================================================

    def draw_buttons(self):

        for button in self.buttons:

            rect = button["rect"]

            enabled = button["enabled"]

            mouse = pygame.mouse.get_pos()

            hovered = rect.collidepoint(mouse)

            if not enabled:

                color = (65, 65, 65)

            elif hovered:

                color = (115, 115, 115)

            else:

                color = (75, 75, 75)

            pygame.draw.rect(self.screen, (18, 18, 18), rect.inflate(4, 4))
            pygame.draw.rect(self.screen, color, rect)
            edge_light = (220, 220, 220) if enabled else (95, 95, 95)
            edge_dark = (35, 35, 35)
            pygame.draw.line(self.screen, edge_light, rect.topleft, rect.topright, 2)
            pygame.draw.line(self.screen, edge_light, rect.topleft, rect.bottomleft, 2)
            pygame.draw.line(self.screen, edge_dark, rect.bottomleft, rect.bottomright, 2)
            pygame.draw.line(self.screen, edge_dark, rect.topright, rect.bottomright, 2)
            text_color = WHITE if enabled else GRAY

            surface = self.button_font.render(
                button["text"],
                True,
                text_color
            )

            self.screen.blit(
                surface,
                surface.get_rect(
                    center=rect.center
                )
            )

    # ========================================================
    # EVENT HANDLING
    # ========================================================

    def handle_event(self, event):

        if event.type == pygame.KEYDOWN:

            if event.key == pygame.K_ESCAPE:

                if self.active_input is not None:
                    self.active_input = None

                elif self.current_menu == "game":
                    self.pause()

                elif self.current_menu == "pause":
                    self.resume()

                else:
                    self.back()

                return

            if self.active_input is not None:

                self.handle_text_input(event)

                return

        if event.type == pygame.MOUSEBUTTONDOWN:

            if event.button == 1:

                mouse = event.pos

                for button in self.buttons:

                    if (
                        button["rect"].collidepoint(mouse)
                        and button["enabled"]
                    ):

                        button["callback"]()

                        return

        # Mouse wheel scrolling

        if event.type == pygame.MOUSEWHEEL:

            if self.current_menu in (
                "worlds",
                "multiplayer"
            ):

                self.scroll_offset = max(
                    0,
                    self.scroll_offset - event.y * 30
                )

    # ========================================================
    # TEXT INPUT HANDLING
    # ========================================================

    def handle_text_input(self, event):

        if event.key == pygame.K_BACKSPACE:

            if self.active_input == "world_name":
                self.world_name = self.world_name[:-1]

            elif self.active_input == "server_name":
                self.server_name = self.server_name[:-1]

            elif self.active_input == "server_address":
                self.server_address = self.server_address[:-1]

            elif self.active_input == "direct_address":
                self.direct_address = self.direct_address[:-1]

            elif self.active_input == "seed":
                self.seed = self.seed[:-1]

            return

        if event.key == pygame.K_RETURN:

            self.active_input = None

            return

        if event.unicode and event.unicode.isprintable():

            if self.active_input == "world_name":
                self.world_name += event.unicode

            elif self.active_input == "server_name":
                self.server_name += event.unicode

            elif self.active_input == "server_address":
                self.server_address += event.unicode

            elif self.active_input == "direct_address":
                self.direct_address += event.unicode

            elif self.active_input == "seed":
                self.seed += event.unicode

    # ========================================================
    # CLICKABLE INPUTS
    # ========================================================

    def check_input_click(self, event, input_rects):

        if event.type != pygame.MOUSEBUTTONDOWN:
            return False

        if event.button != 1:
            return False

        for name, rect in input_rects:

            if rect.collidepoint(event.pos):

                self.active_input = name

                return True

        return False

    # ========================================================
    # MAIN MENU
    # ========================================================

    def build_main_menu(self):

        self.buttons.clear()

        center = self.height // 2

        self.add_button(
            "Singleplayer",
            self.button_rect(center + 10),
            lambda: self.open_menu("worlds")
        )

        self.add_button(
            "Multiplayer",
            self.button_rect(center + 64),
            lambda: self.open_menu("multiplayer")
        )

        self.add_button(
            "Options",
            self.button_rect(center + 118),
            lambda: self.open_menu("options")
        )

        self.add_button(
            "Quit Game",
            self.button_rect(center + 172),
            self.quit_game
        )

    # ========================================================
    # WORLD SELECTION
    # ========================================================

    def build_world_menu(self):

        self.buttons.clear()

        self.add_button(
            "Create New World",
            (self.width // 2 - 150, 560, 300, 44),
            lambda: self.open_menu("create_world")
        )

        self.add_button(
            "Back",
            (20, self.height - 65, 150, 44),
            self.back
        )

        visible_y = 150

        for index, world in enumerate(self.worlds):

            y = visible_y + index * 64 - self.scroll_offset

            if y < 90 or y > 530:
                continue

            name = world.get(
                "name",
                "Unnamed World"
            )

            self.add_button(
                name,
                (
                    self.width // 2 - 220,
                    y,
                    440,
                    48
                ),
                lambda w=world: self.select_world(w)
            )

    # ========================================================
    # SELECT WORLD
    # ========================================================

    def select_world(self, world):

        self.selected_world = world

        if self.on_load_world:

            self.on_load_world(world)

        self.current_menu = "game"

        self.buttons.clear()

    # ========================================================
    # CREATE WORLD
    # ========================================================

    def build_create_world_menu(self):

        self.buttons.clear()

        self.add_button(
            "Create World",
            self.button_rect(570),
            self.create_world
        )

        self.add_button(
            "Cancel",
            (20, self.height - 65, 150, 44),
            self.back
        )

    def create_world(self):

        name = self.world_name.strip()

        if not name:
            self.status_message = "Enter a world name!"
            return

        if self.on_create_world:

            self.on_create_world(
                name,
                self.seed,
                False
            )

        self.current_menu = "game"

        self.buttons.clear()

    # ========================================================
    # MULTIPLAYER MENU
    # ========================================================

    def build_multiplayer_menu(self):

        self.buttons.clear()

        self.add_button(
            "Add Server",
            (20, 570, 180, 44),
            lambda: self.open_menu("add_server")
        )

        self.add_button(
            "Direct Connect",
            (210, 570, 180, 44),
            lambda: self.open_menu("direct_connect")
        )

        self.add_button(
            "Create Server",
            (400, 570, 180, 44),
            lambda: self.open_menu("create_server")
        )

        self.add_button(
            "Refresh",
            (590, 570, 150, 44),
            self.refresh_server_list
        )

        self.add_button(
            "Back",
            (self.width - 170, 570, 150, 44),
            self.back
        )

        # LAN servers appear first.

        y = 160

        for server in self.lan_servers:

            server_name = server.get(
                "name",
                "LAN Server"
            )

            self.add_button(
                server_name,
                (
                    self.width // 2 - 260,
                    y - self.scroll_offset,
                    520,
                    48
                ),
                lambda s=server: self.join_server(s)
            )

            y += 58

        # Internet/favourite servers follow LAN.

        y += 35

        for server in self.servers:

            server_name = server.get(
                "name",
                "Unnamed Server"
            )

            self.add_button(
                server_name,
                (
                    self.width // 2 - 260,
                    y - self.scroll_offset,
                    520,
                    48
                ),
                lambda s=server: self.join_server(s)
            )

            y += 58

    # ========================================================
    # SERVER REFRESH
    # ========================================================

    def refresh_server_list(self):

        self.status_message = "Refreshing server list..."

        # Actual LAN discovery and internet server
        # status checks are handled by the networking
        # system, which supplies results through
        # set_servers().

    # ========================================================
    # JOIN SERVER
    # ========================================================

    def join_server(self, server):

        self.selected_server = server

        if self.on_join_server:

            self.on_join_server(server)

    # ========================================================
    # ADD SERVER
    # ========================================================

    def build_add_server_menu(self):

        self.buttons.clear()

        self.add_button(
            "Save Server",
            self.button_rect(530),
            self.add_server
        )

        self.add_button(
            "Cancel",
            (20, self.height - 65, 150, 44),
            self.back
        )

    def add_server(self):

        name = self.server_name.strip()
        address = self.server_address.strip()

        if not name or not address:

            self.status_message = "Enter a name and address!"

            return

        self.add_server_entry(
            name,
            address
        )

        self.server_name = ""
        self.server_address = ""

        self.open_menu("multiplayer")

    # ========================================================
    # DIRECT CONNECT
    # ========================================================

    def build_direct_connect_menu(self):

        self.buttons.clear()

        self.add_button(
            "Join Server",
            self.button_rect(500),
            self.direct_connect
        )

        self.add_button(
            "Cancel",
            (20, self.height - 65, 150, 44),
            self.back
        )

    def direct_connect(self):

        address = self.direct_address.strip()

        if not address:

            self.status_message = "Enter a server address!"

            return

        server = {
            "name": address,
            "address": address,
            "status": "Connecting",
            "players": "Unknown",
            "ping": "Unknown"
        }

        self.join_server(server)

    # ========================================================
    # CREATE SERVER
    # ========================================================

    def build_create_server_menu(self):

        self.buttons.clear()

        self.add_button(
            "Create Server",
            self.button_rect(530),
            self.create_server
        )

        self.add_button(
            "Cancel",
            (20, self.height - 65, 150, 44),
            self.back
        )

    def create_server(self):

        name = self.world_name.strip()

        if not name:

            self.status_message = "Enter a world name!"

            return

        if self.on_create_world:

            self.on_create_world(
                name,
                self.seed,
                True
            )

        self.current_menu = "game"

        self.buttons.clear()

    # ========================================================
    # OPTIONS MENU
    # ========================================================

    def build_options_menu(self):

        self.buttons.clear()

        self.add_button(
            "Done",
            (self.width - 170, self.height - 65, 150, 44),
            self.save_options
        )

    def save_options(self):

        if self.on_options_changed:

            self.on_options_changed(
                self.options.copy()
            )

        self.back()

    # ========================================================
    # PAUSE MENU
    # ========================================================

    def build_pause_menu(self):

        self.buttons.clear()

        self.add_button(
            "Back to Game",
            self.button_rect(230),
            self.resume
        )

        self.add_button(
            "Options",
            self.button_rect(284),
            lambda: self.open_menu("options")
        )

        self.add_button(
            "Save World",
            self.button_rect(338),
            self.save_world
        )

        self.add_button(
            "Open to LAN",
            self.button_rect(392),
            self.open_to_lan
        )

        self.add_button(
            "Save and Quit",
            self.button_rect(446),
            self.save_and_quit
        )

    # ========================================================
    # SAVE WORLD
    # ========================================================

    def save_world(self):

        if self.on_save:
            self.on_save()

        self.status_message = "World Saved!"

    # ========================================================
    # OPEN TO LAN
    # ========================================================

    def open_to_lan(self):
        if not self.on_open_to_lan:
            self.status_message = "LAN hosting is unavailable."
            return
        try:
            result = self.on_open_to_lan()
            self.status_message = result or "LAN world opened."
        except Exception as exc:
            self.status_message = f"Could not open to LAN: {exc}"

    # ========================================================
    # QUIT
    # ========================================================

    def quit_game(self):

        self.running = False

        if self.on_quit:
            self.on_quit()

    # ========================================================
    # EVENT HANDLING WITH INPUT SUPPORT
    # ========================================================

    def handle_event(self, event):

        if event.type == pygame.KEYDOWN:

            if event.key == pygame.K_ESCAPE:

                if self.active_input is not None:
                    self.active_input = None

                elif self.current_menu == "game":
                    self.pause()

                elif self.current_menu == "pause":
                    self.resume()

                else:
                    self.back()

                return

            if self.active_input is not None:

                self.handle_text_input(event)

                return

        if event.type == pygame.MOUSEBUTTONDOWN:

            if event.button == 1:

                if self.check_input_click(
                    event,
                    getattr(self, "input_rects", [])
                ):
                    return

                if self.current_menu == "options":
                    for key, rect, low, high in getattr(self, "option_hitboxes", []):
                        if rect.collidepoint(event.pos):
                            if low is None:
                                self.options[key] = not bool(self.options.get(key, False))
                            else:
                                ratio = max(0.0, min(1.0, (event.pos[0] - rect.x) / max(1, rect.width)))
                                self.options[key] = round(low + ratio * (high - low))
                            if self.on_options_changed:
                                self.on_options_changed(self.options.copy())
                            return

                for button in self.buttons:
                    if button["rect"].collidepoint(event.pos) and button["enabled"]:
                        button["callback"]()
                        return

        if event.type == pygame.MOUSEWHEEL:

            if self.current_menu in (
                "worlds",
                "multiplayer"
            ):

                self.scroll_offset = max(
                    0,
                    self.scroll_offset - event.y * 30
                )

    # ========================================================
    # TITLE
    # ========================================================

    def draw_title(self):

        if self.title_image is not None:

            image = pygame.transform.smoothscale(
                self.title_image,
                (600, 180)
            )

            rect = image.get_rect(
                center=(self.width // 2, 145)
            )

            self.screen.blit(
                image,
                rect
            )

        else:

            self.draw_centered_text(
                "MINECRAFT",
                115,
                self.title_font
            )

        self.draw_centered_text(
            "the fake one",
            265,
            self.subtitle_font
        )

    # ========================================================
    # MAIN MENU RENDERING
    # ========================================================

    def draw_main_menu(self):

        self.draw_main_background()

        self.draw_title()

        self.build_main_menu()

        self.draw_buttons()

    # ========================================================
    # STANDARD MENU HEADER
    # ========================================================

    def draw_header(self, title):

        self.draw_dirt_background()

        self.draw_centered_text(
            title,
            65,
            self.title_font
        )

    # ========================================================
    # WORLD SELECTION RENDERING
    # ========================================================

    def draw_world_menu(self):

        self.draw_header("Select World")

        self.refresh_worlds()

        self.build_world_menu()

        if not self.worlds:

            self.draw_centered_text(
                "No worlds found. Create a new world!",
                260
            )

        self.draw_buttons()

    # ========================================================
    # WORLD CREATION RENDERING
    # ========================================================

    def draw_create_world_menu(self):

        self.draw_header("Create New World")

        self.build_create_world_menu()

        self.input_rects = []

        name_rect = pygame.Rect(
            self.width // 2 - 200,
            235,
            400,
            42
        )

        seed_rect = pygame.Rect(
            self.width // 2 - 200,
            335,
            400,
            42
        )

        self.draw_input(
            "World Name",
            self.world_name,
            name_rect,
            self.active_input == "world_name"
        )

        self.draw_input(
            "World Seed (optional)",
            self.seed,
            seed_rect,
            self.active_input == "seed"
        )

        self.input_rects.extend([
            ("world_name", name_rect),
            ("seed", seed_rect)
        ])

        self.draw_buttons()

    # ========================================================
    # MULTIPLAYER SERVER LIST RENDERING
    # ========================================================

    def draw_multiplayer_menu(self):

        self.draw_header("Multiplayer")

        self.build_multiplayer_menu()

        self.draw_centered_text(
            "LAN SERVERS",
            125,
            self.font
        )

        y = 160

        if not self.lan_servers:

            self.draw_centered_text(
                "Scanning for LAN servers...",
                y + 15,
                self.small_font,
                GRAY
            )

            y += 58

        else:

            for server in self.lan_servers:

                y_pos = y - self.scroll_offset

                if 140 <= y_pos <= 530:

                    self.draw_server_information(
                        server,
                        y_pos
                    )

                y += 58

        y += 35

        self.draw_centered_text(
            "SAVED SERVERS",
            y,
            self.font
        )

        y += 35

        if not self.servers:

            self.draw_centered_text(
                "No saved servers.",
                y + 10,
                self.small_font,
                GRAY
            )

        else:

            for server in self.servers:

                y_pos = y - self.scroll_offset

                if 140 <= y_pos <= 530:

                    self.draw_server_information(
                        server,
                        y_pos
                    )

                y += 58

        self.draw_buttons()

    # ========================================================
    # SERVER INFORMATION
    # ========================================================

    def draw_server_information(self, server, y):

        name = server.get(
            "name",
            "Unknown"
        )

        address = server.get(
            "address",
            "Unknown"
        )

        status = server.get(
            "status",
            "Unknown"
        )

        players = server.get(
            "players",
            "Unknown"
        )

        ping = server.get(
            "ping",
            "Unknown"
        )

        rect = pygame.Rect(
            self.width // 2 - 260,
            y,
            520,
            48
        )

        pygame.draw.rect(
            self.screen,
            (45, 45, 45),
            rect
        )

        pygame.draw.rect(
            self.screen,
            (150, 150, 150),
            rect,
            1
        )

        self.screen.blit(
            self.small_font.render(
                str(name),
                True,
                WHITE
            ),
            (rect.x + 10, rect.y + 3)
        )

        self.screen.blit(
            self.small_font.render(
                str(address),
                True,
                GRAY
            ),
            (rect.x + 10, rect.y + 25)
        )

        info = (
            f"{status} | "
            f"{players} players | "
            f"{ping} ms"
        )

        info_surface = self.small_font.render(
            info,
            True,
            GREEN if status == "Online" else GRAY
        )

        self.screen.blit(
            info_surface,
            (
                rect.right - info_surface.get_width() - 10,
                rect.y + 15
            )
        )

    # ========================================================
    # ADD SERVER RENDERING
    # ========================================================

    def draw_add_server_menu(self):

        self.draw_header("Add Server")

        self.build_add_server_menu()

        self.input_rects = []

        name_rect = pygame.Rect(
            self.width // 2 - 200,
            235,
            400,
            42
        )

        address_rect = pygame.Rect(
            self.width // 2 - 200,
            335,
            400,
            42
        )

        self.draw_input(
            "Server Name",
            self.server_name,
            name_rect,
            self.active_input == "server_name"
        )

        self.draw_input(
            "Server Address",
            self.server_address,
            address_rect,
            self.active_input == "server_address"
        )

        self.input_rects.extend([
            ("server_name", name_rect),
            ("server_address", address_rect)
        ])

        self.draw_buttons()

    # ========================================================
    # DIRECT CONNECT RENDERING
    # ========================================================

    def draw_direct_connect_menu(self):

        self.draw_header("Direct Connect")

        self.build_direct_connect_menu()

        self.input_rects = []

        address_rect = pygame.Rect(
            self.width // 2 - 200,
            300,
            400,
            42
        )

        self.draw_input(
            "Server Address",
            self.direct_address,
            address_rect,
            self.active_input == "direct_address"
        )

        self.input_rects.append(
            ("direct_address", address_rect)
        )

        self.draw_buttons()

    # ========================================================
    # CREATE SERVER RENDERING
    # ========================================================

    def draw_create_server_menu(self):

        self.draw_header("Create Server")

        self.build_create_server_menu()

        self.input_rects = []

        name_rect = pygame.Rect(
            self.width // 2 - 200,
            235,
            400,
            42
        )

        seed_rect = pygame.Rect(
            self.width // 2 - 200,
            335,
            400,
            42
        )

        self.draw_input(
            "Server World Name",
            self.world_name,
            name_rect,
            self.active_input == "world_name"
        )

        self.draw_input(
            "World Seed (optional)",
            self.seed,
            seed_rect,
            self.active_input == "seed"
        )

        self.input_rects.extend([
            ("world_name", name_rect),
            ("seed", seed_rect)
        ])

        self.draw_buttons()

    # ========================================================
    # OPTIONS RENDERING
    # ========================================================

    def draw_options_menu(self):

        self.draw_header("Options")
        self.build_options_menu()
        self.option_hitboxes = []
        columns = [
            [("music_volume", "Music", 0, 100),
             ("sound_volume", "Sound", 0, 100),
             ("mouse_sensitivity", "Sensitivity", 0, 100),
             ("fov", "FOV", 30, 110)],
            [("render_distance", "Render Distance", 2, 16)]
        ]
        col_w, gap, row_h = 430, 24, 92
        left = (self.width - (2 * col_w + gap)) // 2
        for col, entries in enumerate(columns):
            for row, (key, label, low, high) in enumerate(entries):
                x, y = left + col * (col_w + gap), 145 + row * row_h
                rect = pygame.Rect(x, y, col_w, 68)
                pygame.draw.rect(self.screen, (45, 45, 45), rect)
                pygame.draw.rect(self.screen, (190, 190, 190), rect, 2)
                value = int(self.options.get(key, low))
                value_text = (f"{value} chunks" if key == "render_distance" else
                              f"{value}%" if key in ("music_volume", "sound_volume", "mouse_sensitivity") else
                              "Quake Pro" if value >= 110 else f"{value}°")
                self.screen.blit(self.font.render(label, True, WHITE), (x + 14, y + 8))
                self.screen.blit(self.small_font.render(value_text, True, (220, 220, 220)), (x + 14, y + 39))
                track = pygame.Rect(x + 205, y + 31, 200, 10)
                pygame.draw.rect(self.screen, (20, 20, 20), track)
                ratio = (value - low) / max(1, high - low)
                pygame.draw.rect(self.screen, (150, 150, 150),
                                 (track.x, track.y, int(track.width * ratio), track.height))
                knob_x = track.x + int(track.width * ratio)
                pygame.draw.rect(self.screen, (235, 235, 235), (knob_x - 6, track.y - 6, 12, 22))
                self.option_hitboxes.append((key, track, low, high))
        for i, (key, label) in enumerate([("fullscreen", "Fullscreen"), ("show_fps", "Show FPS")]):
            rect = pygame.Rect(self.width // 2 - 220 + i * 230, 535, 210, 48)
            value = bool(self.options.get(key, False))
            pygame.draw.rect(self.screen, (75, 75, 75) if value else (45, 45, 45), rect)
            pygame.draw.rect(self.screen, (205, 205, 205), rect, 2)
            surf = self.button_font.render(f"{label}: {'ON' if value else 'OFF'}", True, WHITE)
            self.screen.blit(surf, surf.get_rect(center=rect.center))
            self.option_hitboxes.append((key, rect, None, None))
        self.draw_buttons()

    def draw_pause_menu(self):

        self.draw_dirt_background()

        self.draw_centered_text(
            "Game Menu",
            145,
            self.title_font
        )

        self.build_pause_menu()

        self.draw_buttons()

    # ========================================================
    # STATUS MESSAGE
    # ========================================================

    def draw_status(self):

        if not self.status_message:
            return

        surface = self.font.render(
            self.status_message,
            True,
            WHITE
        )

        rect = surface.get_rect(
            center=(
                self.width // 2,
                self.height - 110
            )
        )

        self.screen.blit(
            surface,
            rect
        )

    # ========================================================
    # MAIN DRAW FUNCTION
    # ========================================================

    def draw(self):

        if self.current_menu == "game":
            return

        self.buttons.clear()

        if self.current_menu == "main":

            self.draw_main_menu()

        elif self.current_menu == "worlds":

            self.draw_world_menu()

        elif self.current_menu == "create_world":

            self.draw_create_world_menu()

        elif self.current_menu == "multiplayer":

            self.draw_multiplayer_menu()

        elif self.current_menu == "add_server":

            self.draw_add_server_menu()

        elif self.current_menu == "direct_connect":

            self.draw_direct_connect_menu()

        elif self.current_menu == "create_server":

            self.draw_create_server_menu()

        elif self.current_menu == "options":

            self.draw_options_menu()

        elif self.current_menu == "pause":

            self.draw_pause_menu()

        self.draw_status()

    # ========================================================
    # MAIN MENU UPDATE
    # ========================================================

    def update(self, dt):

        pass

    # ========================================================
    # RUN MENU
    # ========================================================

    def run(self):

        while self.running:

            dt = self.clock.tick(60) / 1000.0

            for event in pygame.event.get():

                if event.type == pygame.QUIT:

                    self.quit_game()

                    return

                self.handle_event(event)

            self.update(dt)

            self.draw()

            pygame.display.flip()

    # ========================================================
    # CLEANUP
    # ========================================================

    def cleanup(self):

        self.buttons.clear()
        self.input_rects = []
