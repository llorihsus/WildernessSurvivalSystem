"""
Wilderness Survival System (WSS)

This file runs the game. It asks the user for the map size and difficulty,
sets up the map and the player, and then plays one turn at a time with the
Game class.

Before every move the game picks the brain that fits what the player needs
most, and that brain decides the move on the map. Between moves, the user
can eat or drink items from the inventory and trade with a trader on the
player's square. The Dashboard (dashboard.py) redraws the screen after
every action.
"""
from __future__ import annotations
import contextlib
import io
import shutil
import sys

from rich.panel import Panel

from map import GameMap
from path import Path
from player import Player
from brain import FoodBrain, WaterBrain, BalancedBrain, choose_brain_type
from dashboard import Dashboard
from trader import Trader, TradeStatus, parse_offer

# Print emojis correctly even when output is piped or redirected on Windows,
# where Python would otherwise fall back to an encoding without emojis.
sys.stdout.reconfigure(encoding="utf-8")

# The player's starting maximums
MAX_STRENGTH = 10

# The player's max water and food grow with the map's width, so every map
# size can be crossed, but wider maps still need the player to use items
# and trade. Harder difficulties have costlier terrain and fewer resources,
# so they get more supplies per square of width.
BASE_SUPPLIES = 20
SUPPLIES_PER_SQUARE = {
    "easy": 0.5,
    "medium": 1.0,
    "hard": 1.8,
}

# Allowed map sizes. Width decides how long the crossing is: small maps can
# be crossed on starting supplies alone, while wider maps need the player
# to use items and trade. Height has little effect on difficulty.
# A 20-wide map makes the dashboard about 120 columns wide, so the largest
# maps need a wide (or maximized) terminal; main() warns when it is too narrow.
MIN_WIDTH, MAX_WIDTH = 4, 20
MIN_HEIGHT, MAX_HEIGHT = 4, 20

MAIN_MENU = "[Enter] next step   [u] use item   [t] trade   [l] full log   [r] restart   [q] quit"

# Lines the terrain prints that the dashboard already shows elsewhere
REPEATED_LINES = ("Water Cost:", "These are the items you can collect", "- ",
                  "No resources available")

# Why the game picks each brain, shown in the log when it switches
BRAIN_REASONS = {
    WaterBrain: "water is running low",
    FoodBrain: "food is running low",
    BalancedBrain: "supplies are fine, so look for gold",
}


