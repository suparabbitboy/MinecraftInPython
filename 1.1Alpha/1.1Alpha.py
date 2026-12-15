import os
import math
import random
import pygame
import moderngl
import numpy as np

# --- CONFIGURATION ---
WIDTH, HEIGHT = 1280, 720
WORLD_X, WORLD_Y, WORLD_Z = 150, 64, 150
TEX_SIZE = 16
SAVE_FILE = "../world_save.npz"

# Player Physics Constants
PLAYER_RADIUS = 0.3
PLAYER_HEIGHT = 1.8
EYE_HEIGHT = 1.62
GRAVITY = 28.0
JUMP_SPEED = 9.0
WALK_SPEED = 6.5
FLY_SPEED = 16.0

# Texture Array Layer List (Indices 0..19)
TEX_FILES = [
    "grass_block_top.png",  # 0
    "grass_block_side.png",  # 1
    "dirt.png",  # 2
    "stone.png",  # 3
    "cobblestone.png",  # 4
    "oak_planks.png",  # 5
    "glass.png",  # 6
    "red_wool.png",  # 7
    "orange_wool.png",  # 8
    "yellow_wool.png",  # 9
    "lime_wool.png",  # 10
    "green_wool.png",  # 11
    "light_blue_wool.png",  # 12
    "blue_wool.png",  # 13
    "purple_wool.png",  # 14
    "black_wool.png",  # 15
    "white_wool.png",  # 16
    "oak_log.png",  # 17
    "oak_log_top.png",  # 18
    "oak_leaves.png",  # 19
]

# Block IDs (1..18) -> (Name, Icon Texture Layer Index)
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

# --- GLSL SHADERS ---
VERTEX_SHADER = """
#version 330
in vec2 in_vert;
out vec2 uv;
void main() {
    uv = in_vert;
    gl_Position = vec4(in_vert, 0.0, 1.0);
}
"""

