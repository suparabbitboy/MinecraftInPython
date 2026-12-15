
import os
import json
import math
import numpy as np
import pygame
import moderngl


# ============================================================
# CONFIGURATION
# ============================================================

WORLD_X = 1000
WORLD_Y = 128
WORLD_Z = 1000

CHUNK_SIZE = 16
TEX_SIZE = 16

SAVE_DIRECTORY = "saves"
TEXTURE_DIRECTORY = "textures"


# ============================================================
# TEXTURES
# ============================================================

TEX_FILES = [
    "grass_block_top.png",
    "grass_block_side.png",
    "dirt.png",
    "stone.png",
    "cobblestone.png",
    "oak_planks.png",
    "glass.png",
    "red_wool.png",
    "orange_wool.png",
    "yellow_wool.png",
    "lime_wool.png",
    "green_wool.png",
    "light_blue_wool.png",
    "blue_wool.png",
    "purple_wool.png",
    "black_wool.png",
    "white_wool.png",
    "oak_log.png",
    "oak_log_top.png",
    "oak_leaves.png",
]


# ============================================================
# BLOCK DEFINITIONS
# ============================================================

BLOCKS = {
    1: ("Grass Block", 1),
    2: ("Dirt", 2),
    3: ("Stone", 3),
    4: ("Cobblestone", 4),
    5: ("Oak Planks", 5),
    6: ("Glass", 6),
    7: ("Red Wool", 7),
    8: ("Orange Wool", 8),
    9: ("Yellow Wool", 9),
    10: ("Lime Wool", 10),
    11: ("Green Wool", 11),
    12: ("Light Blue Wool", 12),
    13: ("Blue Wool", 13),
    14: ("Purple Wool", 14),
    15: ("Black Wool", 15),
    16: ("White Wool", 16),
    17: ("Oak Log", 17),
    18: ("Oak Leaves", 19),
}


# ============================================================
# VERTEX SHADER
# ============================================================

VERTEX_SHADER = """
#version 330

in vec2 in_vert;
out vec2 uv;

void main() {
    uv = in_vert;
    gl_Position = vec4(in_vert, 0.0, 1.0);
}
"""


# ============================================================
# FRAGMENT SHADER
# ============================================================