class Game:
    """
    One playthrough: a map, a player with a brain, a turn counter, and a log
    of recent events. Call run() to play.
    """

    LOG_TURNS = 1  # how many recent turns the dashboard's log shows (the full log has all)

    def __init__(self, game_map: GameMap, player: Player, dashboard: Dashboard | None = None):
        """
        Args:
            game_map: The map to play on.
            player: The player. The game gives them a brain before every
                move, based on what they need most (see choose_brain_type).
            dashboard: Draws the screen. A new one is made if not given.
        """
        self.game_map = game_map
        self.player = player
        self.dashboard = dashboard if dashboard is not None else Dashboard()
        self.console = self.dashboard.console
        self._reset_state()

    def _reset_state(self):
        """Set the turn counter, log, and progress back to the start of a game."""
        self.turn = 0
        self.log: list[tuple[int, str, str]] = []  # (turn, kind, text) for every log line
        self.over = False
        self.won = False
        self.quit = False           # set when the user chooses to quit
        self.goal_in_sight = False  # set once the goal first comes into view
        self.trail: set[tuple[int, int]] = set()  # every square the player has stood on

    def restart(self):
        """
        Start a new game on a newly generated map with the same width,
        height, and difficulty, and a new player with the same maximums.
        """
        old_map, old_player = self.game_map, self.player
        self.game_map = GameMap(old_map.width, old_map.height, old_map.difficulty)
        self.player = Player(old_player.max_strength, old_player.max_water, old_player.max_food)
        self._reset_state()
        self.start()

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        """
        Play until the user quits. When a game ends, the user can play again
        on a new map of the same size, or quit.
        """
        self.start()
        while True:
            self._play()

            # Show the final state; it stays on screen after the game ends
            self.dashboard.show(self)
            if self.won:
                self.console.print(f"[bold green]You reached the east edge in {self.turn} turns. You survived![/]")
            elif not self.player.is_alive():
                self.console.print(f"[bold red]You ran out of supplies on turn {self.turn}. Game over.[/]")
            if self.quit:
                return

            again = self.console.input("Press [bold]r[/] to play again on a new map, or Enter to quit: ")
            if again.strip().lower() != "r":
                return
            self.restart()

    def _play(self):
        """Take turns and handle the menu until the game is over."""
        while not self.over:
            # Each redraw clears the screen first, so the dashboard stays at the top
            self.dashboard.show(self, MAIN_MENU)
            choice = self.console.input("> ").strip().lower()
            if choice == "":
                self.step()
            elif choice == "u":
                self.use_item_menu()
            elif choice == "t":
                self.trade_menu()
            elif choice == "l":
                self.log_menu()
            elif choice == "r":
                self.restart_menu()
            elif choice in ("q", "quit", "exit"):
                self.add_log("You gave up the journey.", "warn")
                self.over = True
                self.quit = True
            else:
                self.add_log(f"'{choice}' isn't an option. Press Enter, u, t, l, r, or q.", "warn")

    def restart_menu(self):
        """Ask before restarting, since the current game's progress is lost."""
        self.dashboard.show(self, "Restart on a new map? Your progress in this game will be lost.")
        answer = self.console.input("Type y to restart, or press Enter to keep playing: ")
        if answer.strip().lower() in ("y", "yes"):
            self.restart()

    def start(self):
        """Place the player on the map and collect what is on the first square."""
        Trader.reset_clock()
        self._run_and_log(self.game_map.spawn_player, self.player)
        self.trail.add(self.player.get_curr_location())
        self._collect()
        self._plan()
        self._check_game_over()

    def step(self):
        """
        Take one turn: the brain moves the player one square along its plan,
        or the player rests if they can't afford the move. Items are only
        collected when the player enters a square, so resting on a square
        doesn't collect its repeatable items again. Then the traders' clock
        moves forward.
        """
        self.turn += 1
        self._plan()  # may switch to a different brain
        brain = self.player.brain

        if brain.path.is_empty():
            self.add_log("Nothing to head for, so you rest.", "warn")
            self._run_and_log(self.game_map.stayed_in_square, self.player)
        else:
            move = brain.path.path[0]
            x = self.player.curr_x + move.value[0]
            y = self.player.curr_y + move.value[1]
            if self.game_map.can_enter_square(self.player, x, y):
                brain.make_move()
                self.trail.add(self.player.get_curr_location())
                self._run_and_log(self.game_map.square_entered, self.player)
                self._collect()
            else:
                terrain = self.game_map.get_terrain(x, y)
                self.add_log(f"Not enough supplies to enter the {terrain.name}, so you rest.", "warn")
                self._run_and_log(self.game_map.stayed_in_square, self.player)

        Trader.advance_turn()
        self._check_game_over()
        if not self.over:
            self._plan()  # show the plan for the next turn

    # ------------------------------------------------------------------ #
    # User actions
    # ------------------------------------------------------------------ #
    def use_item_menu(self):
        """Let the user pick an item from the inventory to eat or drink."""
        if not self.player.inventory:
            self.add_log("Your inventory is empty.", "warn")
            return

        self.dashboard.show(self, "Type the number of the item to use, or press Enter to go back.")
        choice = self.console.input("use> ").strip()
        if choice == "":
            return
        # The numbers match the inventory panel, where identical items are grouped
        groups = self.player.inventory_groups()
        if not choice.isdigit() or not 1 <= int(choice) <= len(groups):
            self.add_log(f"There is no item number '{choice}'.", "warn")
            return

        water, food = self.player.curr_water, self.player.curr_food
        chosen, _ = groups[int(choice) - 1]
        item = self.player.use_item_named(chosen.name)
        self.add_log(f"Used {item.name}: water {water} -> {self.player.curr_water}, "
                     f"food {food} -> {self.player.curr_food}.", "item")

    def trade_menu(self):
        """Haggle with the trader on the player's square until a deal or walking away."""
        terrain = self.game_map.get_terrain(*self.player.get_curr_location())
        trader = terrain.trader
        if trader is None:
            self.add_log("There is no trader on this square.", "warn")
            return

        counter = None  # the trader's counter-offer, while one is on the table
        message = "Write an offer like: 2 gold for 3 water"
        while True:
            self.dashboard.show(self)
            self.console.print(Panel(trader.describe_items(), title="Trader", border_style="yellow"))
            self.console.print(message)
            if counter is not None:
                self.console.print(f"[bold]Counter-offer:[/] {counter}")
                self.console.print("[a] accept   [r] reject   or type a new offer")
            else:
                self.console.print("Type an offer, or press Enter to leave.")
            choice = self.console.input("trade> ").strip().lower()

            if choice in ("", "r", "reject", "back"):
                if counter is not None:
                    self.player.reject_trade()
                    self.add_log("You walked away from the trader.", "trade")
                return

            if choice in ("a", "accept") and counter is not None:
                response = self.player.accept_trade()
            else:
                try:
                    offer = parse_offer(choice)
                except ValueError as error:
                    message = f"[red]{error}[/]"
                    continue
                response = self.player.initiate_trade(trader, offer)

            if response.status == TradeStatus.COUNTERED:
                counter = response.offer
                message = f'Trader: "{response.message}"'
                continue
            if response.status == TradeStatus.INVALID:
                message = f"[red]{response.message}[/]"
                continue

            # Accepted, rejected, or unavailable: the negotiation is over
            if response.accepted:
                self.add_log(f"Trade done: {response.offer}.", "trade")
            self.add_log(f'Trader: "{response.message}"', "trade")
            return

    def log_menu(self):
        """
        Show every log line since the game started, grouped by turn. It is
        printed as normal terminal text, so the user can scroll through it.
        """
        self.dashboard.show_full_log(self)
        self.console.input("Press Enter to go back to the dashboard. ")

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def add_log(self, line: str, kind: str = "info"):
        """
        Add a line to the log, tagged with the current turn.

        Args:
            line: The text to show.
            kind: What the line is about, which sets its color and marker on
                the dashboard: "move", "story", "found", "item", "trade",
                "brain", "warn", or "info".
        """
        self.log.append((self.turn, kind, line))

    def recent_log(self) -> list[tuple[int, str, str]]:
        """The log lines from the latest LOG_TURNS turns, shown on the dashboard."""
        turns = sorted({turn for turn, _, _ in self.log})[-self.LOG_TURNS:]
        return [entry for entry in self.log if entry[0] in turns]

    def _plan(self):
        """
        Decide the player's path for the next move.

        Pick the brain that fits what the player needs most right now. If
        the east edge is in view, head for the closest square on it (fewest
        moves, then lowest movement cost), since reaching any of them wins.
        Otherwise follow the brain's path, and if the brain has nothing to
        head for, take one step east.
        """
        brain_type = choose_brain_type(self.player)
        if type(self.player.brain) is not brain_type:
            self.player.set_brain(brain_type(self.player))
            self.add_log(f"Switched to {brain_type.__name__}: {BRAIN_REASONS[brain_type]}.", "brain")

        brain = self.player.brain
        vision = self.player.vision_scope
        goal_x = self.game_map.goal_x

        path_to_goal = self._path_to_east_edge(vision)
        if not path_to_goal.is_empty():
            if not self.goal_in_sight:
                self.add_log("You can see the east edge! Heading straight for it.", "brain")
                self.goal_in_sight = True
            brain.path = path_to_goal
        elif brain.get_path().is_empty():
            # Aiming at the player's own row means "just keep going east", taking
            # the cheapest of the eastward steps
            brain.path = vision.step_toward(goal_x, self.player.curr_y)

    def _path_to_east_edge(self, vision):
        """
        The best path to any visible square on the east edge.

        Returns:
            The path with the fewest moves (then the lowest movement cost),
            or an empty path if no east-edge square is in view.
        """
        best = None
        for y in range(self.game_map.height):
            if not vision.can_see(self.game_map.goal_x, y):
                continue
            path = vision.path_to(self.game_map.goal_x, y)
            if path.is_empty():
                continue
            if best is None or (len(path.path), path.total_movement_cost) < (len(best.path), best.total_movement_cost):
                best = path
        return best if best is not None else Path()

    def _collect(self):
        """Collect everything on the player's square and log what was found."""
        items_before = len(self.player.inventory)
        gold_before = self.player.curr_gold
        self.game_map.collect_items(self.player)

        for item in self.player.inventory[items_before:]:
            self.add_log(f"Collected {item.name}.", "found")
        gold_found = self.player.curr_gold - gold_before
        if gold_found:
            self.add_log(f"Found {gold_found} gold.", "found")

    def _check_game_over(self):
        """End the game if the player died or reached the east edge."""
        if not self.player.is_alive():
            self.over = True
        elif self.game_map.is_goal(*self.player.get_curr_location()):
            self.over = True
            self.won = True

    def _run_and_log(self, action, *args):
        """
        Run a map action and put the terrain's descriptions into the log
        instead of the terminal.

        Costs and item lists are left out because the dashboard already
        shows them in the "This square" panel. The "You have entered" or
        "You have decided to stay" line is logged as a move, and the rest
        of the description as story text.
        """
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            action(*args)
        for line in output.getvalue().splitlines():
            line = line.strip()
            if not line or line.startswith(REPEATED_LINES):
                continue
            kind = "move" if line.startswith(("You have entered", "You have decided to stay")) else "story"
            self.add_log(line, kind)


