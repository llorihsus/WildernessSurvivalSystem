from __future__ import annotations
from typing import TYPE_CHECKING

from item import Item

# Only used in type hints, so they are skipped at runtime to avoid a circular import
if TYPE_CHECKING:
    from brain import Brain
    from vision import Vision

class Player:
    def __init__(self, max_strength: int, max_water: int, max_food: int):
        """
        Create a player with full strength, water, and food.

        The brain and vision need the player to exist first, so they start
        as None. Set the brain with set_brain(); the vision is set by the
        GameMap each time the player enters a square, based on its terrain.
        """

        # using double underscore naming convention to show the variable is private
        self.__max_strength = max_strength
        self.__max_water = max_water
        self.__max_food = max_food

        self.__curr_strength = max_strength
        self.__curr_water = max_water
        self.__curr_food = max_food
        self.__curr_gold = 0

        self.__move_pts = 0
        self.__brain: Brain | None = None
        self.__vision_scope: Vision | None = None

        self.__inventory: list[Item] = []

        self.curr_x = 0
        self.curr_y = 0

    # Read only access to private attributes
    @property
    def max_strength(self):
        return self.__max_strength

    @property
    def max_water(self):
        return self.__max_water

    @property
    def max_food(self):
        return self.__max_food

    @property
    def curr_strength(self):
        return self.__curr_strength

    @property
    def curr_water(self):
        return self.__curr_water

    @property
    def curr_food(self):
        return self.__curr_food

    @property
    def curr_gold(self):
        return self.__curr_gold

    @property
    def move_pts(self):
        return self.__move_pts

    @property
    def brain(self):
        return self.__brain

    @property
    def vision_scope(self):
        return self.__vision_scope

    def set_brain(self, brain: Brain):
        self.__brain = brain

    def set_vision(self, vision_scope: Vision):
        self.__vision_scope = vision_scope

    @property
    def inventory(self):
        return list(self.__inventory)  # copy so callers can't edit it directly

    def change_curr_strength(self, amount : int):
        self.__curr_strength += amount

    def change_curr_water(self, amount : int):
        self.__curr_water += amount

    def change_curr_food(self, amount : int):
        self.__curr_food += amount

    def change_curr_gold(self, amount : int):
        self.__curr_gold += amount

    def change_move_pts(self, amount : int):
        self.__move_pts += amount

    # class methods

    def collect_item(self, item: Item):
        self.__inventory.append(item)

    def initiate_trade(self, item: Item):
        return None
    
    def accept_trade(self):
        return None

    def reject_trade(self):
        return None

    def get_curr_location(self):
        return None


    

            