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

## Controls

- Keyboard / mouse and on-screen touch buttons are both supported, including FIRE and ROCKET buttons on phones.

## Tech

- Single-file HTML game using Three.js, with procedural papercraft terrain, seasons, particles, sound and combat — all in `index.html`.
