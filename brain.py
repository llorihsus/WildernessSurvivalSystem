from typing import override

from vision import Vision
from path import Path
from player import Player
from item import Food, Water, Gold

class Brain:
    attributes: dict[str, int]  # (movement points, other notable attributes)
    player: Player
    player_pos: tuple[int, int]  # (x, y) coordinates of the player
    vision: Vision
    path: Path

    def __init__(self, player: Player, vision: Vision):
        self.player = player
        self.player_pos = (player.curr_x, player.curr_y)
        self.attributes = {}

        self.path = Path()
        self.vision = vision

    def show_attributes(self) -> str:
        """
        Show the player's current attributes related to the brain.
        Will be overridden by subclasses to show specific attributes.
        """

        # movement points universal attribute for all brains
        self.attributes["movement_points"] = self.player.move_pts()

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
        path_to_take = self.path

        if path_to_take.is_empty():
            print("No path to follow. Player will stay in place.")
            stay = self.stay()
            return stay

        moves = path_to_take.path()
        if not moves:
            print("No moves available in the path. Player will stay in place.")
            stay = self.stay()
            return stay

        next_move = moves.pop()  # Get the next move from the path

        # Update the player's position based on the next move
        player_x += next_move.value[0]
        player_y += next_move.value[1]

        # Update the player's position in the player object
        self.player.curr_x = player_x
        self.player.curr_y = player_y

        self.player_pos = (player_x, player_y)
    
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

    def __init__(self, player: Player, vision: Vision):
        super().__init__(player, vision)

    @override
    def show_attributes(self) -> str:
        """
        Show the player's current attributes related to the FoodBrain.
        """
        self.attributes["movement_points"] = self.player.move_pts()
        self.attributes["current_food"] = self.player.curr_food()

        # max_food is a private attribute
        # self.attributes["max_food"] = self.player.__max_food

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

    def __init__(self, player: Player, vision: Vision):
        super().__init__(player, vision)

    @override
    def show_attributes(self) -> str:
        """
        Show the player's current attributes related to the WaterBrain.
        """
        self.attributes["movement_points"] = self.player.move_pts()
        self.attributes["current_water"] = self.player.curr_water()
        
        #self.attributes["max_water"] = self.player.__max_water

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


class BalancedBrain(Brain):
    """
    A brain that balances the search for food, water, gold, and movement points
    based on the player's current needs.
    """

    def __init__(self, player: Player, vision: Vision):
        super().__init__(player, vision)

    @override
    def show_attributes(self) -> str:
        """
        Show the player's current attributes related to the BalancedBrain.
        """
        self.attributes["movement_points"] = self.player.move_pts()
        self.attributes["current_food"] = self.player.curr_food()
        #self.attributes["max_food"] = self.player.__max_food
        self.attributes["current_water"] = self.player.curr_water()
        #self.attributes["max_water"] = self.player.__max_water
        self.attributes["current_gold"] = self.player.curr_gold()

        return f"BalancedBrain Attributes: \n{self.attributes}"

    def get_path(self) -> Path:
        """
        Returns the path based on a balanced approach considering food, water,
        gold, and movement points.
        """
        vision = self.vision

        # Updates vision based on player's current position
        vision.update_vision(*self.player_pos)

        # Logic to determine the best path based on current needs
        # This is a placeholder; actual thresholds is yet to be determined based on game design
        if self.player.curr_strength() < 5:
            self.path = Path()  # No path if strength is too low
        elif self.player.curr_food < 5:
            self.path = vision.closest_food()
        elif self.player.curr_water < 5:
            self.path = vision.closest_water()
        else:
            # Default to searching for gold if food and water are sufficient
            self.path = vision.closest_gold()

        return self.path