FRAGMENT_SHADER = """
#version 330

uniform usampler3D u_world;
uniform sampler2DArray u_textures;

uniform vec3 u_cam_pos;
uniform mat3 u_cam_rot;
uniform vec2 u_resolution;
uniform vec3 u_world_size;
uniform float u_fov;

in vec2 uv;
out vec4 fragColor;


int get_tex_index(uint id, vec3 normal) {

    if (id == 1u) {
        if (normal.y > 0.5) return 0;
        if (normal.y < -0.5) return 2;
        return 1;
    }

    if (id == 17u) {
        if (abs(normal.y) > 0.5) return 18;
        return 17;
    }

    if (id == 18u) return 19;

    return int(id);
}


vec3 get_sky(vec3 rd) {

    float t = clamp(
        rd.y * 0.5 + 0.5,
        0.0,
        1.0
    );

    return mix(
        vec3(0.75, 0.88, 0.98),
        vec3(0.35, 0.65, 0.95),
        t
    );
}


bool trace_ray(
    vec3 ro,
    vec3 rd,
    int max_steps,
    out vec3 hit_pos,
    out vec3 normal,
    out uint block_id
) {

    vec3 safe_rd = rd;

    safe_rd.x = abs(rd.x) < 0.000001
        ? 0.000001 : rd.x;

    safe_rd.y = abs(rd.y) < 0.000001
        ? 0.000001 : rd.y;

    safe_rd.z = abs(rd.z) < 0.000001
        ? 0.000001 : rd.z;

    vec3 inv_rd = 1.0 / safe_rd;

    vec3 t0 = (vec3(0.0) - ro) * inv_rd;
    vec3 t1 = (u_world_size - ro) * inv_rd;

    vec3 tmin = min(t0, t1);
    vec3 tmax = max(t0, t1);

    float t_near = max(
        max(tmin.x, tmin.y),
        tmin.z
    );

    float t_far = min(
        min(tmax.x, tmax.y),
        tmax.z
    );

    if (t_near > t_far || t_far < 0.0)
        return false;

    float start = max(t_near, 0.0) + 0.0001;

    vec3 pos = ro + rd * start;

    ivec3 map_pos = ivec3(floor(pos));

    ivec3 step_dir = ivec3(
        sign(rd.x),
        sign(rd.y),
        sign(rd.z)
    );

    vec3 delta_dist = abs(inv_rd);

    vec3 side_dist = (
        (sign(rd) * (vec3(map_pos) - pos))
        + sign(rd) * 0.5 + 0.5
    ) * delta_dist;

    bvec3 mask = bvec3(false);

    if (t_near > 0.0) {
        mask = equal(tmin, vec3(t_near));
    }

    for (int i = 0; i < max_steps; i++) {

        if (
            any(lessThan(map_pos, ivec3(0))) ||
            any(greaterThanEqual(
                map_pos,
                ivec3(u_world_size)
            ))
        ) {
            break;
        }

        uint id = texelFetch(
            u_world,
            map_pos,
            0
        ).r;

        if (id > 0u) {

            block_id = id;

            normal = -vec3(mask) * vec3(step_dir);

            float distance = 0.0;

            if (i == 0 && t_near > 0.0) {
                distance = t_near;
            }
            else {

                vec3 plane = vec3(map_pos)
                    + 0.5
                    - 0.5 * vec3(step_dir);

                vec3 dist = (plane - ro) * inv_rd;

                distance = dot(
                    dist,
                    vec3(mask)
                );
            }

            hit_pos = ro + rd * distance;

            return true;
        }

        if (
            side_dist.x < side_dist.y &&
            side_dist.x < side_dist.z
        ) {

            side_dist.x += delta_dist.x;
            map_pos.x += step_dir.x;

            mask = bvec3(true, false, false);

        }
        else if (side_dist.y < side_dist.z) {

            side_dist.y += delta_dist.y;
            map_pos.y += step_dir.y;

            mask = bvec3(false, true, false);

        }
        else {

            side_dist.z += delta_dist.z;
            map_pos.z += step_dir.z;

            mask = bvec3(false, false, true);
        }
    }

    return false;
}


vec3 shade_block(
    vec3 hit_pos,
    vec3 normal,
    uint block_id
) {

    vec3 local = fract(hit_pos);

    vec2 tex_uv;

    if (abs(normal.x) > 0.5)
        tex_uv = vec2(local.z, 1.0 - local.y);

    else if (abs(normal.y) > 0.5)
        tex_uv = vec2(local.x, local.z);

    else
        tex_uv = vec2(local.x, 1.0 - local.y);

    int index = get_tex_index(block_id, normal);

    vec3 albedo = texture(
        u_textures,
        vec3(tex_uv, float(index))
    ).rgb;

    vec3 sun = normalize(
        vec3(0.5, 0.85, 0.35)
    );

    float diffuse = max(
        dot(normal, sun),
        0.0
    );

    vec3 light = vec3(0.35)
        + vec3(0.75) * diffuse;

    return albedo * light;
}


void main() {

    float fov_scale = tan(
        radians(u_fov) * 0.5
    );

    vec2 screen = uv;

    screen.x *= u_resolution.x / u_resolution.y;

    vec3 ray = normalize(
        u_cam_rot * vec3(
            screen.x * fov_scale,
            screen.y * fov_scale,
            1.0
        )
    );

    vec3 hit_pos;
    vec3 normal;
    uint block_id;

    vec3 color;

    if (
        trace_ray(
            u_cam_pos,
            ray,
            1200,
            hit_pos,
            normal,
            block_id
        )
    ) {

        color = shade_block(
            hit_pos,
            normal,
            block_id
        );

        float distance = length(
            hit_pos - u_cam_pos
        );

        float fog = clamp(
            (distance - 100.0) / 180.0,
            0.0,
            1.0
        );

        color = mix(
            color,
            vec3(0.53, 0.81, 0.92),
            fog
        );

    }
    else {

        color = get_sky(ray);

    }

    fragColor = vec4(color, 1.0);
}
"""


# ============================================================
# WORLD MANAGER
# ============================================================

