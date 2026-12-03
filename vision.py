from __future__ import annotations
import heapq
from typing import TYPE_CHECKING

from path import Path, Move
from item import Food, Water, Gold

# Only used in type hints, so they are skipped at runtime to avoid a circular import
if TYPE_CHECKING:
    from map import GameMap
    from terrain import Terrain

def _has_item(terrain: Terrain, item_type: type) -> bool:
    return any(
        isinstance(resource, item_type) for resource in terrain.resources
    )

def _has_trader(terrain: Terrain) -> bool:
    return terrain.trader is not None

class Vision:
    neighboring_squares: tuple[int, int, int]               # number of squares visible to the [north, south, east]
    visible_offsets: set[tuple[int, int]] = set()           # set of offsets from player that are visible
    vision_path: Path                                       # a certain path from visible vision per brain's request (closest_food, closest_water, etc.)
    player_pos: tuple[int, int]                             # current position of player (x, y)
    vision_map: GameMap                                     # map stored for vision
    vision: list[list[Terrain]]                             # 2D array representation of current vision w/ visible terrain
    has_items: list[tuple[tuple[int, int], int]]            # [has_item square's x,y coords, distance]

    def __init__(self, neighboring_squares: tuple[int, int, int], game_map: GameMap):
        """
        Create a vision for the given map. Call update_vision with the
        player's position before searching for anything.
        """
        self.neighboring_squares = neighboring_squares      # [north, south, east]
        self.player_pos = (0, 0)
        self.vision_map = game_map
        self.vision = []
        self.has_items = []
        self.vision_path = Path()

    def update_vision(self, curr_x: int, curr_y: int):
        """
        Rebuild the grid of terrain the player can currently see.

        The player sees range_north rows above them, range_south rows below
        them, and range_east columns to their right. Squares past the edge
        of the map are left out.

        Args:
            curr_x: The player's column on the map.
            curr_y: The player's row on the map.

        Returns:
            No returns; stores the visible terrain in self.vision.
        """
        range_north, range_south, range_east = self.neighboring_squares

        # Keep the visible area inside the edges of the map
        top = max(curr_y - range_north, 0)
        bottom = min(curr_y + range_south, self.vision_map.height - 1)
        right = min(curr_x + range_east, self.vision_map.width - 1)

        self.player_pos = (curr_x, curr_y)

        # Start fresh so squares from an earlier position don't pile up
        self.vision = []
        for y in range(top, bottom + 1):
            row = []

            for x in range(curr_x, right + 1):
                if self._can_see(x, y):
                    row.append(self.vision_map.get_terrain(x, y))
                else:
                    # preserve the shape of the vision grid by adding a placeholder 
                    # for squares that are out of view
                    row.append(None)

            self.vision.append(row)

    def _can_see(self, x: int, y: int) -> bool:
        """
        Check if the coordinate (x, y) is inside the visible map window.   

        Args:
            x: The column of a certain cell in the map.
            y: The row of a certain cell in the map.
        
        Return:
            True if coordinate is visible.
        """

        player_x, player_y = self.player_pos
        dx, dy = x - player_x, y - player_y

        range_north, range_south, range_east = self.neighboring_squares

        in_range = (
            0 <= dx <= range_east
            and
            -range_north <= dy <= range_south
        )

        on_map = (
            0 <= x < self.vision_map.width
            and
            0 <= y < self.vision_map.height
        )

        return in_range and (dx, dy) in self.visible_offsets and on_map

    def _closest(self, is_target: callable[[Terrain], bool], rank: int = 0) -> Path:
        """
        Finds a target using uniform-cost search.

        Targets are ranked by:
            1. Fewest moves
            2. Lowest total movement cost
            3. Furthest east
        
        Rank = 0 returns the closest target, Rank = 1 returns the second-closest target
        """

        start = self.player_pos

        # Maps each square to: number of moves, total movement cost
        best: dict[
            tuple[int, int],
            tuple[int, int]
        ] = {
            start: (0, 0)
        }

        # Maps each square to: previous square (neighbor), move used to reach it
        came_from: dict[
            tuple[int, int],
            tuple[tuple[int, int], Move]
        ] = {}

        # Priority queue entries contain: number of moves, total movement cost, -x, square
        # -x means that larger x-values are preferred
        frontier = [
            (0, 0, -start[0], start)
        ]

        found = 0
        while frontier:
            moves, cost, _, square = heapq.heappop(frontier)

            # ignore outdated queue entry
            if (moves, cost) > best[square]:
                continue

            # do not count player's starting square as a target
            if (square != start and is_target(self.vision_map.get_terrain(*square))):
                if found == rank:
                    return self._build_path(square, came_from)

                found += 1

            for move in Move:
                dx, dy = move.value

                next_square = (
                    square[0] + dx,
                    square[1] + dy
                )

                if not self._can_see(*next_square):
                    continue

                terrain = self.vision_map.get_terrain(*next_square)

                new_priority = (moves + 1, cost + terrain.movement_cost)

                # keep the route if cheaper than previous route
                if (next_square not in best or new_priority < best[next_square]):
                    best[next_square] = new_priority

                    came_from[next_square] = (square, move)

                    heapq.heappush(
                        frontier, (
                            new_priority[0],
                            new_priority[1],
                            -next_square[0],
                            next_square
                        )
                    )

        # no matching target was found
        return Path()

    def _build_path(self, goal: tuple[int, int], came_from: dict[tuple[int, int], tuple[tuple[int, int], Move]]) -> Path:
        """
        Convert search results into a Path.
        """

        steps: list[tuple[Move, tuple[int, int]]] = []
        square = goal

        # follow the path backward from the goal to the player
        while square in came_from:
            previous_square, move = came_from[square]

            steps.append(
                (move, square)
            )

            square = previous_square

        result = Path()

        # reverse the steps so player -> target
        for move, (x, y), in reversed(steps):
            terrain = self.vision_map.get_terrain(x, y)

            result.add_step(
                move,
                terrain.movement_cost,
                terrain.water_cost,
                terrain.food_cost
            )

        self.vision_path = result

        return result

    def closest_food(self) -> Path:
        """
        Return a path to the closest visible food.
        """

        self.vision_path = self._closest(
            lambda terrain: _has_item(
                terrain, Food
            )
        )

        return self.vision_path

    def second_closest_food(self) -> Path:
        """
        Return a path to the second-closest visible food.
        """

        self.vision_path = self._closest(
            lambda terrain: _has_item(
                terrain, Food
            ),
            rank=1           # means to get the second-closest path
        )

        return self.vision_path

    def closest_water(self) -> Path:
        """
        Return a path to the closest visible water.
        """

        self.vision_path = self._closest(
            lambda terrain: _has_item(
                terrain, Water
            )
        )

        return self.vision_path

    def second_closest_water(self) -> Path:
        """
        Return a path to the second-closest visible water.
        """

        self.vision_path = self._closest(
            lambda terrain: _has_item(
                terrain, Water
            ),
            rank=1           # means to get the second-closest path
        )

        return self.vision_path

    def closest_gold(self) -> Path:
        """
        Return a path to the closest visible gold.
        """

        self.vision_path = self._closest(
            lambda terrain: _has_item(
                terrain, Gold
            )
        )

        return self.vision_path

    def second_closest_gold(self) -> Path:
        """
        Return a path to the second-closest visible gold.
        """

        self.vision_path = self._closest(
            lambda terrain: _has_item(
                terrain, Gold
            ),
            rank=1           # means to get the second-closest path
        )

        return self.vision_path

    def closest_trader(self, skip=frozenset()) -> Path:
        """
        Return a path to the closest visible trader.

        Args:
            skip: Traders to ignore, such as ones the player already visited.
        """

        self.vision_path = self._closest(
            lambda terrain: _has_trader(terrain) and terrain.trader not in skip
        )

        return self.vision_path

    def second_closest_trader(self) -> Path:
        """
        Return a path to the second-closest visible trader.
        """

        self.vision_path = self._closest(_has_trader, rank=1)
        
        return self.vision_path

    def easiest_path(self) -> Path:
        """
        Return a path to a visible square with the cheapest terrain.
        """

        player_x, player_y = self.player_pos

        # Only squares the player can actually see, not counting their own square
        visible_terrains = [
            self.vision_map.get_terrain(player_x + dx, player_y + dy)
            for dx, dy in self.visible_offsets
            if (dx, dy) != (0, 0) and self._can_see(player_x + dx, player_y + dy)
        ]

        if not visible_terrains:
            return Path()

        least_movement_cost = min(terrain.movement_cost for terrain in visible_terrains)

        self.vision_path = self._closest(
            lambda terrain: terrain.movement_cost == least_movement_cost
        )

        return self.vision_path

    def path_to(self, x: int, y: int) -> Path:
        """
        Return the best path to the square at (x, y), if it is visible.

        Returns:
            A path ending on (x, y), or an empty path if the square is out
            of view or is the player's own square.
        """
        if not self._can_see(x, y):
            self.vision_path = Path()
            return self.vision_path

        target = self.vision_map.get_terrain(x, y)
        self.vision_path = self._closest(lambda terrain: terrain is target)
        return self.vision_path

    def step_toward(self, goal_x: int, goal_y: int) -> Path:
        """
        Return a one-step path into the visible square that gets closest to
        (goal_x, goal_y), used when there is nothing in sight to head for.

        Distance is the number of moves still needed: the larger of the
        columns left to cross and the rows left to cover, since NE and SE
        moves cover a column and a row at once. Ties go to the cheaper
        terrain, then to moving straight east.

        If no neighboring square is visible (for example FocusedVision on
        the last column, where every square it can see is off the map), the
        player feels their way into any neighboring square on the map.

        Returns:
            A path with one step, or an empty path if the player has no
            neighboring square on the map.
        """
        player_x, player_y = self.player_pos

        def on_map(x, y):
            return 0 <= x < self.vision_map.width and 0 <= y < self.vision_map.height

        neighbors = [(move, player_x + move.value[0], player_y + move.value[1]) for move in Move]
        visible = [(move, x, y) for move, x, y in neighbors if self._can_see(x, y)]
        candidates = visible or [(move, x, y) for move, x, y in neighbors if on_map(x, y)]

        options = []
        for move, x, y in candidates:
            terrain = self.vision_map.get_terrain(x, y)
            distance = max(goal_x - x, abs(goal_y - y))
            options.append((distance, terrain.movement_cost, move != Move.E, move, terrain))

        result = Path()
        if options:
            *_, move, terrain = min(options, key=lambda option: option[:3])
            result.add_step(move, terrain.movement_cost, terrain.water_cost, terrain.food_cost)

        self.vision_path = result
        return result

    def can_see(self, x: int, y: int) -> bool:
        """True if the square at (x, y) is currently visible to the player."""
        return self._can_see(x, y)


