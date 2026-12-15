
import math
import numpy as np
import pygame


# ============================================================
# PLAYER CONFIGURATION
# ============================================================

PLAYER_RADIUS = 0.3
PLAYER_HEIGHT = 1.8
EYE_HEIGHT = 1.62

GRAVITY = 28.0
JUMP_SPEED = 9.0

WALK_SPEED = 4.317
RUN_SPEED = 5.612
SNEAK_SPEED = 1.3

FLY_SPEED = 10.92
SPRINT_FLY_SPEED = 21.6

MOUSE_SENSITIVITY = 0.0025

MIN_PITCH = -1.55
MAX_PITCH = 1.55


# ============================================================
# PLAYER CLASS
# ============================================================

class Player:

    def __init__(self, world, position=None):

        self.world = world

        if position is None:
            position = world.get_spawn_position()

        self.position = np.array(
            position,
            dtype=np.float32
        )

        self.velocity_y = 0.0

        self.yaw = 0.0
        self.pitch = -0.2

        self.fov = 70.0

        self.on_ground = False
        self.flying = False

        self.sneaking = False
        self.running = False

        self.last_space_time = 0.0
        self.double_tap_interval = 0.3

        self.mouse_locked = True

    # ========================================================
    # CAMERA
    # ========================================================

    def get_forward(self):

        cy = math.cos(self.yaw)
        sy = math.sin(self.yaw)

        cp = math.cos(self.pitch)
        sp = math.sin(self.pitch)

        return np.array(
            [
                sy * cp,
                sp,
                cy * cp
            ],
            dtype=np.float32
        )

    def get_right(self):

        return np.array(
            [
                math.cos(self.yaw),
                0.0,
                -math.sin(self.yaw)
            ],
            dtype=np.float32
        )

    def get_up(self):

        return np.cross(
            self.get_forward(),
            self.get_right()
        )

    def get_camera_rotation(self):

        return np.column_stack(
            (
                self.get_right(),
                self.get_up(),
                self.get_forward()
            )
        ).astype(np.float32)

    def get_eye_position(self):

        return self.position + np.array(
            [0.0, EYE_HEIGHT, 0.0],
            dtype=np.float32
        )

    def rotate_camera(self, mouse_dx, mouse_dy):

        self.yaw += mouse_dx * MOUSE_SENSITIVITY

        self.pitch -= mouse_dy * MOUSE_SENSITIVITY

        self.pitch = max(
            MIN_PITCH,
            min(MAX_PITCH, self.pitch)
        )

    # ========================================================
    # MOVEMENT SPEED
    # ========================================================

    def get_movement_speed(self):

        if self.flying:

            if self.running:
                return SPRINT_FLY_SPEED

            return FLY_SPEED

        if self.sneaking:
            return SNEAK_SPEED

        if self.running:
            return RUN_SPEED

        return WALK_SPEED

    # ========================================================
    # COLLISION DETECTION
    # ========================================================

    def check_collision(self, position):

        min_x = math.floor(
            position[0] - PLAYER_RADIUS
        )

        max_x = math.floor(
            position[0] + PLAYER_RADIUS
        )

        min_y = math.floor(position[1])

        max_y = math.floor(
            position[1] + PLAYER_HEIGHT - 0.001
        )

        min_z = math.floor(
            position[2] - PLAYER_RADIUS
        )

        max_z = math.floor(
            position[2] + PLAYER_RADIUS
        )

        if (
            min_x < 0 or
            max_x >= self.world.size_x or
            min_z < 0 or
            max_z >= self.world.size_z or
            min_y < 0 or
            max_y >= self.world.size_y
        ):
            return True

        for x in range(min_x, max_x + 1):

            for y in range(min_y, max_y + 1):

                for z in range(min_z, max_z + 1):

                    if self.world.get_block(x, y, z) > 0:
                        return True

        return False

    # ========================================================
    # AXIS MOVEMENT
    # ========================================================

    def move_axis(self, axis, amount):

        if amount == 0:
            return

        self.position[axis] += amount

        if self.check_collision(self.position):

            self.position[axis] -= amount

            return False

        return True

    # ========================================================
    # JUMPING
    # ========================================================

    def handle_jump(self):

        now = pygame.time.get_ticks() / 1000.0

        if (
                self.last_space_time > 0 and
                now - self.last_space_time < self.double_tap_interval
        ):
            self.flying = not self.flying

            self.velocity_y = 0.0
            self.on_ground = False

            self.last_space_time = 0.0

            return

            self.flying = not self.flying

            self.velocity_y = 0.0
            self.on_ground = False

            self.last_space_time = 0.0

            return

        self.last_space_time = now

        if not self.flying and self.on_ground:

            self.velocity_y = JUMP_SPEED
            self.on_ground = False

    # ========================================================
    # FLIGHT
    # ========================================================

    def update_flight(self, keys, dt):

        speed = self.get_movement_speed()

        vertical = 0.0

        if keys[pygame.K_SPACE]:
            vertical += speed * dt

        if keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]:
            vertical -= speed * dt

        self.move_axis(1, vertical)

        self.velocity_y = 0.0
        self.on_ground = False

    # ========================================================
    # GRAVITY
    # ========================================================

    def update_gravity(self, dt):

        self.velocity_y -= GRAVITY * dt

        movement = self.velocity_y * dt

        moved = self.move_axis(1, movement)

        if not moved:

            if self.velocity_y < 0:
                self.on_ground = True

            self.velocity_y = 0.0

        else:

            self.on_ground = False

    # ========================================================
    # HORIZONTAL COLLISION MOVEMENT
    # ========================================================

    def move_horizontal(self, movement):

        self.move_axis(0, movement[0])
        self.move_axis(2, movement[2])

    # ========================================================
    # GROUND CHECK
    # ========================================================

    def check_ground(self):

        test_position = self.position.copy()

        test_position[1] -= 0.05

        return self.check_collision(test_position)

    # ========================================================
    # PLAYER POSITION
    # ========================================================

    def set_position(self, position):

        position = np.array(
            position,
            dtype=np.float32
        )

        if not self.check_collision(position):

            self.position = position
            self.velocity_y = 0.0

    def get_position(self):

        return self.position.copy()

    # ========================================================
    # MAIN UPDATE
    # ========================================================

    def update(
        self,
        dt,
        keys=None,
        mouse_delta=(0, 0),
        jump_pressed=False
    ):

        dt = min(dt, 0.05)

        if keys is None:
            keys = pygame.key.get_pressed()

        # ----------------------------------------------------
        # CAMERA
        # ----------------------------------------------------

        self.rotate_camera(
            mouse_delta[0],
            mouse_delta[1]
        )

        # ----------------------------------------------------
        # MOVEMENT MODIFIERS
        # ----------------------------------------------------

        self.sneaking = (
            keys[pygame.K_LSHIFT] or
            keys[pygame.K_RSHIFT]
        )

        self.running = (
            keys[pygame.K_LCTRL] or
            keys[pygame.K_RCTRL]
        )

        # Sneaking takes priority over running on foot.
        if self.sneaking and not self.flying:
            self.running = False

        # ----------------------------------------------------
        # JUMPING AND FLIGHT TOGGLE
        # ----------------------------------------------------

        if jump_pressed:
            self.handle_jump()

        # ----------------------------------------------------
        # DIRECTION
        # ----------------------------------------------------

        sy = math.sin(self.yaw)
        cy = math.cos(self.yaw)

        forward = np.array(
            [sy, 0.0, cy],
            dtype=np.float32
        )

        right = np.array(
            [cy, 0.0, -sy],
            dtype=np.float32
        )

        movement = np.zeros(
            3,
            dtype=np.float32
        )

        if keys[pygame.K_w]:
            movement += forward

        if keys[pygame.K_s]:
            movement -= forward

        if keys[pygame.K_d]:
            movement += right

        if keys[pygame.K_a]:
            movement -= right

        # ----------------------------------------------------
        # NORMALIZE MOVEMENT
        # ----------------------------------------------------

        length = np.linalg.norm(movement)

        if length > 0:

            movement /= length

            movement *= (
                self.get_movement_speed() * dt
            )

        # ----------------------------------------------------
        # HORIZONTAL MOVEMENT
        # ----------------------------------------------------

        self.move_horizontal(movement)

        # ----------------------------------------------------
        # VERTICAL MOVEMENT
        # ----------------------------------------------------

        if self.flying:

            self.update_flight(keys, dt)

        else:

            self.update_gravity(dt)

        # ----------------------------------------------------
        # FINAL GROUND CHECK
        # ----------------------------------------------------

        if not self.flying:

            if self.check_ground():
                self.on_ground = True

                if self.velocity_y < 0:
                    self.velocity_y = 0.0

    # ========================================================
    # TELEPORT
    # ========================================================

    def teleport(self, x, y, z):

        self.set_position(
            [x, y, z]
        )

    # ========================================================
    # SAVE PLAYER DATA
    # ========================================================

    def get_save_data(self):

        return {
            "position": self.position.tolist(),
            "yaw": self.yaw,
            "pitch": self.pitch,
            "flying": self.flying,
            "fov": self.fov
        }

    # ========================================================
    # LOAD PLAYER DATA
    # ========================================================

    def load_save_data(self, data):

        self.position = np.array(
            data["position"],
            dtype=np.float32
        )

        self.yaw = float(
            data.get("yaw", 0.0)
        )

        self.pitch = float(
            data.get("pitch", -0.2)
        )

        self.flying = bool(
            data.get("flying", False)
        )

        self.fov = float(
            data.get("fov", 70.0)
        )

        self.velocity_y = 0.0
        self.on_ground = False