FRAGMENT_SHADER = """
#version 330
uniform usampler3D u_world;
uniform sampler2DArray u_textures;
uniform sampler2D u_ui_tex;
uniform vec3 u_cam_pos;
uniform mat3 u_cam_rot;
uniform vec2 u_resolution;
uniform vec3 u_world_size;

in vec2 uv;
out vec4 fragColor;

int get_tex_index(uint block_id, vec3 normal) {
    if (block_id == 1u) { // Grass Block
        if (normal.y > 0.5) return 0;
        if (normal.y < -0.5) return 2;
        return 1;
    }
    if (block_id == 17u) { // Oak Log
        if (abs(normal.y) > 0.5) return 18;
        return 17;
    }
    if (block_id == 18u) return 19; // Oak Leaves
    return int(block_id); // IDs 2..16 map 1-to-1 to texture layers 2..16
}

vec3 get_sky(vec3 rd) {
    float t = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
    return mix(vec3(0.75, 0.88, 0.98), vec3(0.35, 0.65, 0.95), t);
}

// 3D DDA Voxel Raycast (ignore_id skips glass when tracing through it)
bool trace_ray(vec3 ro, vec3 rd, int max_steps, uint ignore_id, out vec3 hit_pos, out vec3 normal, out uint block_id) {
    vec3 inv_rd = 1.0 / rd;
    vec3 t0 = (vec3(0.0) - ro) * inv_rd;
    vec3 t1 = (u_world_size - ro) * inv_rd;
    vec3 tmin = min(t0, t1);
    vec3 tmax = max(t0, t1);
    float t_near = max(max(tmin.x, tmin.y), tmin.z);
    float t_far = min(min(tmax.x, tmax.y), tmax.z);

    if (t_near > t_far || t_far < 0.0) return false;

    float t_start = max(t_near, 0.0);
    vec3 pos = ro + rd * (t_start + 0.0001);

    ivec3 map_pos = ivec3(floor(pos));
    ivec3 step_dir = ivec3(sign(rd));
    vec3 delta_dist = abs(inv_rd);
    vec3 side_dist = (sign(rd) * (vec3(map_pos) - pos) + (sign(rd) * 0.5) + 0.5) * delta_dist;

    bvec3 mask = bvec3(false);
    if (t_near > 0.0) {
        mask = equal(vec3(t_near), tmin);
    }

    for (int i = 0; i < max_steps; i++) {
        if (any(lessThan(map_pos, ivec3(0))) || any(greaterThanEqual(map_pos, ivec3(u_world_size)))) {
            if (i > 0) break;
        } else {
            uint id = texelFetch(u_world, map_pos, 0).r;
            if (id > 0u && id != ignore_id) {
                block_id = id;
                normal = -vec3(mask) * vec3(step_dir);

                float d = 0.0;
                if (i == 0 && t_near > 0.0) {
                    d = t_near;
                } else {
                    vec3 dist_to_plane = (vec3(map_pos) - ro + 0.5 - 0.5 * vec3(step_dir)) * inv_rd;
                    d = dot(dist_to_plane, vec3(mask));
                }
                hit_pos = ro + rd * d;
                return true;
            }
        }

        if (side_dist.x < side_dist.y) {
            if (side_dist.x < side_dist.z) {
                side_dist.x += delta_dist.x;
                map_pos.x += step_dir.x;
                mask = bvec3(true, false, false);
            } else {
                side_dist.z += delta_dist.z;
                map_pos.z += step_dir.z;
                mask = bvec3(false, false, true);
            }
        } else {
            if (side_dist.y < side_dist.z) {
                side_dist.y += delta_dist.y;
                map_pos.y += step_dir.y;
                mask = bvec3(false, true, false);
            } else {
                side_dist.z += delta_dist.z;
                map_pos.z += step_dir.z;
                mask = bvec3(false, false, true);
            }
        }
    }
    return false;
}

vec3 shade_opaque(vec3 hit_pos, vec3 normal, uint block_id, vec3 rd) {
    vec3 local = fract(hit_pos);
    vec2 tex_uv;
    if (abs(normal.x) > 0.5) tex_uv = vec2(local.z, 1.0 - local.y);
    else if (abs(normal.y) > 0.5) tex_uv = vec2(local.x, local.z);
    else tex_uv = vec2(local.x, 1.0 - local.y);

    int tex_idx = get_tex_index(block_id, normal);
    vec3 albedo = texture(u_textures, vec3(tex_uv, float(tex_idx))).rgb;

    vec3 sun_dir = normalize(vec3(0.5, 0.85, 0.35));
    float diff = max(dot(normal, sun_dir), 0.0);

    float shadow = 1.0;
    if (diff > 0.0) {
        vec3 s_hit, s_norm;
        uint s_id;
        // Ignore glass (6u) for shadows so light passes through windows!
        if (trace_ray(hit_pos + normal * 0.002, sun_dir, 120, 6u, s_hit, s_norm, s_id)) {
            shadow = 0.35;
        }
    }

    vec3 light = vec3(0.35) + vec3(0.75) * diff * shadow;
    float dist = length(hit_pos - u_cam_pos);
    float fog = clamp((dist - 80.0) / 100.0, 0.0, 1.0);
    return mix(albedo * light, vec3(0.53, 0.81, 0.92), fog);
}

void main() {
    vec2 screen = uv;
    screen.x *= u_resolution.x / u_resolution.y;
    vec3 rd = normalize(u_cam_rot * vec3(screen.x, screen.y, 1.2));

    vec3 hit_pos, normal;
    uint block_id;
    vec3 final_color;

    if (trace_ray(u_cam_pos, rd, 250, 0u, hit_pos, normal, block_id)) {
        if (block_id == 6u) { // Transparent Glass Block
            vec3 local = fract(hit_pos);
            vec2 tex_uv;
            if (abs(normal.x) > 0.5) tex_uv = vec2(local.z, 1.0 - local.y);
            else if (abs(normal.y) > 0.5) tex_uv = vec2(local.x, local.z);
            else tex_uv = vec2(local.x, 1.0 - local.y);

            vec4 glass_tex = texture(u_textures, vec3(tex_uv, 6.0));

            // Continue ray behind the glass
            vec3 bg_hit, bg_norm;
            uint bg_id;
            vec3 bg_color;
            if (trace_ray(hit_pos + rd * 0.01, rd, 200, 6u, bg_hit, bg_norm, bg_id)) {
                bg_color = shade_opaque(bg_hit, bg_norm, bg_id, rd);
            } else {
                bg_color = get_sky(rd);
            }

            // Blend glass texture alpha + slight sky reflection tint
            float alpha = max(glass_tex.a, 0.15);
            final_color = mix(bg_color, glass_tex.rgb, alpha);
        } else {
            final_color = shade_opaque(hit_pos, normal, block_id, rd);
        }
    } else {
        final_color = get_sky(rd);
    }

    // Center Crosshair
    vec2 pixel_offset = abs(uv * 0.5 * u_resolution);
    if ((pixel_offset.x < 10.0 && pixel_offset.y < 1.5) || (pixel_offset.y < 10.0 && pixel_offset.x < 1.5)) {
        final_color = mix(final_color, vec3(1.0) - final_color, 0.85);
    }

    // Composite 2D Pygame UI (Hotbar & Inventory)
    vec2 ui_uv = vec2(uv.x * 0.5 + 0.5, 0.5 - uv.y * 0.5);
    vec4 ui_col = texture(u_ui_tex, ui_uv);
    final_color = mix(final_color, ui_col.rgb, ui_col.a);

    fragColor = vec4(final_color, 1.0);
}
"""


