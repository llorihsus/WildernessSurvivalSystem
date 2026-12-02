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
    "mountain": "🗻",
    "desert": "🐫",
    "swamp": "🐊",
    "forest": "🌲",
}
PLAYER_EMOJI = "🚶"

VISIBLE_STYLE = "on grey30"  # background behind the squares the player can see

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
    Move.NE: "↗",
    Move.SE: "↘",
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

        columns = Table.grid(padding=(0, 1))
        columns.add_column()
        columns.add_column(min_width=34)
        columns.add_row(left, right)

        parts = [header, columns, self._log_panel(game)]
        if menu:
            parts.append(Text(menu, style="bold cyan"))
        return Group(*parts)

    # ------------------------------------------------------------------ #
    # Panels
    # ------------------------------------------------------------------ #
    def _map_panel(self, game: Game) -> Panel:
        """The map, with the player's square marked and visible squares highlighted."""
        player = game.player
        vision = player.vision_scope
        game_map = game.game_map

        text = Text()
        for y in range(game_map.height):
            for x in range(game_map.width):
                if (x, y) == player.get_curr_location():
                    symbol = PLAYER_EMOJI
                else:
                    symbol = TERRAIN_EMOJIS[game_map.get_terrain(x, y).name]
                style = VISIBLE_STYLE if vision is not None and vision.can_see(x, y) else ""
                text.append(f" {symbol} ", style=style)  # every square is 4 columns wide
            text.append("\n")
        text.append("Goal: reach the east (right) edge", style="dim")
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
        table.add_row("Here", ", ".join(item.name for item in terrain.resources) or "nothing left")
        table.add_row("Trader", "yes (press t)" if terrain.trader is not None else "no")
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
        """The numbered list of items the player is carrying."""
        items = game.player.inventory
        if not items:
            body = Text("Empty", style="dim")
        else:
            body = Text()
            for number, item in enumerate(items, start=1):
                body.append(f"{number}. {item.name} ")
                body.append(f"({_describe_bonus(item)})\n", style="dim")
            body.rstrip()
        return Panel(body, title="Inventory (press u)", border_style="blue")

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


def _describe_bonus(item) -> str:
    """A short description of what an item gives, such as '+3 water'."""
    if isinstance(item, Water):
        return f"+{item.bonus} water"
    if isinstance(item, Food):
        return f"+{item.bonus} food"
    if isinstance(item, Gold):
        return f"+{item.bonus} gold"
    return f"+{item.bonus}"
