# OpenMine 1.4 — UI & Multiplayer Polish

## Changes
- Dirt menu background tiles are enlarged to 48x48 pixels using nearest-neighbour scaling.
- Main-menu subtitle moved lower beneath the logo.
- Added a world loading screen with terrain/chunk progress updates.
- Added beveled Minecraft-inspired button styling and hover feedback.
- Reworked the Options screen into two columns of slider-style controls and toggles.
- Options now update FOV and mouse sensitivity; fullscreen is stored visually but display-mode switching is deferred to avoid invalidating the active ModernGL context.
- Back to Game now explicitly restores mouse capture through a resume callback.
- Open to LAN now starts the authoritative server for the currently loaded singleplayer world.
- If the default TCP port is busy, the server falls back to an available ephemeral port and advertises the actual port.
- UI texture sampling is clamped to prevent repeating the screen image at texture edges.

## Notes
- The world remains shared: LAN clients connect to the same host-owned WorldManager.
- The attached screen recording showed the previous placeholder Open to LAN message. That placeholder has been replaced with a real callback.
- Python syntax and a two-client network smoke test passed in the build environment. The graphical interface still needs to be launched on a machine with Pygame and ModernGL installed.
