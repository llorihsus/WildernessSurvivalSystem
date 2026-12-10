# Wilderness Survival System

A text-based wilderness survival game written in Python for CS 3560 (Object-Oriented Programming). The player crosses a randomly generated map of terrain, managing food, water, movement points, and gold, and haggling with traders along the way.

## Running the game

Requires Python 3.12 or newer and the [rich](https://github.com/Textualize/rich) library. From the project folder, run:

```bash
pip install rich
python WSS.py
```

### Playing the game

You will be asked for a map width (4 to 20), a height (4 to 20), and a difficulty (`easy`, `medium`, or `hard`). Width decides how long the crossing is, so it has the biggest effect on how hard the game is: small maps can be crossed on starting supplies alone, while wider maps need items and trading. The game then opens a dashboard showing the map, the player's stats and inventory, the current square, and a log of recent events. The squares the player can see are highlighted, the player is shown as 🚶, and the goal as 🏁.

Reading the dashboard:

- **Map**: squares in the player's view have a background color for their terrain (yellow plains, orange desert, green forest, dark green swamp, blue mountain); squares out of view have none. The goal square is always red, traders in view show as 🏪, and squares the player has already walked on show 👣 on grey.
- **This square**: the terrain, its costs, the player's vision, whether there is a trader, how far the goal is, and the brain's planned moves.
- **Inventory**: each item has an emoji (💧 for every water item, and one per food, such as 🐇 for Rabbit), and identical items are counted, such as `River Water x2`. Type the item's number after pressing **u** to use one.
- **Legend**: a key to the map's symbols and terrain colors, drawn in the same colors as the map.

The game runs one step at a time:

- **Enter**: the player's brain moves the player one square, or rests if the move costs more than the player has. Anything on the new square is collected.
- **u**: eat or drink an item from the inventory.
- **t**: trade with the trader on the player's square (see Traders below).
- **l**: show the full log, every turn since the start.
- **r**: restart on a newly generated map with the same width, height, and difficulty (asks first).
- **q**: quit.

When a game ends, press **r** to play again on a new map of the same size, or Enter to quit.

The player starts with full water and food, and their maximum grows with the map's width: 20 plus 0.5 per square of width on easy, 1 per square on medium, and 1.8 per square on hard. Hard gets the most because its terrain costs more and has fewer resources.

The player starts on a random row of the first (west) column. The goal is a single square, marked 🏁, on a random row of the last (east) column. You win by reaching that square, and lose if you run out of water or food. When the goal comes into view, the player heads straight for it; otherwise, if the brain has nothing to head for, the player steps toward the goal.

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
| [brain.py](brain.py) | `Brain` and its subclasses `FoodBrain`, `WaterBrain`, `GreedyBrain`, `BalancedBrain`, which choose the player's path, plus `random_brain_type`, which picks the brain for a game. |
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

Each square can hold up to three resources (one water source, one gold nugget, one food). Each one appears with a chance that depends on the difficulty: 50% on easy, 35% on medium, and 20% on hard. Gold is added to the player's gold and removed from the square. Food and water go into the inventory to be eaten or drunk later. Items are collected when the player enters a square, not while resting on it. Repeatable resources, such as River Water, stay in the square, so the player can collect them again by entering it again.

The terrain also decides how far the player can see while standing on it:

| Terrain        | Vision           | Visible squares |
|----------------|------------------|-----------------|
| Plains, Desert | `FarSightVision` | 2 north, 2 south, 2 east |
| Forest         | `KeenEyedVision` | 1 north, 1 south, 2 east |
| Swamp          | `FocusedVision`  | Northeast, east, and southeast only |
| Mountain       | `CautiousVision` | North, east, and south only |

### Brains

When a game starts, one brain is picked at random, and it chooses the player's moves for the whole game. The log says which brain was picked. The chances depend on the difficulty:

| Difficulty | `BalancedBrain` | `WaterBrain` | `FoodBrain` | `GreedyBrain` |
|------------|-----------------|--------------|-------------|---------------|
| Easy       | 100% | 0%  | 0%  | 0%  |
| Medium     | 25%  | 25% | 25% | 25% |
| Hard       | 10%  | 30% | 30% | 30% |

- **WaterBrain** heads for the closest water in view.
- **FoodBrain** heads for the closest food in view.
- **GreedyBrain** heads for the closest gold in view.
- **BalancedBrain** measures water and food as a share of their maximum, counting what is in the inventory. If either is below half, it heads for whichever is lower (water first on a tie). Otherwise the player is well supplied, and it heads for gold.

### Traders

About a quarter of the squares have a trader (kept fairly rare so the game isn't too easy), who sells water and food. The player pays with gold and/or food and water items from their inventory, where each item is worth its bonus (a Rabbit, +4 food, counts as 4 food); traders never give out gold. Each trader has a randomly chosen personality. All traders look the same to the player, but each type accepts, counters, and rejects offers differently:

- **Trader**: asks for a small profit on every trade and makes a few counter-offers before giving up.
- **GrumpyTrader**: wants a large margin, has little patience, and walks away from lowball offers.
- **FickleTrader**: re-rolls the margin it wants on every offer.
- **FriendlyTrader**: very patient, and lowers its margin with each counter-offer.

A trader who has made a deal, or who has lost patience, won't trade again for a few turns.

Traders show on the map as 🏪 once they are in view. A player with `WaterBrain` or `FoodBrain` whose water (or food) is below half, counting the inventory, walks to a visible trader they haven't visited yet if they have at least 2 gold, or items of the other kind to swap. The log says when they arrive.

To trade, press **t** on a trader's square and answer the questions: what you want (water or food) and how many, then what you will pay with: gold, or items from your inventory (pick an item and how many, and optionally add gold). Items of the kind you are asking for can't be used to pay. A gold offer can also be typed in one go at the first question, such as `3 gold for 4 water`. When a trader counters by asking for more, it asks for more gold first, then more of your items. The trader then accepts, makes a counter-offer (which you can accept, answer with a new offer, or walk away from), or rejects the offer. Goods you buy go into your inventory as 💧 Water Flasks and 🍖 Trail Rations, worth +1 each, to use whenever you like.

## Status

Playable. The map, terrain, items, traders, player, brains, vision, and the dashboard game loop are in place.