class WorldManager:

    def __init__(
        self,
        name="New World",
        world_size=(WORLD_X, WORLD_Y, WORLD_Z),
        chunk_size=CHUNK_SIZE,
        multiplayer=False
    ):

        self.name = name

        self.size_x = world_size[0]
        self.size_y = world_size[1]
        self.size_z = world_size[2]

        self.chunk_size = chunk_size
        self.multiplayer = multiplayer

        self.world_dir = os.path.join(
            SAVE_DIRECTORY,
            self.safe_name(name)
        )

        self.metadata_file = os.path.join(
            self.world_dir,
            "world.json"
        )

        self.chunks_dir = os.path.join(
            self.world_dir,
            "chunks"
        )

        self.world = np.zeros(
            (
                self.size_x,
                self.size_y,
                self.size_z
            ),
            dtype=np.uint8
        )

        self.chunks = {}
        self.dirty_chunks = set()

        self.ctx = None
        self.program = None
        self.vao = None
        self.vbo = None

        self.world_texture = None
        self.texture_array = None

        self.initialized = False

        self.day_time = 0.0
        self.progress_callback = None

        self.spawn_position = np.array(
            [
                self.size_x / 2,
                30.0,
                self.size_z / 2
            ],
            dtype=np.float32
        )

    @staticmethod
    def safe_name(name):

        name = "".join(
            c for c in name
            if c.isalnum() or c in " _-"
        ).strip()

        return name or "New World"

    def chunk_key(self, x, z):

        return (
            x // self.chunk_size,
            z // self.chunk_size
        )

    def get_chunk_path(self, cx, cz):

        return os.path.join(
            self.chunks_dir,
            f"chunk_{cx}_{cz}.npz"
        )

    # ========================================================
    # WORLD CREATION
    # ========================================================

    def create(self):

        os.makedirs(
            self.chunks_dir,
            exist_ok=True
        )

        print("Generating world:", self.name)

        self.generate_terrain()
        if self.progress_callback:
            self.progress_callback(0.84, "Building chunk index...")
        self.build_chunk_index()

        if self.progress_callback:
            self.progress_callback(0.90, "Saving world...")
        self.save_metadata()

        self.dirty_chunks = set(
            self.chunks.keys()
        )

        self.save()
        if self.progress_callback:
            self.progress_callback(1.0, "World ready!")

        print(
            "World generated:",
            self.size_x,
            "x",
            self.size_y,
            "x",
            self.size_z
        )

    # ========================================================
    # TERRAIN GENERATION
    # ========================================================

    def generate_terrain(self):

        rng = np.random.default_rng(42)

        x = np.arange(
            self.size_x,
            dtype=np.float32
        )[:, None]

        z = np.arange(
            self.size_z,
            dtype=np.float32
        )[None, :]

        heights = (
            20
            + 6 * np.sin(x * 0.035)
                * np.cos(z * 0.035)
            + 3 * np.sin(x * 0.09 + z * 0.07)
            + 1.5 * np.cos(x * 0.16 - z * 0.12)
        ).astype(np.int16)

        heights = np.clip(
            heights,
            8,
            48
        )

        print("Creating terrain columns...")

        for ix in range(self.size_x):

            if self.progress_callback and (ix % 20 == 0 or ix == self.size_x - 1):
                self.progress_callback(0.05 + 0.75 * (ix / max(1, self.size_x - 1)),
                                       f"Generating terrain... {int(100 * ix / max(1, self.size_x - 1))}%")

            for iz in range(self.size_z):

                h = int(heights[ix, iz])

                self.world[
                    ix, :h - 3, iz
                ] = 3

                self.world[
                    ix, h - 3:h, iz
                ] = 2

                self.world[
                    ix, h, iz
                ] = 1

        self.generate_caves(rng)
        self.generate_trees(rng, heights)
        self.generate_starter_house()

        cx = self.size_x // 2
        cz = self.size_z // 2

        self.spawn_position = np.array(
            [
                float(cx),
                float(heights[cx, cz] + 2),
                float(cz)
            ],
            dtype=np.float32
        )

    # ========================================================
    # CAVES
    # ========================================================

    def generate_caves(self, rng):

        x = np.arange(
            self.size_x,
            dtype=np.float32
        )[:, None]

        z = np.arange(
            self.size_z,
            dtype=np.float32
        )[None, :]

        for y in range(4, 20):

            n1 = (
                np.sin(x * 0.035 + y * 0.24)
                + np.cos(z * 0.041 - y * 0.19)
            )

            n2 = (
                np.sin(x * 0.081 - z * 0.052)
                + np.cos(z * 0.077 + y * 0.31)
            )

            cave_mask = (
                (n1 + n2 * 0.5) > 1.45
            )

            cave_mask &= (
                self.world[:, y, :] == 3
            )

            self.world[:, y, :][cave_mask] = 0

        # Underground chambers

        for _ in range(140):

            cx = int(
                rng.integers(10, self.size_x - 10)
            )

            cy = int(
                rng.integers(5, 19)
            )

            cz = int(
                rng.integers(10, self.size_z - 10)
            )

            radius = int(
                rng.integers(3, 8)
            )

            x0 = max(0, cx - radius)
            x1 = min(self.size_x, cx + radius + 1)

            y0 = max(1, cy - radius)
            y1 = min(self.size_y, cy + radius + 1)

            z0 = max(0, cz - radius)
            z1 = min(self.size_z, cz + radius + 1)

            xx, yy, zz = np.ogrid[
                x0:x1,
                y0:y1,
                z0:z1
            ]

            mask = (
                (xx - cx) ** 2
                + (yy - cy) ** 2
                + (zz - cz) ** 2
            ) <= radius ** 2

            section = self.world[
                x0:x1,
                y0:y1,
                z0:z1
            ]

            section[
                mask & (section == 3)
            ] = 0

    # ========================================================
    # TREES
    # ========================================================

    def generate_trees(self, rng, heights):

        for _ in range(1200):

            tx = int(
                rng.integers(5, self.size_x - 5)
            )

            tz = int(
                rng.integers(5, self.size_z - 5)
            )

            ty = int(
                heights[tx, tz]
            ) + 1

            if ty + 8 >= self.size_y:
                continue

            height = int(
                rng.integers(4, 7)
            )

            self.world[
                tx,
                ty:ty + height,
                tz
            ] = 17

            for dy in range(
                height - 2,
                height + 2
            ):

                radius = 2 if dy < height else 1

                for dx in range(-radius, radius + 1):

                    for dz in range(-radius, radius + 1):

                        if (
                            abs(dx) == radius
                            and abs(dz) == radius
                            and rng.random() < 0.4
                        ):
                            continue

                        lx = tx + dx
                        ly = ty + dy
                        lz = tz + dz

                        if (
                            0 <= lx < self.size_x
                            and 0 <= ly < self.size_y
                            and 0 <= lz < self.size_z
                        ):

                            if self.world[lx, ly, lz] == 0:
                                self.world[lx, ly, lz] = 18

    # ========================================================
    # STARTER HOUSE
    # ========================================================

    def generate_starter_house(self):

        cx = self.size_x // 2
        cz = self.size_z // 2

        ground = np.flatnonzero(
            self.world[cx, :, cz]
        )

        if len(ground) == 0:
            return

        y = int(ground[-1]) + 1

        if y + 5 >= self.size_y:
            return

        self.world[
            cx - 2:cx + 3,
            y:y + 3,
            cz + 3
        ] = 4

        self.world[
            cx - 1:cx + 2,
            y + 1,
            cz + 3
        ] = 6

        self.world[
            cx - 2:cx + 3,
            y + 3,
            cz + 3
        ] = 5

    # ========================================================
    # CHUNK INDEX
    # ========================================================

    def build_chunk_index(self):

        self.chunks.clear()

        count_x = math.ceil(
            self.size_x / self.chunk_size
        )

        count_z = math.ceil(
            self.size_z / self.chunk_size
        )

        for cx in range(count_x):

            for cz in range(count_z):

                x0 = cx * self.chunk_size
                x1 = min(
                    x0 + self.chunk_size,
                    self.size_x
                )

                z0 = cz * self.chunk_size
                z1 = min(
                    z0 + self.chunk_size,
                    self.size_z
                )

                self.chunks[(cx, cz)] = self.world[
                    x0:x1,
                    :,
                    z0:z1
                ]

    # ========================================================
    # BLOCK ACCESS
    # ========================================================

    def get_block(self, x, y, z):

        if not (
            0 <= x < self.size_x
            and 0 <= y < self.size_y
            and 0 <= z < self.size_z
        ):
            return 0

        return int(
            self.world[x, y, z]
        )

    def set_block(self, x, y, z, block_id):

        if not (
            0 <= x < self.size_x
            and 0 <= y < self.size_y
            and 0 <= z < self.size_z
        ):
            return False

        self.world[x, y, z] = block_id

        self.dirty_chunks.add(
            self.chunk_key(x, z)
        )

        return True

    def get_spawn_position(self):

        return self.spawn_position.copy()

    # ========================================================
    # CHUNK SAVING
    # ========================================================

    def save_chunk(self, cx, cz):

        key = (cx, cz)

        if key not in self.chunks:
            return

        path = self.get_chunk_path(cx, cz)

        np.savez_compressed(
            path,
            blocks=self.chunks[key]
        )

    def save(self):

        os.makedirs(
            self.chunks_dir,
            exist_ok=True
        )

        dirty = list(self.dirty_chunks)
        total = max(1, len(dirty))
        for index, (cx, cz) in enumerate(dirty):
            self.save_chunk(cx, cz)
            if self.progress_callback and (index % 24 == 0 or index == total - 1):
                self.progress_callback(0.90 + 0.09 * ((index + 1) / total),
                                       f"Saving chunks... {index + 1}/{total}")

        self.dirty_chunks.clear()

        self.save_metadata()

        print("World saved:", self.name)

    def save_metadata(self):

        os.makedirs(
            self.world_dir,
            exist_ok=True
        )

        data = {
            "name": self.name,
            "size": [
                self.size_x,
                self.size_y,
                self.size_z
            ],
            "chunk_size": self.chunk_size,
            "spawn": self.spawn_position.tolist(),
            "day_time": self.day_time,
            "multiplayer": self.multiplayer
        }

        with open(
            self.metadata_file,
            "w"
        ) as file:

            json.dump(
                data,
                file,
                indent=4
            )

    # ========================================================
    # WORLD LOADING
    # ========================================================

    def load(self):

        if not os.path.exists(
            self.metadata_file
        ):
            return False

        print("Loading world:", self.name)

        with open(
            self.metadata_file,
            "r"
        ) as file:

            data = json.load(file)

        saved_size = tuple(
            data["size"]
        )

        if saved_size != (
            self.size_x,
            self.size_y,
            self.size_z
        ):

            raise ValueError(
                "Saved world dimensions do not match."
            )

        self.spawn_position = np.array(
            data["spawn"],
            dtype=np.float32
        )

        self.day_time = data.get(
            "day_time",
            0.0
        )

        self.build_chunk_index()

        total_chunks = max(1, len(self.chunks))
        for chunk_index, key in enumerate(self.chunks):

            if self.progress_callback and (chunk_index % 8 == 0 or chunk_index == total_chunks - 1):
                self.progress_callback(0.05 + 0.90 * (chunk_index / total_chunks),
                                       f"Loading chunks... {chunk_index + 1}/{total_chunks}")

            cx, cz = key

            path = self.get_chunk_path(cx, cz)

            if not os.path.exists(path):
                continue

            with np.load(
                path,
                allow_pickle=False
            ) as saved:

                blocks = saved["blocks"]

            if blocks.shape != self.chunks[key].shape:

                raise ValueError(
                    f"Invalid chunk dimensions: {path}"
                )

            self.chunks[key][:] = blocks

        self.dirty_chunks.clear()
        if self.progress_callback:
            self.progress_callback(1.0, "World ready!")

        print("World loaded:", self.name)

        return True

    # ========================================================
    # GPU INITIALIZATION
    # ========================================================

    def initialize_renderer(self, ctx):

        if self.initialized:
            return

        self.ctx = ctx

        self.program = ctx.program(
            vertex_shader=VERTEX_SHADER,
            fragment_shader=FRAGMENT_SHADER
        )

        vertices = np.array(
            [
                -1.0, -1.0,
                 1.0, -1.0,
                -1.0,  1.0,
                 1.0,  1.0
            ],
            dtype="f4"
        )

        self.vbo = ctx.buffer(vertices)

        self.vao = ctx.simple_vertex_array(
            self.program,
            self.vbo,
            "in_vert"
        )

        self.load_block_textures()

        gpu_data = np.ascontiguousarray(
            self.world.transpose(2, 1, 0)
        )

        self.world_texture = ctx.texture3d(
            (
                self.size_x,
                self.size_y,
                self.size_z
            ),
            1,
            gpu_data.tobytes(),
            dtype="u1"
        )

        self.world_texture.filter = (
            moderngl.NEAREST,
            moderngl.NEAREST
        )

        self.world_texture.repeat_x = False
        self.world_texture.repeat_y = False
        self.world_texture.repeat_z = False

        self.world_texture.use(location=0)

        self.program["u_world"].value = 0
        self.program["u_textures"].value = 1

        self.program["u_world_size"].value = (
            self.size_x,
            self.size_y,
            self.size_z
        )

        self.initialized = True

    # ========================================================
    # TEXTURE ARRAY
    # ========================================================

    def load_block_textures(self):

        layers = []

        for idx, filename in enumerate(TEX_FILES):

            path = os.path.join(
                TEXTURE_DIRECTORY,
                filename
            )

            if os.path.exists(path):

                surface = pygame.image.load(
                    path
                ).convert_alpha()

                surface = pygame.transform.scale(
                    surface,
                    (TEX_SIZE, TEX_SIZE)
                )

                data = pygame.image.tostring(
                    surface,
                    "RGBA",
                    False
                )

                array = np.frombuffer(
                    data,
                    dtype=np.uint8
                ).reshape(
                    TEX_SIZE,
                    TEX_SIZE,
                    4
                )

            else:

                print("Missing block texture:", path)

                array = np.zeros(
                    (
                        TEX_SIZE,
                        TEX_SIZE,
                        4
                    ),
                    dtype=np.uint8
                )

                array[:, :] = [
                    (idx * 47) % 255,
                    (idx * 91) % 255,
                    (idx * 133) % 255,
                    255
                ]

            layers.append(array)

        stacked = np.stack(
            layers,
            axis=0
        )

        self.texture_array = self.ctx.texture_array(
            (
                TEX_SIZE,
                TEX_SIZE,
                len(TEX_FILES)
            ),
            4,
            stacked.tobytes()
        )

        self.texture_array.filter = (
            moderngl.NEAREST,
            moderngl.NEAREST
        )

        self.texture_array.use(location=1)

    # ========================================================
    # GPU BLOCK UPDATES
    # ========================================================

    def update_gpu_block(self, x, y, z):

        if not self.initialized:
            return

        gpu_data = np.ascontiguousarray(
            self.world.transpose(2, 1, 0)
        )

        self.world_texture.write(
            gpu_data.tobytes()
        )

    # ========================================================
    # WORLD UPDATE
    # ========================================================

    def update(self, dt, player_position):

        self.day_time += dt

        if self.day_time >= 1200.0:
            self.day_time = 0.0

    # ========================================================
    # RENDERING
    # ========================================================

    def render(self, ctx, player):

        if not self.initialized:
            self.initialize_renderer(ctx)

        self.world_texture.use(location=0)
        self.texture_array.use(location=1)

        self.program["u_cam_pos"].value = tuple(
            player.get_eye_position()
        )

        self.program["u_cam_rot"].write(
            player.get_camera_rotation().T.tobytes()
        )

        self.program["u_resolution"].value = (
            pygame.display.get_window_size()
        )

        self.program["u_fov"].value = float(
            player.fov
        )

        self.ctx.viewport = (
            0,
            0,
            *pygame.display.get_window_size()
        )

        self.vao.render(
            moderngl.TRIANGLE_STRIP
        )

    # ========================================================
    # CLEANUP
    # ========================================================

    def release(self):

        if self.world_texture:
            self.world_texture.release()

        if self.texture_array:
            self.texture_array.release()

        if self.vao:
            self.vao.release()

        if self.vbo:
            self.vbo.release()

        if self.program:
            self.program.release()

        self.initialized = False