def cpu_raycast(world, ro, rd, max_dist=8.0):
    map_pos = np.floor(ro).astype(int)
    step_dir = np.sign(rd).astype(int)

    inv_rd = np.where(np.abs(rd) < 1e-6, 1e6, 1.0 / rd)
    delta_dist = np.abs(inv_rd)
    side_dist = (np.sign(rd) * (map_pos - ro) + (np.sign(rd) * 0.5) + 0.5) * delta_dist

    prev_pos = map_pos.copy()

    for _ in range(int(max_dist * 3)):
        if (0 <= map_pos[0] < WORLD_X and
                0 <= map_pos[1] < WORLD_Y and
                0 <= map_pos[2] < WORLD_Z):
            if world[map_pos[0], map_pos[1], map_pos[2]] > 0:
                return map_pos, prev_pos

        prev_pos = map_pos.copy()
        axis = np.argmin(side_dist)
        if side_dist[axis] > max_dist:
            break
        side_dist[axis] += delta_dist[axis]
        map_pos[axis] += step_dir[axis]

    return None, None


def check_collision(world, pos):
    min_x = int(math.floor(pos[0] - PLAYER_RADIUS))
    max_x = int(math.floor(pos[0] + PLAYER_RADIUS))
    min_y = int(math.floor(pos[1]))
    max_y = int(math.floor(pos[1] + PLAYER_HEIGHT))
    min_z = int(math.floor(pos[2] - PLAYER_RADIUS))
    max_z = int(math.floor(pos[2] + PLAYER_RADIUS))

    if min_x < 0 or max_x >= WORLD_X or min_z < 0 or max_z >= WORLD_Z or min_y < 0:
        return True

    for x in range(min_x, max_x + 1):
        for y in range(min_y, min(max_y + 1, WORLD_Y)):
            for z in range(min_z, max_z + 1):
                if world[x, y, z] > 0:
                    return True
    return False


def block_overlaps_player(block_pos, player_pos):
    bx, by, bz = block_pos
    px, py, pz = player_pos
    return (
            bx < px + PLAYER_RADIUS and bx + 1 > px - PLAYER_RADIUS and
            by < py + PLAYER_HEIGHT and by + 1 > py and
            bz < pz + PLAYER_RADIUS and bz + 1 > pz - PLAYER_RADIUS
    )


