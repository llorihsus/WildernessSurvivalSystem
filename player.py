"""
This file contains the Player class: the traveller who crosses the map,
keeping track of their supplies, position, brain, vision, and trades.
"""
from __future__ import annotations
from typing import TYPE_CHECKING

from item import Item, Food, Water
from trader import TradeResponse, TradeStatus

# Only used in type hints, so they are skipped at runtime to avoid a circular import
if TYPE_CHECKING:
    from brain import Brain
    from vision import Vision
    from trader import Trader, TradeOffer


class Player:
    """
    The traveller crossing the map.

    Strength, water, and food are kept between 0 and their maximum, and gold
    never drops below 0. Movement points are the player's current strength:
    spending movement points to enter a square lowers strength, and resting
    gives it back (up to the maximum). The player is alive as long as neither
    water nor food has run out; a player with no strength left is only
    exhausted and has to rest.
    """

    def __init__(self, max_strength: int, max_water: int, max_food: int):
        """
        Create a player with full strength, water, and food, and no gold.
        Movement points are the player's current strength, so they start
        at the max strength too.

        The brain and vision need the player to exist first, so they start
        as None. Set the brain with set_brain(); the vision is set by the
        GameMap each time the player enters a square, based on its terrain.

        Args:
            max_strength: The most strength the player can have. Also the
                number of movement points the player starts with.
            max_water: The most water the player can carry.
            max_food: The most food the player can carry.
        """

        # using double underscore naming convention to show the variable is private
        self.__max_strength = max_strength
        self.__max_water = max_water
        self.__max_food = max_food

        self.__curr_strength = max_strength
        self.__curr_water = max_water
        self.__curr_food = max_food
        self.__curr_gold = 0

        self.__brain: Brain | None = None
        self.__vision_scope: Vision | None = None

        self.__inventory: list[Item] = []        # food and water collected but not used yet
        self.__trading_with: Trader | None = None  # trader in the current negotiation

        self.curr_x = 0
        self.curr_y = 0

    # Read only access to private attributes
    @property
    def max_strength(self) -> int:
        """The most strength the player can have."""
        return self.__max_strength

    @property
    def max_water(self) -> int:
        """The most water the player can carry."""
        return self.__max_water

    @property
    def max_food(self) -> int:
        """The most food the player can carry."""
        return self.__max_food

    @property
    def curr_strength(self) -> int:
        """The player's current strength."""
        return self.__curr_strength

    @property
    def curr_water(self) -> int:
        """The player's current water."""
        return self.__curr_water

    @property
    def curr_food(self) -> int:
        """The player's current food."""
        return self.__curr_food

    @property
    def curr_gold(self) -> int:
        """The player's current gold."""
        return self.__curr_gold

    @property
    def move_pts(self) -> int:
        """The player's current movement points, which are their current strength."""
        return self.__curr_strength

    @property
    def brain(self) -> Brain | None:
        """The brain that decides where the player goes."""
        return self.__brain

    @property
    def vision_scope(self) -> Vision | None:
        """What the player can currently see; set by the terrain they stand on."""
        return self.__vision_scope

    @property
    def inventory(self) -> list[Item]:
        """A copy of the food and water items the player is carrying."""
        return list(self.__inventory)  # copy so callers can't edit it directly

    def inventory_groups(self) -> list[tuple[Item, int]]:
        """
        The inventory with identical items grouped together.

        Items with the same name count as identical. Groups are listed in
        the order their first item was collected.

        Returns:
            A list of (item, count) pairs, such as (River Water, 2).
        """
        counts: dict[str, int] = {}
        first: dict[str, Item] = {}
        for item in self.__inventory:
            if item.name not in counts:
                counts[item.name] = 0
                first[item.name] = item
            counts[item.name] += 1
        return [(first[name], counts[name]) for name in counts]

    def use_item_named(self, name: str) -> Item:
        """
        Eat or drink one item with the given name from the inventory.

        The most recently collected copy is used, so the order of the groups
        in inventory_groups() stays the same.

        Args:
            name: The item's name, such as "River Water".

        Returns:
            The item that was used.

        Raises:
            ValueError: If the player has no item with that name.
        """
        for index in range(len(self.__inventory) - 1, -1, -1):
            if self.__inventory[index].name == name:
                return self.use_item(index)
        raise ValueError(f"No {name} in the inventory.")

    def set_brain(self, brain: Brain):
        """Give the player the brain that decides where they go."""
        self.__brain = brain

    def set_vision(self, vision_scope: Vision):
        """Give the player the vision they see the map with."""
        self.__vision_scope = vision_scope

    # Changing the player's stats. Each one keeps the stat inside its limits.
    def change_curr_strength(self, amount: int):
        """Add to (or subtract from) strength, kept between 0 and max strength."""
        self.__curr_strength = _clamp(self.__curr_strength + amount, self.__max_strength)

    def change_curr_water(self, amount: int):
        """Add to (or subtract from) water, kept between 0 and max water."""
        self.__curr_water = _clamp(self.__curr_water + amount, self.__max_water)
        if self.__curr_water == 0:
            self._use_item_in_emergency(Water)

    def change_curr_food(self, amount: int):
        """Add to (or subtract from) food, kept between 0 and max food."""
        self.__curr_food = _clamp(self.__curr_food + amount, self.__max_food)
        if self.__curr_food == 0:
            self._use_item_in_emergency(Food)

    def change_curr_gold(self, amount: int):
        """Add to (or subtract from) gold, which never drops below 0."""
        self.__curr_gold = _clamp(self.__curr_gold + amount)

    def change_move_pts(self, amount: int):
        """
        Add to (or subtract from) movement points, kept between 0 and max strength.

        Movement points are the player's strength, so spending them lowers
        strength and resting raises it.
        """
        self.change_curr_strength(amount)

    # class methods

    def collect_item(self, item: Item):
        """
        Put a collected food or water item in the inventory to use later.

        Gold is handled by the GameMap, which adds it straight to the
        player's gold with change_curr_gold.

        Args:
            item: The food or water item that was collected.
        """
        self.__inventory.append(item)

    def use_item(self, index: int) -> Item:
        """
        Eat or drink an item from the inventory.

        The item is removed from the inventory and its bonus is added to the
        player's food (for Food) or water (for Water), up to the maximum.

        Args:
            index: The item's position in the inventory, starting at 0.

        Returns:
            The item that was used.

        Raises:
            IndexError: If there is no item at that position.
        """
        item = self.__inventory.pop(index)
        if isinstance(item, Food):
            self.change_curr_food(item.bonus)
        elif isinstance(item, Water):
            self.change_curr_water(item.bonus)
        return item

    def _use_item_in_emergency(self, kind: type[Item]):
        """
        Eat or drink from the inventory when water or food has run out.

        The player does this on their own, with the item that restores the
        most, so a player who is carrying supplies never dies with them
        unused. Nothing happens if the inventory has no item of that kind.

        Args:
            kind: Water or Food, whichever just ran out.
        """
        matches = [i for i, item in enumerate(self.__inventory) if isinstance(item, kind)]
        if not matches:
            return
        item = self.use_item(max(matches, key=lambda i: self.__inventory[i].bonus))
        verb = "drank" if kind is Water else "ate"
        print(f"You were about to run out, so you {verb} the {item.name}.")

    def is_alive(self) -> bool:
        """True while the player still has water and food."""
        return self.__curr_water > 0 and self.__curr_food > 0

    def get_curr_location(self) -> tuple[int, int]:
        """The player's current (x, y) position on the map."""
        return (self.curr_x, self.curr_y)

    # Trading

    def initiate_trade(self, trader: Trader, offer: TradeOffer) -> TradeResponse:
        """
        Make an offer to a trader.

        If the trader answers with a counter-offer, the player stays in the
        negotiation and can respond with accept_trade or reject_trade.

        Args:
            trader: The trader to trade with.
            offer: What the player gives and what they want in return.

        Returns:
            The trader's response.
        """
        response = trader.trade(self, offer)
        self.__trading_with = trader if response.countered else None
        return response

    def accept_trade(self) -> TradeResponse:
        """
        Accept the counter-offer from the trader the player is negotiating with.

        Returns:
            The trader's response, or an INVALID response if the player is
            not negotiating with anyone.
        """
        if self.__trading_with is None:
            return TradeResponse(TradeStatus.INVALID, "You aren't negotiating with a trader.")
        response = self.__trading_with.accept_counter_offer(self)
        self.__trading_with = None
        return response

    def reject_trade(self):
        """Walk away from the current negotiation without a deal."""
        if self.__trading_with is not None:
            self.__trading_with.walk_away()
            self.__trading_with = None

    def __str__(self) -> str:
        return (f"Strength {self.__curr_strength}/{self.__max_strength}, "
                f"Water {self.__curr_water}/{self.__max_water}, "
                f"Food {self.__curr_food}/{self.__max_food}, "
                f"Gold {self.__curr_gold}, Movement points {self.move_pts}")


def _clamp(value: int, maximum: int | None = None) -> int:
    """Keep a value at or above 0 and, if a maximum is given, at or below it."""
    value = max(0, value)
    return min(value, maximum) if maximum is not None else value
