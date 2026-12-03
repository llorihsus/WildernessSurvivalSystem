# Wilderness Survival System

A text-based wilderness survival game written in Python for CS 3560 (Object-Oriented Programming). The player crosses a randomly generated map of terrain, managing food, water, movement points, and gold, and haggling with traders along the way.

## Running the game

Requires Python 3.12 or newer and the [rich](https://github.com/Textualize/rich) library, which draws the dashboard.

```bash
pip install rich
python WSS.py
```

You will be asked for a map width (4 to 20), a height (4 to 20), and a difficulty (`easy`, `medium`, or `hard`). Width decides how long the crossing is, so it has the biggest effect on how hard the game is: small maps can be crossed on starting supplies alone, while wider maps need items and trading. The game then opens a dashboard showing the map, the player's stats and inventory, the current square, and a log of recent events. The squares the player can see are highlighted, the player is shown as 🚶, and the east edge (the finish line) as 🏁.

The game runs one step at a time:

- **Enter**: the game picks a brain for what the player needs most, and the brain moves the player one square, or rests if the move costs more than the player has. Anything on the new square is collected.
- **u**: eat or drink an item from the inventory.
- **t**: trade with the trader on the player's square.
- **l**: show the full log, every turn since the start.
- **r**: restart on a newly generated map with the same width, height, and difficulty (asks first).
- **q**: quit.

When a game ends, press **r** to play again on a new map of the same size, or Enter to quit.

Before every move, water and food are measured as a share of their maximum, counting what is in the inventory. If either is below half, the player uses `WaterBrain` or `FoodBrain` to find whichever is lower. Otherwise the player is well supplied and uses `BalancedBrain`, which looks for gold.

The player starts with full water and food, and their maximum grows with the map's width: 20 plus 0.5 per square of width on easy, 1 per square on medium, and 1.8 per square on hard. Hard gets the most because its terrain costs more and has fewer resources.

The player starts on a random row of the first (west) column. The goal is the whole last (east) column, marked 🏁: you win by reaching any square on it, and lose if you run out of water or food. When part of the east edge comes into view, the player heads for the closest square on it; otherwise, if the brain has nothing to head for, the player steps east.

The map uses these emojis:

| Terrain  | Emoji |
|----------|-------|
| Plains   | 🌾 |
| Forest   | 🌲 |
| Swamp    | 🐊 |
| Desert   | 🐫 |
| Mountain | 🗻 |

## Project structure

| File | Contents |
|------|----------|
| [WSS.py](WSS.py) | Runs the game. Reads the game settings from the user, and its `Game` class plays the turns, the trade menu, and the inventory menu. |
| [dashboard.py](dashboard.py) | `Dashboard`: draws the game screen with rich. |
| [map.py](map.py) | `GameMap`: builds a grid of random terrain weighted by difficulty and handles the player entering, resting on, and collecting from squares. |
| [terrain.py](terrain.py) | `Terrain` and its subclasses `Plains`, `Forest`, `Swamp`, `Mountain`, `Desert`. |
| [item.py](item.py) | `Item` and its subclasses `Food`, `Water`, `Gold`. |
| [trader.py](trader.py) | `Trader` and its subclasses `GrumpyTrader`, `FickleTrader`, `FriendlyTrader`, plus the trade data types. |
| [player.py](player.py) | `Player`: the player's stats, inventory, position, brain, vision, and trades. |
| [brain.py](brain.py) | `Brain` and its subclasses `FoodBrain`, `WaterBrain`, `BalancedBrain`, which choose the player's path. |
| [vision.py](vision.py) | `Vision` and its subclasses `FocusedVision`, `CautiousVision`, `KeenEyedVision`, `FarSightVision`, which decide what the player can see and find paths. |
| [path.py](path.py) | `Path` and `Move` (N, S, E, W, NE, SE, NW, SW): a list of moves and their total costs. |

## How it works

### Map generation

Harder difficulties produce more of the expensive terrain types:

| Difficulty | Plains | Forest | Swamp / Desert / Mountain |
|------------|--------|--------|---------------------------|
| Easy       | 60%    | 25%    | 15% |
| Medium     | 35%    | 25%    | 40% |
| Hard       | 15%    | 20%    | 65% |

### Terrain

Entering a square costs water, food, and movement points. Movement points are the player's strength: entering a square lowers strength by its movement cost, and resting gives back 2, never going above the maximum. A player with no strength left isn't dead, just too tired to enter a square until they rest. Staying in a square to rest costs half the water and food (rounded up, so always at least 1 of each).

| Terrain  | Water | Food | Movement |
|----------|-------|------|----------|
| Plains   | 1 | 1 | 1 |
| Forest   | 1 | 2 | 2 |
| Swamp    | 1 | 3 | 3 |
| Desert   | 3 | 2 | 2 |
| Mountain | 3 | 3 | 4 |

Each square can hold up to three resources (one water source, one gold nugget, one food). Each one appears with a chance that depends on the difficulty: 50% on easy, 35% on medium, and 20% on hard. Gold is added to the player's gold and removed from the square. Food and water go into the inventory to be eaten or drunk later (if water or food runs out while the player is carrying some, they eat or drink it automatically instead of dying). Items are collected when the player enters a square, not while resting on it. Repeatable resources, such as River Water, stay in the square, so the player can collect them again by entering it again.

The terrain also decides how far the player can see while standing on it:

| Terrain        | Vision           | Visible squares |
|----------------|------------------|-----------------|
| Plains, Desert | `FarSightVision` | 2 north, 2 south, 2 east |
| Forest         | `KeenEyedVision` | 1 north, 1 south, 2 east |
| Swamp          | `FocusedVision`  | Northeast, east, and southeast only |
| Mountain       | `CautiousVision` | North, east, and south only |

### Traders

About a quarter of the squares have a trader (kept fairly rare so the game isn't too easy), who has an unlimited supply of gold, water, and food. Each trader is one of the four types below, chosen at random. The player can ask for gold, water, or food and pay with any of the others, or a mix. Every trade favors the trader slightly, so swapping back and forth never makes the player richer. All traders look the same to the player, but each type has a different personality:

- **Trader**: asks for a small profit on every trade and makes a few counter-offers before giving up.
- **GrumpyTrader**: wants a large margin, has little patience, and walks away from lowball offers.
- **FickleTrader**: re-rolls the margin it wants on every offer.
- **FriendlyTrader**: very patient, and lowers its margin with each counter-offer.

A trader who has made a deal, or who has lost patience, won't trade again for a few turns.

## Status

Playable. The map, terrain, items, traders, player, brains, vision, and the dashboard game loop are in place.