def get_dimension(name, minimum, maximum):
    """Ask the user for a map dimension between minimum and maximum."""
    while True:
        try:
            value = int(input(f"Enter map {name} ({minimum}-{maximum}): "))

            if minimum <= value <= maximum:
                return value

            print(f"{name.capitalize()} must be between {minimum} and {maximum}.")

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


def starting_supplies(width, difficulty):
    """
    The player's max water and food for a map of this width and difficulty.

    Args:
        width: Number of squares the player has to cross.
        difficulty: "easy", "medium", or "hard".

    Returns:
        BASE_SUPPLIES plus SUPPLIES_PER_SQUARE for the difficulty times the
        width, rounded to a whole number.
    """
    return round(BASE_SUPPLIES + SUPPLIES_PER_SQUARE[difficulty] * width)


def main():
    """Set up and run the Wilderness Survival System."""
    print("Welcome to the Wilderness Survival System")

    width = get_dimension("width", MIN_WIDTH, MAX_WIDTH)
    height = get_dimension("height", MIN_HEIGHT, MAX_HEIGHT)
    difficulty = get_difficulty()

    # Lines wider than the terminal wrap and break the map's grid
    needed = Dashboard.columns_needed(width)
    columns = shutil.get_terminal_size().columns
    if columns < needed:
        print(f"Note: a {width}-wide map needs a terminal about {needed} columns wide, "
              f"and yours is {columns}. Widen or maximize the terminal, or use a "
              f"smaller font, so the map lines up.")
        input("Press Enter to start. ")

    game_map = GameMap(width, height, difficulty)
    supplies = starting_supplies(width, difficulty)
    player = Player(MAX_STRENGTH, supplies, supplies)

    Game(game_map, player).run()

if __name__ == "__main__":
    main()