def load_textures(ctx, filenames):
    layers = []
    icons = {}
    for idx, name in enumerate(filenames):
        if os.path.exists(name):
            surf = pygame.image.load(name).convert_alpha()
            surf = pygame.transform.scale(surf, (TEX_SIZE, TEX_SIZE))
            data = pygame.image.tostring(surf, "RGBA", False)
            arr = np.frombuffer(data, dtype=np.uint8).reshape((TEX_SIZE, TEX_SIZE, 4))
        else:
            print(f"Warning: '{name}' not found. Using fallback color.")
            arr = np.zeros((TEX_SIZE, TEX_SIZE, 4), dtype=np.uint8)
            arr[:, :] = [(idx * 47) % 255, (idx * 91) % 255, (idx * 133) % 255, 255]
            surf = pygame.image.frombuffer(arr.tobytes(), (TEX_SIZE, TEX_SIZE), "RGBA")

        layers.append(arr)
        icons[idx] = pygame.transform.scale(surf, (36, 36))

    stacked = np.stack(layers, axis=0)
    tex_array = ctx.texture_array((TEX_SIZE, TEX_SIZE, len(filenames)), 4, stacked.tobytes())
    tex_array.filter = (moderngl.NEAREST, moderngl.NEAREST)
    tex_array.repeat_x = True
    tex_array.repeat_y = True
    return tex_array, icons


def plant_tree(world, tx, ty, tz):
    height = random.randint(4, 6)
    if ty + height + 2 >= WORLD_Y:
        return
    # Leaves canopy
    for dy in range(height - 2, height + 2):
        radius = 2 if dy < height else 1
        for dx in range(-radius, radius + 1):
            for dz in range(-radius, radius + 1):
                if abs(dx) == radius and abs(dz) == radius and random.random() < 0.4:
                    continue
                lx, ly, lz = tx + dx, ty + dy, tz + dz
                if 0 <= lx < WORLD_X and 0 <= ly < WORLD_Y and 0 <= lz < WORLD_Z:
                    if world[lx, ly, lz] == 0:
                        world[lx, ly, lz] = 18  # Oak Leaves
    # Trunk
    for dy in range(height):
        world[tx, ty + dy, tz] = 17  # Oak Log


def generate_world():
    random.seed(42)
    world = np.zeros((WORLD_X, WORLD_Y, WORLD_Z), dtype=np.uint8)
    x = np.arange(WORLD_X)[:, None]
    z = np.arange(WORLD_Z)[None, :]

    heights = (16 + 5 * np.sin(x * 0.08) * np.cos(z * 0.08) + 2 * np.sin(x * 0.2 + z * 0.15)).astype(int)

    for ix in range(WORLD_X):
        for iz in range(WORLD_Z):
            h = heights[ix, iz]
            world[ix, :h - 3, iz] = 3  # Stone
            world[ix, h - 3:h, iz] = 2  # Dirt
            world[ix, h, iz] = 1  # Grass

            # Scatter Oak Trees
            if 4 < ix < WORLD_X - 5 and 4 < iz < WORLD_Z - 5:
                if abs(ix - 75) > 8 or abs(iz - 73) > 8:  # Keep spawn clear
                    if random.random() < 0.012:
                        plant_tree(world, ix, h + 1, iz)

    # Starter showcase house (Cobblestone, Oak Planks, Glass)
    world[75:80, 22:25, 78] = 4  # Cobblestone
    world[76:79, 23, 78] = 6  # Glass window
    world[75:80, 25, 78] = 5  # Oak planks roof
    return world


def save_game(world, player_pos, hotbar, inventory, survival_mode):
    np.savez(
        SAVE_FILE,
        world=world,
        player_pos=player_pos,
        hotbar=np.array(hotbar, dtype=np.int32),
        inv_keys=np.array(list(inventory.keys()), dtype=np.int32),
        inv_vals=np.array(list(inventory.values()), dtype=np.int32),
        survival=np.array([1 if survival_mode else 0], dtype=np.int32)
    )
    print("World saved to", SAVE_FILE)


def load_game():
    if os.path.exists(SAVE_FILE):
        data = np.load(SAVE_FILE)
        world = data["world"]
        player_pos = data["player_pos"]
        hotbar = data["hotbar"].tolist()
        inventory = dict(zip(data["inv_keys"].tolist(), data["inv_vals"].tolist()))
        survival_mode = bool(data["survival"][0])
        print("Loaded saved world from", SAVE_FILE)
        return world, player_pos, hotbar, inventory, survival_mode
    return None


