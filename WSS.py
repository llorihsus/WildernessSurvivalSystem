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
import sys
from collections import deque

from rich.panel import Panel

from map import GameMap
from player import Player
from brain import FoodBrain, WaterBrain, BalancedBrain, choose_brain_type
from dashboard import Dashboard
from trader import Trader, TradeStatus, parse_offer

# Print emojis correctly even when output is piped or redirected on Windows,
# where Python would otherwise fall back to an encoding without emojis.
sys.stdout.reconfigure(encoding="utf-8")

# The player's starting maximums
MAX_STRENGTH = 10
MAX_WATER = 20
MAX_FOOD = 20

MAIN_MENU = "[Enter] next step   [u] use item   [t] trade   [q] quit"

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

    LOG_LENGTH = 10  # how many recent log lines the dashboard shows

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

        self.turn = 0
        self.log: deque[str] = deque(maxlen=self.LOG_LENGTH)
        self.over = False
        self.won = False

    # ------------------------------------------------------------------ #
    # Main loop
    # ------------------------------------------------------------------ #
    def run(self):
        """Play until the player wins, dies, or the user quits."""
        # Redraw in place on the alternate screen while playing
        with self.dashboard.full_screen():
            self.start()
            while not self.over:
                self.dashboard.show(self, MAIN_MENU)
                choice = self.console.input("> ").strip().lower()
                if choice == "":
                    self.step()
                elif choice == "u":
                    self.use_item_menu()
                elif choice == "t":
                    self.trade_menu()
                elif choice in ("q", "quit", "exit"):
                    self.add_log("You gave up the journey.")
                    self.over = True
                else:
                    self.add_log(f"'{choice}' isn't an option. Press Enter, u, t, or q.")

        # Back on the normal screen: show the final state so it stays visible
        self.console.print(self.dashboard.render(self))
        if self.won:
            self.console.print(f"[bold green]You reached the east edge in {self.turn} turns. You survived![/]")
        elif not self.player.is_alive():
            self.console.print(f"[bold red]You ran out of supplies on turn {self.turn}. Game over.[/]")

    def start(self):
        """Place the player on the map and collect what is on the first square."""
        Trader.reset_clock()
        self._run_and_log(self.game_map.spawn_player, self.player)
        self._collect()
        self._plan()
        self._check_game_over()

    def step(self):
        """
        Take one turn: the brain moves the player one square along its plan,
        or the player rests if they can't afford the move. Then anything on
        the square is collected and the traders' clock moves forward.
        """
        self._plan()  # may switch to a different brain
        brain = self.player.brain

        if brain.path.is_empty():
            self.add_log("Nothing to head for, so you rest.")
            self._run_and_log(self.game_map.stayed_in_square, self.player)
        else:
            move = brain.path.path[0]
            x = self.player.curr_x + move.value[0]
            y = self.player.curr_y + move.value[1]
            if self.game_map.can_enter_square(self.player, x, y):
                brain.make_move()
                self._run_and_log(self.game_map.square_entered, self.player)
            else:
                terrain = self.game_map.get_terrain(x, y)
                self.add_log(f"Not enough supplies to enter the {terrain.name}, so you rest.")
                self._run_and_log(self.game_map.stayed_in_square, self.player)

        self._collect()
        Trader.advance_turn()
        self.turn += 1
        self._check_game_over()
        if not self.over:
            self._plan()  # show the plan for the next turn

    # ------------------------------------------------------------------ #
    # User actions
    # ------------------------------------------------------------------ #
    def use_item_menu(self):
        """Let the user pick an item from the inventory to eat or drink."""
        if not self.player.inventory:
            self.add_log("Your inventory is empty.")
            return

        self.dashboard.show(self, "Type the number of the item to use, or press Enter to go back.")
        choice = self.console.input("use> ").strip()
        if choice == "":
            return
        if not choice.isdigit() or not 1 <= int(choice) <= len(self.player.inventory):
            self.add_log(f"There is no item number '{choice}'.")
            return

        water, food = self.player.curr_water, self.player.curr_food
        item = self.player.use_item(int(choice) - 1)
        self.add_log(f"Used {item.name}: water {water} -> {self.player.curr_water}, "
                     f"food {food} -> {self.player.curr_food}.")

    def trade_menu(self):
        """Haggle with the trader on the player's square until a deal or walking away."""
        terrain = self.game_map.get_terrain(*self.player.get_curr_location())
        trader = terrain.trader
        if trader is None:
            self.add_log("There is no trader on this square.")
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
                    self.add_log("You walked away from the trader.")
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
                self.add_log(f"Trade done: {response.offer}.")
            self.add_log(f'Trader: "{response.message}"')
            return

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    def add_log(self, line: str):
        """Add a line to the log shown on the dashboard."""
        self.log.append(line)

    def _plan(self):
        """
        Pick the brain that fits what the player needs most right now, then
        ask it for a path. If it has nothing to head for, take one step east
        toward the goal instead.
        """
        brain_type = choose_brain_type(self.player)
        if type(self.player.brain) is not brain_type:
            self.player.set_brain(brain_type(self.player))
            self.add_log(f"Switched to {brain_type.__name__}: {BRAIN_REASONS[brain_type]}.")

        brain = self.player.brain
        if brain.get_path().is_empty():
            brain.path = self.player.vision_scope.step_east()

    def _collect(self):
        """Collect everything on the player's square and log what was found."""
        items_before = len(self.player.inventory)
        gold_before = self.player.curr_gold
        self.game_map.collect_items(self.player)

        for item in self.player.inventory[items_before:]:
            self.add_log(f"Collected {item.name}.")
        gold_found = self.player.curr_gold - gold_before
        if gold_found:
            self.add_log(f"Found {gold_found} gold.")

    def _check_game_over(self):
        """End the game if the player died or reached the east edge."""
        if not self.player.is_alive():
            self.over = True
        elif self.player.curr_x == self.game_map.width - 1:
            self.over = True
            self.won = True

    def _run_and_log(self, action, *args):
        """
        Run a map action and put anything it prints (such as the terrain
        descriptions) into the log instead of the terminal.
        """
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            action(*args)
        for line in output.getvalue().splitlines():
            line = line.strip()
            if line:
                self.add_log(line)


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


def main():
    """Set up and run the Wilderness Survival System."""
    print("Welcome to the Wilderness Survival System")

    width = get_dimension("width")
    height = get_dimension("height")
    difficulty = get_difficulty()

    game_map = GameMap(width, height, difficulty)
    player = Player(MAX_STRENGTH, MAX_WATER, MAX_FOOD)

    Game(game_map, player).run()

if __name__ == "__main__":
    main()
