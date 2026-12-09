from __future__ import annotations
import random
from typing import TYPE_CHECKING, override

from item import Food, Water
from path import Path

# Only used in type hints, so they are skipped at runtime to avoid a circular import
if TYPE_CHECKING:
    from player import Player
    from vision import Vision

class Brain:
    attributes: dict[str, int]  # (movement points, other notable attributes)
    player: Player
    path: Path

    def __init__(self, player: Player):
        self.player = player
        self.attributes = {}

        self.path = Path()

    @property
    def player_pos(self) -> tuple[int, int]:
        """The player's current (x, y) coordinates."""
        return (self.player.curr_x, self.player.curr_y)

    @property
    def vision(self) -> Vision:
        """
        The player's current vision. It changes with the terrain the player
        is standing on, so it is read from the player each time.
        """
        return self.player.vision_scope

    def show_attributes(self) -> str:
        """
        Show the player's current attributes related to the brain.
        Will be overridden by subclasses to show specific attributes.
        """

        # movement points universal attribute for all brains
        self.attributes["movement_points"] = self.player.move_pts

        return f"Attributes: \n{self.attributes}"
    
    def get_path(self) -> Path:
        """
        Returns the path the player should take based on the brain's logic.
        Will be overridden by subclasses to specify path.
        """
        return self.path

    def make_move(self) -> bool:
        """
        Make 1 move based towards brain's chosen path.
        """
        player_x, player_y = self.player_pos

        if self.path.is_empty():
            print("No path to follow. Player will stay in place.")
            return self.stay()

        next_move = self.path.next_step()  # Take the next move off the front of the path

        # Update the player's position based on the next move
        player_x += next_move.value[0]
        player_y += next_move.value[1]

        # Update the player's position in the player object
        self.player.curr_x = player_x
        self.player.curr_y = player_y

        return True

    def stay(self) -> bool:
        """
        The player does not move this turn. Player receives +2 movement points.
        """
        self.player.change_move_pts(2)
        return False


class FoodBrain(Brain):
    """
    A brain that prioritizes finding and consuming food.
    """

    def __init__(self, player: Player):
        super().__init__(player)

    @override
    def show_attributes(self) -> str:
        """
        Show the player's current attributes related to the FoodBrain.
        """
        self.attributes["movement_points"] = self.player.move_pts
        self.attributes["current_food"] = self.player.curr_food

        self.attributes["max_food"] = self.player.max_food

        return f"FoodBrain Attributes: \n{self.attributes}"

    def get_path(self) -> Path:
        """
        Returns the path to the nearest food source based on the brain's logic.
        """
        vision = self.vision

        # Updates vision based on player's current position
        vision.update_vision(*self.player_pos)

        # obtains the path to the nearest terrain with food
        self.path = vision.closest_food()

        return self.path


class WaterBrain(Brain):
    """
    A brain that prioritizes finding and consuming water.
    """

    def __init__(self, player: Player):
        super().__init__(player)

    @override
    def show_attributes(self) -> str:
        """
        Show the player's current attributes related to the WaterBrain.
        """
        self.attributes["movement_points"] = self.player.move_pts
        self.attributes["current_water"] = self.player.curr_water
        
        self.attributes["max_water"] = self.player.max_water

        return f"WaterBrain Attributes: \n{self.attributes}"

    def get_path(self) -> Path:
        """
        Returns the path to the nearest water source based on the brain's logic.
        """
        vision = self.vision

        # Updates vision based on player's current position
        vision.update_vision(*self.player_pos)

        # obtains the path to the nearest terrain with water
        self.path = vision.closest_water()

        return self.path
    
    
class GreedyBrain(Brain):
    """
    A brain that prioritizes in finding gold.
    """

    def __init__(self, player: Player):
        super().__init__(player)

    @override
    def show_attributes(self) -> str:
        """
        Show the player's current attributes related to the GreedyBrain.
        """
        self.attributes["movement_points"] = self.player.move_pts
        self.attributes["current_gold"] = self.player.curr_gold             # gold has no maximum

        return f"GreedyBrain Attributes: \n{self.attributes}"

    def get_path(self) -> Path:
        """
        Returns the path to the nearest gold source based on the brain's logic.
        """
        vision = self.vision

        # Updates vision based on player's current position
        vision.update_vision(*self.player_pos)

        # obtains the path to the nearest terrain with gold
        self.path = vision.closest_gold()

        return self.path
    

