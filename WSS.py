"""
Wilderness Survival System (WSS)

This file asks the user for the map size, difficulty, and the player's
brain, sets up the game, and starts it. The game itself runs in game.py
and is drawn by dashboard.py.
"""

import sys

from map import GameMap
from player import Player
from brain import FoodBrain, WaterBrain, BalancedBrain
from game import Game

# Print emojis correctly even when output is piped or redirected on Windows,
# where Python would otherwise fall back to an encoding without emojis.
sys.stdout.reconfigure(encoding="utf-8")

# The player's starting maximums
MAX_STRENGTH = 10
MAX_WATER = 20
MAX_FOOD = 20

BRAINS = {
    "1": FoodBrain,
    "2": WaterBrain,
    "3": BalancedBrain,
}


def get_dimension(name):
    """Ask the user for a positive map dimension."""
    while True:
        try:
            value = int(input(f"Enter map {name}: "))

            if value > 0:
                return value

            print(f"{name.capitalize()} must be greater than zero.")

        except ValueError:
            print(f"Please enter a whole number for the map {name}.")

def get_difficulty():
    """Ask the user to select a map difficulty."""
    while True:
        difficulty = input(
            "Enter map difficulty (easy, medium, or hard): "
        ).lower()

        if difficulty in {"easy", "medium", "hard"}:
            return difficulty

        print("Please enter easy, medium, or hard.")

def get_brain():
    """Ask the user which brain should guide the player."""
    print("Choose the player's brain:")
    print("  1. FoodBrain     - heads for the closest food")
    print("  2. WaterBrain    - heads for the closest water")
    print("  3. BalancedBrain - looks for whatever the player needs most")
    while True:
        choice = input("Enter 1, 2, or 3: ").strip()
        if choice in BRAINS:
            return BRAINS[choice]
        print("Please enter 1, 2, or 3.")


def main():
    """Set up and run the Wilderness Survival System."""
    print("Welcome to the Wilderness Survival System")

    width = get_dimension("width")
    height = get_dimension("height")
    difficulty = get_difficulty()
    brain_type = get_brain()

    game_map = GameMap(width, height, difficulty)
    player = Player(MAX_STRENGTH, MAX_WATER, MAX_FOOD)
    player.set_brain(brain_type(player))

    Game(game_map, player).run()

if __name__ == "__main__":
    main()
