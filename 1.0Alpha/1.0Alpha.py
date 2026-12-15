import os
import math
import pygame
import moderngl
import numpy as np

# --- CONFIGURATION ---
WIDTH, HEIGHT = 1280, 720
WORLD_X, WORLD_Y, WORLD_Z = 150, 64, 150
TEX_SIZE = 16

# Player Physics Constants
PLAYER_RADIUS = 0.3
PLAYER_HEIGHT = 1.8
EYE_HEIGHT = 1.62
GRAVITY = 28.0
JUMP_SPEED = 9.0
WALK_SPEED = 6.5
FLY_SPEED = 16.0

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
uniform vec3 u_cam_pos;
uniform mat3 u_cam_rot;
uniform vec2 u_resolution;
uniform vec3 u_world_size;

in vec2 uv;
out vec4 fragColor;

int get_tex_index(uint block_id, vec3 normal) {
    if (block_id == 1u) {
        if (normal.y > 0.5) return 0;
        if (normal.y < -0.5) return 2;
        return 1;
    }
    if (block_id == 2u) return 2;
    if (block_id == 3u) return 3;
    if (block_id == 4u) return 4;
    if (block_id == 5u) return 5;
    return 0;
}

bool trace_ray(vec3 ro, vec3 rd, int max_steps, out vec3 hit_pos, out vec3 normal, out uint block_id) {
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
            if (id > 0u) {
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

void main() {
    vec2 screen = uv;
    screen.x *= u_resolution.x / u_resolution.y;
    vec3 rd = normalize(u_cam_rot * vec3(screen.x, screen.y, 1.2));

    vec3 hit_pos, normal;
    uint block_id;
    vec3 final_color;

    if (trace_ray(u_cam_pos, rd, 250, hit_pos, normal, block_id)) {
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
            if (trace_ray(hit_pos + normal * 0.002, sun_dir, 120, s_hit, s_norm, s_id)) {
                shadow = 0.35;
            }
        }

        vec3 light = vec3(0.35) + vec3(0.75) * diff * shadow;
        float dist = length(hit_pos - u_cam_pos);
        float fog = clamp((dist - 80.0) / 100.0, 0.0, 1.0);
        vec3 sky_color = vec3(0.53, 0.81, 0.92);

        final_color = mix(albedo * light, sky_color, fog);
    } else {
        float t = clamp(rd.y * 0.5 + 0.5, 0.0, 1.0);
        final_color = mix(vec3(0.75, 0.88, 0.98), vec3(0.35, 0.65, 0.95), t);
    }

    // Center Crosshair (Inverted color contrast)
    vec2 pixel_offset = abs(uv * 0.5 * u_resolution);
    bool horiz = (pixel_offset.x < 10.0 && pixel_offset.y < 1.5);
    bool vert  = (pixel_offset.y < 10.0 && pixel_offset.x < 1.5);
    if (horiz || vert) {
        final_color = mix(final_color, vec3(1.0) - final_color, 0.85);
    }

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
    """Checks if player's AABB overlaps any solid voxel or leaves world bounds."""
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
    """Prevents placing a block inside the player's own body."""
    bx, by, bz = block_pos
    px, py, pz = player_pos
    return (
            bx < px + PLAYER_RADIUS and bx + 1 > px - PLAYER_RADIUS and
            by < py + PLAYER_HEIGHT and by + 1 > py and
            bz < pz + PLAYER_RADIUS and bz + 1 > pz - PLAYER_RADIUS
    )


def load_texture_array(ctx, filenames):
    layers = []
    for name in filenames:
        if os.path.exists(name):
            surf = pygame.image.load(name).convert_alpha()
            surf = pygame.transform.scale(surf, (TEX_SIZE, TEX_SIZE))
            data = pygame.image.tostring(surf, "RGBA", False)
            arr = np.frombuffer(data, dtype=np.uint8).reshape((TEX_SIZE, TEX_SIZE, 4))
        else:
            print(f"Warning: '{name}' not found. Using magenta fallback.")
            arr = np.zeros((TEX_SIZE, TEX_SIZE, 4), dtype=np.uint8)
            arr[:, :] = [255, 0, 255, 255]
        layers.append(arr)

    stacked = np.stack(layers, axis=0)
    tex_array = ctx.texture_array((TEX_SIZE, TEX_SIZE, len(filenames)), 4, stacked.tobytes())
    tex_array.filter = (moderngl.NEAREST, moderngl.NEAREST)
    tex_array.repeat_x = True
    tex_array.repeat_y = True
    return tex_array


def generate_world():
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

    # Starter structure
    world[75:80, 22:25, 78] = 4  # Cobblestone wall
    world[75:80, 25, 78] = 5  # Oak planks roof
    return world


def main():
    pygame.init()
    pygame.display.set_mode((WIDTH, HEIGHT), pygame.OPENGL | pygame.DOUBLEBUF)
    pygame.event.set_grab(True)
    pygame.mouse.set_visible(False)

    ctx = moderngl.create_context()
    prog = ctx.program(vertex_shader=VERTEX_SHADER, fragment_shader=FRAGMENT_SHADER)

    vertices = np.array([-1.0, -1.0, 1.0, -1.0, -1.0, 1.0, 1.0, 1.0], dtype='f4')
    vbo = ctx.buffer(vertices)
    vao = ctx.simple_vertex_array(prog, vbo, 'in_vert')

    tex_files = [
        "grass_block_top.png",
        "grass_block_side.png",
        "dirt.png",
        "stone.png",
        "cobblestone.png",
        "oak_planks.png"
    ]
    tex_array = load_texture_array(ctx, tex_files)
    tex_array.use(location=1)

    world = generate_world()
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
    prog['u_resolution'].value = (WIDTH, HEIGHT)
    prog['u_world_size'].value = (WORLD_X, WORLD_Y, WORLD_Z)

    # Player State (player_pos is at the player's feet)
    player_pos = np.array([75.0, 25.0, 68.0], dtype=np.float32)
    vel_y = 0.0
    on_ground = False
    is_flying = False
    last_space_time = 0.0

    yaw, pitch = 0.0, -0.2
    selected_block = 1
    block_names = {1: "Grass", 2: "Dirt", 3: "Stone", 4: "Cobblestone", 5: "Oak Planks"}

    def update_caption():
        mode = "Flying" if is_flying else "Walking"
        pygame.display.set_caption(
            f"Voxel Raytracer | Block: {selected_block} ({block_names[selected_block]}) | Mode: {mode}")

    update_caption()
    clock = pygame.time.Clock()
    running = True

    while running:
        dt = min(clock.tick(60) / 1000.0, 0.05)  # Cap dt to prevent tunneling on lag spikes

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
                    running = False
                elif event.key in (pygame.K_1, pygame.K_2, pygame.K_3, pygame.K_4, pygame.K_5):
                    selected_block = event.key - pygame.K_0
                    update_caption()
                elif event.key == pygame.K_SPACE:
                    now = pygame.time.get_ticks() / 1000.0
                    if now - last_space_time < 0.3:
                        is_flying = not is_flying
                        vel_y = 0.0
                        update_caption()
                        last_space_time = 0.0
                    else:
                        last_space_time = now
                        if not is_flying and on_ground:
                            vel_y = JUMP_SPEED
                            on_ground = False
            elif event.type == pygame.MOUSEMOTION:
                dx, dy = event.rel
                yaw += dx * 0.0025
                pitch = max(-1.55, min(1.55, pitch - dy * 0.0025))
            elif event.type == pygame.MOUSEBUTTONDOWN:
                hit_block, place_pos = cpu_raycast(world, eye_pos, forward)
                updated = False
                if event.button == 1 and hit_block is not None:
                    world[hit_block[0], hit_block[1], hit_block[2]] = 0
                    updated = True
                elif event.button == 3 and place_pos is not None:
                    if (0 <= place_pos[0] < WORLD_X and
                            0 <= place_pos[1] < WORLD_Y and
                            0 <= place_pos[2] < WORLD_Z and
                            not block_overlaps_player(place_pos, player_pos)):
                        world[place_pos[0], place_pos[1], place_pos[2]] = selected_block
                        updated = True

                if updated:
                    world_tex.write(np.ascontiguousarray(world.transpose(2, 1, 0)).tobytes())

        # Horizontal Movement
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

        # Resolve X and Z collisions independently for smooth wall sliding
        player_pos[0] += move_dir[0]
        if check_collision(world, player_pos):
            player_pos[0] -= move_dir[0]

        player_pos[2] += move_dir[2]
        if check_collision(world, player_pos):
            player_pos[2] -= move_dir[2]

        # Vertical Movement (Flying vs. Gravity)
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

        eye_pos = player_pos + np.array([0.0, EYE_HEIGHT, 0.0], dtype=np.float32)
        prog['u_cam_pos'].value = tuple(eye_pos)
        prog['u_cam_rot'].write(cam_rot.T.tobytes())
        vao.render(moderngl.TRIANGLE_STRIP)

        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()