class BalancedBrain(Brain):
    """
    A brain that balances the search for food, water, gold, and movement points
    based on the player's current needs.
    """

    def __init__(self, player: Player):
        super().__init__(player)

    @override
    def show_attributes(self) -> str:
        """
        Show the player's current attributes related to the BalancedBrain.
        """
        self.attributes["movement_points"] = self.player.move_pts
        self.attributes["current_food"] = self.player.curr_food
        self.attributes["max_food"] = self.player.max_food
        self.attributes["current_water"] = self.player.curr_water
        self.attributes["max_water"] = self.player.max_water
        self.attributes["current_gold"] = self.player.curr_gold

        return f"BalancedBrain Attributes: \n{self.attributes}"

    def get_path(self) -> Path:
        """
        Returns the path based on a balanced approach considering food, water,
        and gold.

        Water and food are measured as a share of their maximum, counting what
        the player is carrying in the inventory. If either is below
        NEED_THRESHOLD, head for whichever is lower (water first on a tie).
        Otherwise head for gold.
        """
        vision = self.vision

        # Updates vision based on player's current position
        vision.update_vision(*self.player_pos)

        water_share, food_share = supply_shares(self.player)

        if min(water_share, food_share) >= NEED_THRESHOLD:
            self.path = vision.closest_gold()
        elif water_share <= food_share:
            self.path = vision.closest_water()
        else:
            self.path = vision.closest_food()

        return self.path


# How low (as a share of the maximum) water or food has to be before the
# player goes looking for it instead of exploring for gold
NEED_THRESHOLD = 0.5


def supply_shares(player: Player) -> tuple[float, float]:
    """
    Return the player's water and food as shares of their maximum, counting
    what the player is carrying in the inventory.

    Args:
        player: The player to measure.

    Returns:
        (water_share, food_share)
    """
    carried_water = sum(item.bonus for item in player.inventory if isinstance(item, Water))
    carried_food = sum(item.bonus for item in player.inventory if isinstance(item, Food))

    water_share = (player.curr_water + carried_water) / player.max_water
    food_share = (player.curr_food + carried_food) / player.max_food
    return water_share, food_share

# Will not be using in final implementation, but is an alternative logic 
# flow for choosing brain type
def choose_brain_type(player: Player) -> type[Brain]:
    """
    Pick the brain for the player's next move based on what they need most.

    Water and food are measured as a share of their maximum, counting what
    the player is carrying in the inventory. If either is below
    NEED_THRESHOLD, the player looks for whichever is lower (water first on
    a tie). Otherwise the player is well supplied and uses BalancedBrain.

    Args:
        player: The player about to move.

    Returns:
        FoodBrain, WaterBrain, GreedyBrain, or BalancedBrain.
    """
    water_share, food_share = supply_shares(player)

    if min(water_share, food_share) >= NEED_THRESHOLD:
        return BalancedBrain
    return WaterBrain if water_share <= food_share else FoodBrain

# Used in final implementation.
def random_brain_type(difficulty_level: str) -> type[Brain]:
    """
    Randomly pick one brain type for the entirety of the game. Based on
    difficulty level.

    Args:
        difficulty_level: "easy", "medium", or "hard".

    Returns:
        FoodBrain, WaterBrain, GreedyBrain, or BalancedBrain.

    Raises:
        ValueError: If difficulty_level is not one of the three above.
    """
    
    brain_types = [FoodBrain, WaterBrain, GreedyBrain, BalancedBrain]
    
    match difficulty_level:
        case "easy":
            weights = [0, 0, 0, 100]
        case "medium":
            weights = [25, 25, 25, 25]
        case "hard":
            weights = [30, 30, 30, 10]
        case _:
            raise ValueError(f"Invalid difficulty level: {difficulty_level!r}")
    
    choice = random.choices(brain_types, weights=weights, k=1)[0]
    
    return choice