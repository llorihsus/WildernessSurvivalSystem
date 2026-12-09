"""
This file contains the Dashboard class, which draws the game state in the
terminal with the rich library: the map, the player's stats, the inventory,
the current square, a log of recent events, and the menu of actions.
"""
from __future__ import annotations
from typing import TYPE_CHECKING

from rich.console import Console, Group
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from item import Food, Water, Gold
from path import Move

# Only used in type hints, so it is skipped at runtime to avoid a circular import
if TYPE_CHECKING:
    from WSS import Game


# Every emoji here is a single character that all terminals draw two columns
# wide. Emojis built with a variation selector (such as the mountain ⛰️) or
# added after Unicode 11 (such as the standing person 🧍) are drawn narrower
# in some terminals, including VS Code's, which pushes the map out of line.
TERRAIN_EMOJIS = {
    "plains": "🌾",
    "forest": "🌲",
    "mountain": "🗻",
    "desert": "🐫",
    "swamp": "🐊",
}
PLAYER_EMOJI = "🚶"
GOAL_EMOJI = "🏁"
TRADER_EMOJI = "🏪"  # a trader on a square in the player's view

# Emoji shown before each item's name in the inventory. Each food has its
# own; items not listed here, including every water item, use the emoji for
# their type in ITEM_TYPE_EMOJIS. Like the map emojis, every one is a single
# character two columns wide, so the panel's border stays straight.
ITEM_EMOJIS = {
    "Rabbit": "🐇",
    "Mushrooms": "🍄",
    "Cranberries": "🍒",
    "Goat": "🐐",
    "Cacti": "🌵",
}
ITEM_TYPE_EMOJIS = {
    Water: "💧",
    Food: "🍖",
}
GOAL_COLOR = "#b22222"  # red background for the goal square, shown even out of view

# Squares the player has already walked on. The symbol must be two columns
# wide: "👣" (footprints) or "••" (two dots) both work.
TRAIL_SYMBOL = "👣"
TRAIL_STYLE = "bold black on #8a8a8a"  # medium grey background; black for the dots

# Background color of each terrain's squares while they are in the player's
# view; squares out of view have no background. The shades are deep enough
# for the emojis to stand out, and each terrain has its own brightness level
# (plains brightest, swamp darkest) so they can be told apart without
# relying on hue alone.
TERRAIN_COLORS = {
    "plains": "#a89a32",    # yellow
    "desert": "#8f4a1c",    # orange
    "forest": "#2f8a38",    # green
    "swamp": "#163d22",     # dark green
    "mountain": "#3f6f9c",  # blue
}

# Marker and color for each kind of log line (see Game.add_log)
LOG_STYLES = {
    "move": ("»", "bold cyan"),
    "story": (" ", "italic grey62"),
    "found": ("+", "green"),
    "item": ("+", "blue"),
    "trade": ("$", "yellow"),
    "brain": ("*", "magenta"),
    "warn": ("!", "red"),
    "info": ("-", ""),
}

MOVE_ARROWS = {
    Move.N: "↑",
    Move.S: "↓",
    Move.E: "→",
    Move.W: "←",
    Move.NE: "↗",
    Move.SE: "↘",
    Move.NW: "↖",
    Move.SW: "↙",
}


