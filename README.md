# Castle Warrior

A papercraft walking-castle game. Stride through five seasons — spring, summer, autumn, desert and winter — blasting enemy checkposts, watchtowers and a boss fortress in every stage.

The castle is a clockwork cottage on four mechanical legs, with a clock tower, teal spire, red pennant, chimney smoke and a rotating windmill, built in a folded-paper / origami style with Three.js.

## Play

Play it at https://sumonrh.github.io/castle-warrior/ — or open `index.html` in a browser. It is a single self-contained file, no build step and no dependencies to install.

## Save progress

Progress saves automatically in your browser (localStorage): coins, weapons owned and equipped, armor, stage unlocked and current stage, score and settings. Close the tab and come back on the same device and browser to continue where you left off. Clearing site data erases the save, and it does not sync across devices. A small trash icon in the HUD resets the save back to Stage 1.

## How to play

- Move the castle forward and back along the road, and steer within it.
- Fire the gun and the rocket launcher at checkposts blocking the road and watchtowers beside it. A checkpost must be destroyed before the castle can pass.
- Enemies fight back with fireball projectiles. Their health, damage, fire rate, accuracy and firing patterns — aimed shots, bursts and spread volleys, with randomised timing — scale up as you progress through the stages.
- Destroying enemies earns coins. Spend coins in the workshop on weapon upgrades, unlocked as you reach later stages:
  - **Machine Gun** (Stage 2) — faster fire
  - **Gatling Gun** (Stage 3) — spinning barrels, ramp-up fire rate
  - **Double Rocket Launcher** (Stage 3) — two rockets per volley
  - **Guided Rockets** (Stage 4) — rockets start unguided and can miss; this upgrade makes them home in on the target
  - Armor upgrades are also available.
- Each stage ends with a boss fortress and a chest. Castle health, enemy health and damage per shot are shown in the HUD and above enemies.
- Later stages mix in kamikaze sappers that run at the castle's legs, mortar towers with telegraphed target circles you must move out of, shielded checkposts whose side generator must be destroyed first, and repair drones that heal other enemies — kill those first.
- A seasonal threat pursues you from behind (flood, wildfire, leaf storm, sandstorm, blizzard), so camping at max range is risky. Bosses are shielded by two generators, gain new attack patterns mid-fight, and enrage at low health with sapper waves.
- Sustained gun fire builds heat and overheating locks the gun briefly. A damaged leg makes the castle limp and move slower until repaired in the workshop.
- Chained kills build a decaying streak multiplier, close-range kills and no-damage stage clears pay bonus coins, and after each boss you choose 1 of 3 upgrade cards.

## Difficulty levels

Choose from three difficulty tiers in the HUD or press **D**:

- **Rookie** — the balanced classic campaign baseline (1.0× enemy HP, damage, fire rate and rewards).
- **Veteran** — fortified enemies (+30% HP & damage), faster bursts, sharper aim, brisker pursuers, +35% score and +15% coin value.
- **Warlord** — relentless siege challenge (+65% HP & damage, rapid volleys, earlier boss enrages, fierce pursuers), +75% score and +30% coin value.

## Controls

- Hold **W / ↑** to walk forward, **S / ↓** to walk back (release to stop).
- **Space** jumps in place — time it to avoid mortar splash. **Space + ↑/W** leaps forward, **Space + ↓/S** leaps backward.
- Hold **Z** to fire the gun, **X** to fire rockets (F/J and R/K also work; mouse left-click = gun, right-click = rocket).
- **← / →** cycle the target lock between enemies; the castle turns toward the selected target.
- **U** opens the Upgrades workshop, **D** opens Difficulty select, **1–5** select a stage, **Esc** closes dialogs, **Enter** confirms on overlays.
- On-screen touch buttons (FORWARD, BACK, JUMP, FIRE, ROCKET) are supported on phones.

## Tech

- HTML5 / Three.js r186 PBR renderer with procedural IBL, `PCFSoftShadowMap`, ACES Filmic tone mapping, shimmering water, and world-anchored sculpted mountain ranges.
- 3D hero, weapon, enemy, boss, mountain, and chest models authored procedurally in **Blender 5.3** (`blender/generate_models.py` → `assets/models/*.glb` + `assets/models-bundle.js`).
