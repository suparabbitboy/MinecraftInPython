# OpenMine 1.3 — multiplayer recovery build

This build completes the TCP client/server layer and replaces `main.py` with a game entry point that connects the existing menus, world manager, player controller, renderer, and multiplayer networking.

## Run

Use Python 3.10 or newer. Install dependencies from this folder:

```bash
python -m pip install -r requirements.txt
python main.py
```

A desktop OpenGL 3.3-capable graphics driver is required. The project expects to be launched with this folder as the working directory so its relative asset paths (`textures/`, `title.png`, `background.png`, and `openmine.ttf`) resolve.

## Multiplayer

- Choose **Multiplayer → Create Server** to generate and host a shared world.
- Choose **Multiplayer → Direct Connect** to join by address, optionally using `host:port`.
- LAN discovery announces servers on UDP port `25566`.
- Gameplay connections use TCP port `25565` by default.
- To allow friends outside your LAN, the host must allow/forward TCP `25565` (or the chosen custom port) through their firewall/router. LAN discovery is not an internet server directory.
- The host owns the saved world. Joining clients receive the current chunk data and should not save their downloaded copy over the host's world.

## Implemented multiplayer behavior

- Client/server handshake and protocol version check.
- LAN server discovery and saved server entries.
- Initial world transfer, sent as compressed chunk packets.
- Player position and rotation updates.
- Player join/leave events.
- Shared block breaking and placement, with the server applying and broadcasting edits.
- Multiplayer chat.
- Host-side world saving on shutdown.

## Current limitations

This is a recovered multiplayer foundation, not feature parity with Minecraft yet. Player visuals are simple projected silhouettes/nameplates rather than textured 3D player models. Shared inventory, crafting, entities/mobs, containers/chests, permissions, authentication, encryption, prediction/interpolation, and robust internet server status/ping queries are not implemented yet. Player movement is currently client-simulated and relayed by the server; block edits are server-applied. The server should only be exposed to people you trust.

The original project did not include a dependency manifest. `requirements.txt` has been added for the Python packages imported by the game.