class Dashboard:
    """
    Draws the whole game screen. Call show() once per turn (or after any
    action) to clear the terminal and draw the latest state.
    """

    def __init__(self, console: Console | None = None):
        """
        Args:
            console: The rich Console to draw on. A new one is made if not given.
        """
        self.console = console if console is not None else Console()

    # The left column holds the map panel: its squares plus borders and
    # padding (4). It is never narrower than the "This square" panel below
    # the map (27). To its right are the gap (1), the player and inventory
    # panels (34), another gap (1), and the legend panel.
    # Each column has a fixed width, so the legend always gets its full width
    COLUMNS_PER_SQUARE = 4
    MAP_BORDER_COLUMNS = 4
    MIN_LEFT_COLUMNS = 27
    PLAYER_WIDTH = 34
    LEGEND_WIDTH = 26
    RIGHT_COLUMNS = 1 + PLAYER_WIDTH + 1 + LEGEND_WIDTH

    @classmethod
    def left_width(cls, map_width: int) -> int:
        """Width of the column holding the map and the "This square" panel."""
        return max(cls.COLUMNS_PER_SQUARE * map_width + cls.MAP_BORDER_COLUMNS, cls.MIN_LEFT_COLUMNS)

    @classmethod
    def columns_needed(cls, map_width: int) -> int:
        """How many terminal columns the dashboard needs for a map this wide."""
        return cls.left_width(map_width) + cls.RIGHT_COLUMNS

    def clear(self):
        """
        Clear the screen and the scrollback, and move the cursor to the top.

        Clearing the scrollback too means each redraw starts at the top
        instead of piling up below the last one, while a dashboard taller
        than the window can still be scrolled through.
        """
        if self.console.is_terminal and not self.console.legacy_windows:
            # cursor home, clear screen, clear scrollback
            self.console.file.write("\x1b[H\x1b[2J\x1b[3J")
            self.console.file.flush()
        else:
            self.console.clear()

    def show(self, game: Game, menu: str | None = None):
        """
        Clear the terminal and draw the game.

        Args:
            game: The game to draw.
            menu: The line of actions to show at the bottom, if any.
        """
        self.clear()
        self.console.print(self.render(game, menu))

    def show_full_log(self, game: Game):
        """
        Clear the terminal and print every log line, with a heading for each
        turn. A long log runs past the bottom of the window and can be
        scrolled like any other terminal output.
        """
        self.clear()
        self.console.print(Panel(_format_log(game.log), title=f"Full log ({len(game.log)} lines)",
                                 border_style="white", padding=(1, 2)))

    def render(self, game: Game, menu: str | None = None) -> Group:
        """Build the full screen for the game without printing it."""
        header = Text(
            f" Wilderness Survival - Turn {game.turn} - {game.game_map.difficulty} - "
            f"{type(game.player.brain).__name__}",
            style="bold white on dark_green",
        )

        left = Group(self._map_panel(game), self._square_panel(game))
        right = Group(self._player_panel(game), self._inventory_panel(game))
        legend = self._legend_panel()

        columns = Table.grid(padding=(0, 1))
        columns.add_column(width=self.left_width(game.game_map.width))
        columns.add_column(width=self.PLAYER_WIDTH)
        columns.add_column(width=self.LEGEND_WIDTH)
        columns.add_row(left, right, legend)

        parts = [header, columns, self._log_panel(game)]
        if menu:
            parts.append(Text(menu, style="bold cyan"))
        return Group(*parts)

    # ------------------------------------------------------------------ #
    # Panels
    # ------------------------------------------------------------------ #
    def _map_panel(self, game: Game) -> Panel:
        """
        The map. Squares the player can see get their terrain's background
        color; squares out of view have no background. The player's square
        shows the player.
        """
        player = game.player
        vision = player.vision_scope
        game_map = game.game_map

        text = Text()
        for y in range(game_map.height):
            for x in range(game_map.width):
                terrain = game_map.get_terrain(x, y)
                terrain_name = terrain.name
                is_player = (x, y) == player.get_curr_location()
                on_trail = (x, y) in game.trail and not is_player
                visible = vision is not None and vision.can_see(x, y)
                if is_player:
                    symbol = PLAYER_EMOJI
                elif game_map.is_goal(x, y):
                    symbol = GOAL_EMOJI
                elif on_trail:
                    symbol = TRAIL_SYMBOL
                elif visible and terrain.trader is not None:
                    symbol = TRADER_EMOJI  # traders show only once they are in view
                else:
                    symbol = TERRAIN_EMOJIS[terrain_name]
                if game_map.is_goal(x, y):
                    style = f"on {GOAL_COLOR}"  # always red, so the goal is easy to find
                elif on_trail:
                    style = TRAIL_STYLE  # always shown, so the route so far is easy to follow
                elif visible or is_player:  # the player's own square keeps its terrain color
                    style = f"on {TERRAIN_COLORS[terrain_name]}"
                else:
                    style = ""
                text.append(f" {symbol} ", style=style)  # every square is 4 columns wide
            text.append("\n")
        text.rstrip()  # no blank line after the last row
        return Panel(text, title="Map", border_style="green")

    def _square_panel(self, game: Game) -> Panel:
        """Details of the square the player is standing on, and the brain's plan."""
        player = game.player
        terrain = game.game_map.get_terrain(*player.get_curr_location())
        vision = player.vision_scope

        table = Table.grid(padding=(0, 1))
        table.add_column(style="bold")
        table.add_column()
        table.add_row("Terrain", f"{TERRAIN_EMOJIS[terrain.name]} {terrain.name.capitalize()}")
        table.add_row("Costs", f"water {terrain.water_cost}, food {terrain.food_cost}, "
                               f"moves {terrain.movement_cost}")
        table.add_row("Vision", type(vision).__name__ if vision is not None else "-")
        table.add_row("Trader", "yes (press t)" if terrain.trader is not None else "no")
        table.add_row("Goal", self._describe_goal(game))
        table.add_row("Plan", self._describe_plan(game))
        return Panel(table, title="This square", border_style="yellow")

    def _player_panel(self, game: Game) -> Panel:
        """The player's stats, with bars for strength, water, and food."""
        player = game.player
        table = Table.grid(padding=(0, 1))
        table.add_column(style="bold")
        table.add_column()
        table.add_column(justify="right")
        table.add_row("Strength", _bar(player.curr_strength, player.max_strength, "magenta"),
                      f"{player.curr_strength}/{player.max_strength}")
        table.add_row("Water", _bar(player.curr_water, player.max_water, "blue"),
                      f"{player.curr_water}/{player.max_water}")
        table.add_row("Food", _bar(player.curr_food, player.max_food, "green"),
                      f"{player.curr_food}/{player.max_food}")
        table.add_row("Gold", Text(str(player.curr_gold), style="yellow"), "")
        table.add_row("Moves", Text(str(player.move_pts)), "")
        return Panel(table, title="Player", border_style="magenta")

    def _inventory_panel(self, game: Game) -> Panel:
        """The numbered list of items the player is carrying, with identical items counted."""
        groups = game.player.inventory_groups()
        if not groups:
            body = Text("Empty", style="dim")
        else:
            body = Text()
            for number, (item, count) in enumerate(groups, start=1):
                body.append(f"{number}. {_item_emoji(item)} {item.name}")
                if count > 1:
                    body.append(f" x{count}", style="bold")
                body.append(f" ({_describe_bonus(item)}{' each' if count > 1 else ''})\n", style="dim")
            body.rstrip()
        return Panel(body, title="Inventory (press u)", border_style="blue")

    def _legend_panel(self) -> Panel:
        """A key to the map symbols, drawn with the same colors as the map."""
        table = Table.grid(padding=(0, 1))
        table.add_column()  # swatch, 4 columns wide like a map square
        table.add_column()  # label

        for name, emoji in TERRAIN_EMOJIS.items():
            table.add_row(Text(f" {emoji} ", style=f"on {TERRAIN_COLORS[name]}"),
                          name.capitalize())

        table.add_row(Text(f" {PLAYER_EMOJI} ", style=f"on {TERRAIN_COLORS['plains']}"), "You")
        table.add_row(Text(f" {TRAIL_SYMBOL} ", style=TRAIL_STYLE), "Your trail")
        table.add_row(Text(f" {TRADER_EMOJI} ", style=f"on {TERRAIN_COLORS['plains']}"), "Trader")
        table.add_row(Text(f" {GOAL_EMOJI} ", style=f"on {GOAL_COLOR}"), "Goal")
        table.add_row(Text("    "), Text("No color = unseen", style="dim"))
        return Panel(table, title="Legend", border_style="cyan")

    def _log_panel(self, game: Game) -> Panel:
        """The most recent things that happened."""
        return Panel(_format_log(game.recent_log()),
                     title="Log (this turn, press l for all)" if game.LOG_TURNS == 1
                     else f"Log (last {game.LOG_TURNS} turns, press l for all)",
                     border_style="white", padding=(0, 1))

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _describe_goal(game: Game) -> str:
        """How far the goal is from the player, such as '🏁 6 east, 2 north'."""
        player_x, player_y = game.player.get_curr_location()
        goal_x, goal_y = game.game_map.goal
        parts = []
        if goal_x > player_x:
            parts.append(f"{goal_x - player_x} east")
        if goal_y < player_y:
            parts.append(f"{player_y - goal_y} north")
        elif goal_y > player_y:
            parts.append(f"{goal_y - player_y} south")
        return f"{GOAL_EMOJI} " + (", ".join(parts) if parts else "here")

    @staticmethod
    def _describe_plan(game: Game) -> str:
        """The brain's planned moves as arrows, such as '→ ↘ →'."""
        brain = game.player.brain
        if brain is None or brain.path.is_empty():
            return "none"
        return " ".join(MOVE_ARROWS[move] for move in brain.path.path)