def render_ui(ui_surf, font, icons, hotbar, selected_slot, inventory, survival_mode, inv_open, status_msg):
    ui_surf.fill((0, 0, 0, 0))

    # Top-left HUD info
    mode_str = "SURVIVAL" if survival_mode else "CREATIVE"
    active_id = hotbar[selected_slot]
    block_name = BLOCKS[active_id][0] if active_id in BLOCKS else "Empty"
    hud = font.render(f"Mode: {mode_str} [M] | Holding: {block_name} | Inv: [E] | Save: [F5]", True, (255, 255, 255))
    pygame.draw.rect(ui_surf, (0, 0, 0, 140), (10, 10, hud.get_width() + 16, 30), border_radius=4)
    ui_surf.blit(hud, (18, 16))

    if status_msg:
        msg_surf = font.render(status_msg, True, (120, 255, 120))
        ui_surf.blit(msg_surf, (18, 48))

    # Bottom 9-slot Hotbar
    slot_size = 54
    pad = 6
    bar_w = 9 * slot_size + 10 * pad
    start_x = (WIDTH - bar_w) // 2
    start_y = HEIGHT - slot_size - 16
    pygame.draw.rect(ui_surf, (20, 20, 20, 190), (start_x, start_y, bar_w, slot_size + pad * 2), border_radius=6)

    for i in range(9):
        sx = start_x + pad + i * (slot_size + pad)
        sy = start_y + pad
        border_col = (255, 230, 80, 255) if i == selected_slot else (110, 110, 110, 220)
        border_w = 3 if i == selected_slot else 1
        pygame.draw.rect(ui_surf, (50, 50, 50, 200), (sx, sy, slot_size, slot_size))
        pygame.draw.rect(ui_surf, border_col, (sx, sy, slot_size, slot_size), border_w)

        b_id = hotbar[i]
        count = inventory.get(b_id, 0) if survival_mode else 999
        if b_id in BLOCKS and (not survival_mode or count > 0):
            icon_idx = BLOCKS[b_id][1]
            ui_surf.blit(icons[icon_idx], (sx + 9, sy + 9))
            if survival_mode:
                cnt_txt = font.render(str(count), True, (255, 255, 255))
                ui_surf.blit(cnt_txt, (sx + slot_size - cnt_txt.get_width() - 4, sy + slot_size - 18))

    # Full Inventory Grid (Opened with 'E')
    inv_rects = []
    if inv_open:
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((0, 0, 0, 150))
        ui_surf.blit(overlay, (0, 0))

        cols = 6
        rows = 3
        panel_w = cols * 64 + 40
        panel_h = rows * 64 + 75
        px = (WIDTH - panel_w) // 2
        py = (HEIGHT - panel_h) // 2 - 20
        pygame.draw.rect(ui_surf, (35, 35, 40, 245), (px, py, panel_w, panel_h), border_radius=8)
        pygame.draw.rect(ui_surf, (180, 180, 180, 255), (px, py, panel_w, panel_h), 2, border_radius=8)

        title = font.render("INVENTORY - Click a block to equip to active hotbar slot", True, (255, 255, 255))
        ui_surf.blit(title, (px + 20, py + 15))

        for idx, b_id in enumerate(sorted(BLOCKS.keys())):
            r = idx // cols
            c = idx % cols
            bx = px + 20 + c * 64
            by = py + 50 + r * 64
            rect = pygame.Rect(bx, by, 54, 54)
            inv_rects.append((rect, b_id))

            pygame.draw.rect(ui_surf, (65, 65, 70, 255), rect)
            pygame.draw.rect(ui_surf, (140, 140, 140, 255), rect, 1)

            count = inventory.get(b_id, 0)
            if not survival_mode or count > 0:
                ui_surf.blit(icons[BLOCKS[b_id][1]], (bx + 9, by + 9))
                if survival_mode:
                    cnt_txt = font.render(str(count), True, (255, 255, 255))
                    ui_surf.blit(cnt_txt, (bx + 50 - cnt_txt.get_width(), by + 36))

    return inv_rects