class FocusedVision(Vision):
    """
    A subclass of Vision that only sees 1 north, 1 south, and 1 east of the player. 
    """

    def __init__(self, game_map: GameMap):
        self.visible_offsets = {
            (0, 0),     # player's square
            (1, -1),    # northeast (b/c south is +, while north is -)
            (1, 0),     # east
            (1, 1)      # southeast
        }
        super().__init__((1, 1, 1), game_map)


class CautiousVision(Vision):
    """
    A subclass of Vision that only sees 1 north, 1 south, and 1 east of the player. 
    """

    def __init__(self, game_map: GameMap):
        self.visible_offsets = {
            (0, 0),     # player's square
            (0, -1),    # north
            (1, 0),     # east
            (0, 1)      # south
        }
        super().__init__((1, 1, 1), game_map)

class KeenEyedVision(Vision):
    """
    A subclass of Vision that sees 1 north, 1 south, and 2 east of the player. 
    """

    def __init__(self, game_map: GameMap):
        self.visible_offsets = {
            (0, -1), (1, -1),            # shape is similar to diagram provided in lecture 15 slides
            (0, 0), (1, 0), (2, 0),
            (0, 1), (1, 1)
        }
        super().__init__((1, 1, 2), game_map)


class FarSightVision(Vision):
    """
    A subclass of Vision that sees 2 north, 2 south, and 2 east of the player. 
    """

    def __init__(self, game_map: GameMap):
        self.visible_offsets = {
            (0, -2), (1, -2),            # shape is similar to diagram provided in lecture 15 slides
            (0, -1), (1, -1), (2, -1),
            (0, 0), (1, 0), (2, 0),
            (0, 1), (1, 1), (2, 1),
            (0, 2), (1, 2)
        }
        super().__init__((2, 2, 2), game_map)