def _format_log(entries: list[tuple[int, str, str]]) -> Group | Text:
    """
    Lay out log entries for reading: a heading for each turn, a blank line
    between turns, and a colored marker for each kind of entry. Each turn's
    entries sit in a two-column grid, so long lines wrap under their text
    instead of back to the left edge.

    Args:
        entries: (turn, kind, text) tuples, oldest first.
    """
    if not entries:
        return Text("Nothing yet.", style="dim")

    parts = []
    grid = None
    last_turn = None
    for turn, kind, line in entries:
        if turn != last_turn:
            if last_turn is not None:
                parts.append(Text(""))  # blank line between turns
            parts.append(Text("Start" if turn == 0 else f"Turn {turn}", style="bold underline"))
            grid = Table.grid(padding=(0, 1))
            grid.add_column(width=3, justify="right")  # marker
            grid.add_column()                          # text
            parts.append(grid)
            last_turn = turn
        marker, style = LOG_STYLES.get(kind, LOG_STYLES["info"])
        grid.add_row(Text(marker, style=style), Text(line, style=style))
    return Group(*parts)


def _bar(current: int, maximum: int, color: str, width: int = 10) -> Text:
    """A bar like '██████░░░░' showing current out of maximum."""
    filled = round(width * current / maximum) if maximum else 0
    bar = Text("█" * filled, style=color)
    bar.append("░" * (width - filled), style="grey35")
    return bar


def _item_emoji(item) -> str:
    """The emoji for an item: its own from ITEM_EMOJIS, or one for its type."""
    if item.name in ITEM_EMOJIS:
        return ITEM_EMOJIS[item.name]
    for item_type, emoji in ITEM_TYPE_EMOJIS.items():
        if isinstance(item, item_type):
            return emoji
    return "  "  # keep names lined up for any other kind of item


def _describe_bonus(item) -> str:
    """A short description of what an item gives, such as '+3 water'."""
    if isinstance(item, Water):
        return f"+{item.bonus} water"
    if isinstance(item, Food):
        return f"+{item.bonus} food"
    if isinstance(item, Gold):
        return f"+{item.bonus} gold"
    return f"+{item.bonus}"