def main():
    pygame.init()
    pygame.display.set_mode((WIDTH, HEIGHT), pygame.OPENGL | pygame.DOUBLEBUF)
    pygame.display.set_caption("Minecraft")
    pygame.event.set_grab(True)
    pygame.mouse.set_visible(False)
    font = pygame.font.SysFont("consolas", 16, bold=True)

    ctx = moderngl.create_context()
    prog = ctx.program(vertex_shader=VERTEX_SHADER, fragment_shader=FRAGMENT_SHADER)

    vertices = np.array([-1.0, -1.0, 1.0, -1.0, -1.0, 1.0, 1.0, 1.0], dtype='f4')
    vbo = ctx.buffer(vertices)
    vao = ctx.simple_vertex_array(prog, vbo, 'in_vert')

    tex_array, icons = load_textures(ctx, TEX_FILES)
    tex_array.use(location=1)

    # 2D UI Overlay Texture
    ui_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    ui_tex = ctx.texture((WIDTH, HEIGHT), 4)
    ui_tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
    ui_tex.use(location=2)

    # Load saved game or generate new world
    loaded = load_game()
    if loaded:
        world, player_pos, hotbar, inventory, survival_mode = loaded
    else:
        world = generate_world()
        player_pos = np.array([75.0, 25.0, 68.0], dtype=np.float32)
        hotbar = [1, 2, 3, 4, 5, 6, 7, 17, 18]
        inventory = {b_id: 16 for b_id in BLOCKS}
        survival_mode = False

    world_tex = ctx.texture3d(
        (WORLD_X, WORLD_Y, WORLD_Z),
        1,
        np.ascontiguousarray(world.transpose(2, 1, 0)).tobytes(),
        dtype='u1'
    )
    world_tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
    world_tex.use(location=0)

    prog['u_world'].value = 0
    prog['u_textures'].value = 1
    prog['u_ui_tex'].value = 2
    prog['u_resolution'].value = (WIDTH, HEIGHT)
    prog['u_world_size'].value = (WORLD_X, WORLD_Y, WORLD_Z)

    vel_y = 0.0
    on_ground = False
    is_flying = False
    last_space_time = 0.0
    yaw, pitch = 0.0, -0.2

    selected_slot = 0
    inv_open = False
    inv_rects = []
    status_msg = ""
    status_timer = 0.0

    clock = pygame.time.Clock()
    running = True

    while running:
        dt = min(clock.tick(60) / 1000.0, 0.05)
        if status_timer > 0:
            status_timer -= dt
            if status_timer <= 0:
                status_msg = ""

        cy, sy = math.cos(yaw), math.sin(yaw)
        cp, sp = math.cos(pitch), math.sin(pitch)
        forward = np.array([sy * cp, sp, cy * cp], dtype=np.float32)
        right = np.array([cy, 0.0, -sy], dtype=np.float32)
        up = np.cross(forward, right)
        cam_rot = np.column_stack((right, up, forward)).astype(np.float32)
        eye_pos = player_pos + np.array([0.0, EYE_HEIGHT, 0.0], dtype=np.float32)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    if inv_open:
                        inv_open = False
                        pygame.event.set_grab(True)
                        pygame.mouse.set_visible(False)
                    else:
                        save_game(world, player_pos, hotbar, inventory, survival_mode)
                        running = False
                elif event.key == pygame.K_e:
                    inv_open = not inv_open
                    pygame.event.set_grab(not inv_open)
                    pygame.mouse.set_visible(inv_open)
                elif event.key == pygame.K_m:
                    survival_mode = not survival_mode
                    if survival_mode:
                        is_flying = False
                    status_msg = f"Switched to {'Survival' if survival_mode else 'Creative'} Mode"
                    status_timer = 2.0
                elif event.key == pygame.K_F5:
                    save_game(world, player_pos, hotbar, inventory, survival_mode)
                    status_msg = "World Saved!"
                    status_timer = 2.0
                elif pygame.K_1 <= event.key <= pygame.K_9:
                    selected_slot = event.key - pygame.K_1
                elif event.key == pygame.K_SPACE and not inv_open:
                    now = pygame.time.get_ticks() / 1000.0
                    if not survival_mode and now - last_space_time < 0.3:
                        is_flying = not is_flying
                        vel_y = 0.0
                        last_space_time = 0.0
                    else:
                        last_space_time = now
                        if not is_flying and on_ground:
                            vel_y = JUMP_SPEED
                            on_ground = False

            elif event.type == pygame.MOUSEWHEEL and not inv_open:
                selected_slot = (selected_slot - event.y) % 9

            elif event.type == pygame.MOUSEMOTION and not inv_open:
                dx, dy = event.rel
                yaw += dx * 0.0025
                pitch = max(-1.55, min(1.55, pitch - dy * 0.0025))

            elif event.type == pygame.MOUSEBUTTONDOWN:
                if inv_open and event.button == 1:
                    mx, my = event.pos
                    for rect, b_id in inv_rects:
                        if rect.collidepoint(mx, my):
                            if not survival_mode or inventory.get(b_id, 0) > 0:
                                hotbar[selected_slot] = b_id
                elif not inv_open:
                    hit_block, place_pos = cpu_raycast(world, eye_pos, forward)
                    updated = False
                    if event.button == 1 and hit_block is not None:  # Break Block
                        broken_id = int(world[hit_block[0], hit_block[1], hit_block[2]])
                        world[hit_block[0], hit_block[1], hit_block[2]] = 0
                        updated = True
                        if survival_mode and broken_id in BLOCKS:
                            inventory[broken_id] = inventory.get(broken_id, 0) + 1
                            if hotbar[selected_slot] == 0:
                                hotbar[selected_slot] = broken_id

                    elif event.button == 3 and place_pos is not None:  # Place Block
                        b_id = hotbar[selected_slot]
                        has_item = (not survival_mode) or (inventory.get(b_id, 0) > 0)
                        if (b_id in BLOCKS and has_item and
                                0 <= place_pos[0] < WORLD_X and
                                0 <= place_pos[1] < WORLD_Y and
                                0 <= place_pos[2] < WORLD_Z and
                                not block_overlaps_player(place_pos, player_pos)):
                            world[place_pos[0], place_pos[1], place_pos[2]] = b_id
                            updated = True
                            if survival_mode:
                                inventory[b_id] -= 1

                    if updated:
                        world_tex.write(np.ascontiguousarray(world.transpose(2, 1, 0)).tobytes())

        # Movement & Physics (Paused while Inventory is open)
        if not inv_open:
            keys = pygame.key.get_pressed()
            move_speed = FLY_SPEED if is_flying else WALK_SPEED
            flat_forward = np.array([sy, 0.0, cy], dtype=np.float32)
            move_dir = np.zeros(3, dtype=np.float32)

            if keys[pygame.K_w]: move_dir += flat_forward
            if keys[pygame.K_s]: move_dir -= flat_forward
            if keys[pygame.K_d]: move_dir += right
            if keys[pygame.K_a]: move_dir -= right

            norm = np.linalg.norm(move_dir)
            if norm > 0:
                move_dir = (move_dir / norm) * move_speed * dt

            player_pos[0] += move_dir[0]
            if check_collision(world, player_pos):
                player_pos[0] -= move_dir[0]

            player_pos[2] += move_dir[2]
            if check_collision(world, player_pos):
                player_pos[2] -= move_dir[2]

            if is_flying:
                dy = 0.0
                if keys[pygame.K_SPACE]: dy += FLY_SPEED * dt
                if keys[pygame.K_LSHIFT]: dy -= FLY_SPEED * dt
                player_pos[1] += dy
                if check_collision(world, player_pos):
                    player_pos[1] -= dy
            else:
                vel_y -= GRAVITY * dt
                player_pos[1] += vel_y * dt
                if check_collision(world, player_pos):
                    player_pos[1] -= vel_y * dt
                    if vel_y < 0:
                        on_ground = True
                    vel_y = 0.0
                else:
                    on_ground = False

        # Update 2D UI Texture
        inv_rects = render_ui(ui_surf, font, icons, hotbar, selected_slot, inventory, survival_mode, inv_open,
                              status_msg)
        ui_tex.write(pygame.image.tostring(ui_surf, "RGBA", False))

        # Render 3D Scene + UI
        eye_pos = player_pos + np.array([0.0, EYE_HEIGHT, 0.0], dtype=np.float32)
        prog['u_cam_pos'].value = tuple(eye_pos)
        prog['u_cam_rot'].write(cam_rot.T.tobytes())
        vao.render(moderngl.TRIANGLE_STRIP)

        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()

