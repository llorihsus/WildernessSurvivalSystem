import math
import random
from collections import Counter
from dataclasses import dataclass, replace
from enum import Enum
from typing import Callable, List, Optional

from item import Item, Food, Water


# Everything that can change hands in a trade
RESOURCES = ("gold", "water", "food")

# What a trader sells. Gold is only ever paid to a trader, never received from one.
TRADER_GOODS = ("water", "food")

# Names of the Player properties the trader reads. Amounts are changed through
# the matching Player method, e.g. "curr_gold" is changed with change_curr_gold().
PLAYER_STOCK_ATTR = {"gold": "curr_gold", "water": "curr_water", "food": "curr_food"}

def _item_resource(item):
    """'water' or 'food' for an inventory item, or None for anything else."""
    if isinstance(item, Water):
        return "water"
    if isinstance(item, Food):
        return "food"
    return None


# tolerance for comparing floating point trade values
EPSILON = 1e-9


@dataclass(frozen=True)
class Bundle:
    """An amount of gold, water, and food (one side of a trade)."""
    gold: int = 0
    water: int = 0
    food: int = 0

    def __post_init__(self):
        for resource in RESOURCES:
            amount = getattr(self, resource)
            if isinstance(amount, bool) or not isinstance(amount, int):
                raise TypeError(f"{resource} must be a whole number, got {amount!r}")
            if amount < 0:
                raise ValueError(f"{resource} cannot be negative, got {amount}")

    def amount(self, resource: str) -> int:
        """How much of one resource ('gold', 'water', or 'food') this holds."""
        return getattr(self, resource)

    def is_empty(self) -> bool:
        return all(self.amount(r) == 0 for r in RESOURCES)

    def __str__(self):
        parts = [f"{self.amount(r)} {r}" for r in RESOURCES if self.amount(r) > 0]
        return " and ".join(parts) if parts else "nothing"


@dataclass(frozen=True)
class TradeOffer:
    """
    One proposed deal, from the player's point of view.

    The player pays with gold and with food and water items from their
    inventory. `offered` is what the payment is worth: its gold, plus the
    water and food bonus of the items, so a Rabbit (+4 food) counts as
    4 food. `items` lists the inventory items handed over.
    """
    offered: Bundle      # what the payment is worth (gold plus the items' bonus)
    requested: Bundle    # what the player receives
    items: tuple = ()    # inventory items the player hands over

    @classmethod
    def paying(cls, gold: int, items, requested: Bundle) -> "TradeOffer":
        """Build an offer of some gold and inventory items for the requested goods."""
        items = tuple(items)
        water = sum(item.bonus for item in items if isinstance(item, Water))
        food = sum(item.bonus for item in items if isinstance(item, Food))
        return cls(Bundle(gold=gold, water=water, food=food), requested, items)

    def describe_payment(self) -> str:
        """What the player hands over, such as '2 gold and Rabbit x2'."""
        parts = [f"{self.offered.gold} gold"] if self.offered.gold else []
        counts = Counter(item.name for item in self.items)
        parts += [name if n == 1 else f"{name} x{n}" for name, n in counts.items()]
        return " and ".join(parts) if parts else "nothing"

    def __str__(self):
        return f"you give {self.describe_payment()}, you get {self.requested}"


class TradeStatus(Enum):
    """The possible outcomes of presenting an offer to a trader."""
    ACCEPTED = "accepted"        # deal done, resources exchanged
    COUNTERED = "countered"      # trader proposes a different deal
    REJECTED = "rejected"        # trader is out of patience and ends the talks
    INVALID = "invalid"          # the offer itself is impossible; nothing changed
    UNAVAILABLE = "unavailable"  # trader isn't taking offers right now


@dataclass
class TradeResponse:
    """What the trader says back after an offer."""
    status: TradeStatus
    message: str
    offer: Optional[TradeOffer] = None  # the deal made (ACCEPTED) or proposed (COUNTERED)

    @property
    def accepted(self) -> bool:
        return self.status == TradeStatus.ACCEPTED

    @property
    def countered(self) -> bool:
        return self.status == TradeStatus.COUNTERED

    @property
    def rejected(self) -> bool:
        return self.status == TradeStatus.REJECTED

    def __str__(self):
        text = f'[{self.status.name}] "{self.message}"'
        return f"{text} -> {self.offer}" if self.offer else text


class TraderState(Enum):
    """The states from the Trader state diagram."""
    IDLE = "Idle in Square"
    EVALUATING = "Evaluating Offer"
    COUNTER_OFFERING = "Counter-Offering"
    TRADE_ACCEPTED = "Trade Accepted"
    MAD = "Mad / Reject Trade"


class Trader:
    """
    The standard trader. It has an unlimited supply of water and food, which
    the player pays for with gold, water, food, or a mix (the trader never
    gives out gold). It trades at fixed relative values (PRICES), but always
    wants to come out slightly ahead so the player can't exploit it.

    Subclasses change its personality by overriding small hooks:
        required_margin()     how much extra value it demands this round
        is_insulting()        whether an offer is so low it ends the talks at once
        counter_strategies()  how it builds counter-offers (and in what order)
    and by passing different patience / margin / cooldown values.
    """

    # Relative worth of one unit of each resource. Gold is the currency, so it
    # is worth a bit more than a unit of water or food.
    PRICES = {"gold": 3, "water": 2, "food": 2}

    # Shared game clock for every trader (see advance_turn).
    current_turn = 0

    GREETING = "Greetings, traveller! I've got goods to swap."
    ACCEPT_LINE = "Deal! A pleasure doing business."
    COUNTER_LINE = "Not quite. How about this instead?"
    REJECT_LINE = "No deal. I'm done haggling with you for now."
    BUSY_ACCEPTED_LINE = "We've already traded today. Come back tomorrow."
    BUSY_MAD_LINE = "I'm still annoyed with you. Come back later."

    def __init__(
        self,
        patience_limit: int = 3,
        base_margin: float = 0.15,
        min_margin: float = 0.0,
        cooldown_turns: int = 1,
        rng: Optional[random.Random] = None,
    ):
        """
        patience_limit  how many counter-offers it makes before it loses patience
        base_margin     extra value it wants on top of a fair swap (0.15 = 15%)
        min_margin      the lowest margin it will ever accept
        cooldown_turns  turns it refuses to talk after getting mad
        rng             random source (pass a seeded Random for repeatable games)
        """
        self.name = "Travelling Trader"  # same for every type: the player can't tell them apart
        self.trader_type = type(self).__name__
        self.patience_limit = patience_limit
        self.base_margin = base_margin
        self.min_margin = min_margin
        self.cooldown_turns = cooldown_turns
        self.rng = rng if rng is not None else random.Random()

        # The wares on offer, shown to the player. Supply is unlimited.
        # Gold isn't here: the player pays with gold but can't buy it.
        self.inventory: List[Item] = [
            Water("Water Flask", self.PRICES["water"], 1, True),
            Food("Trail Rations", self.PRICES["food"], 1, True),
        ]

        self.counter_count = 0                            # counter-offers made so far
        self._state = TraderState.IDLE
        self._pending_offer: Optional[TradeOffer] = None  # the counter-offer on the table
        self._negotiation_turn = 0                        # turn the negotiation is on
        self._ready_turn = 0                              # turn the trader is available again

    # ------------------------------------------------------------------ #
    # Game clock
    # ------------------------------------------------------------------ #
    @classmethod
    def advance_turn(cls):
        """Move every trader forward one turn. Call once per game turn."""
        Trader.current_turn += 1  # always on Trader so all subclasses share one clock

    @classmethod
    def reset_clock(cls):
        """Reset the shared clock (use when starting a new game)."""
        Trader.current_turn = 0

    # ------------------------------------------------------------------ #
    # State
    # ------------------------------------------------------------------ #
    @property
    def state(self) -> TraderState:
        """The trader's current state (cooldowns are applied automatically)."""
        self._refresh()
        return self._state

    def _refresh(self):
        """Return to Idle if a cooldown has ended or a negotiation went stale."""
        now = Trader.current_turn
        if self._state in (TraderState.TRADE_ACCEPTED, TraderState.MAD):
            if now >= self._ready_turn:
                self._become_idle()
        elif self._state == TraderState.COUNTER_OFFERING:
            # A negotiation only lasts for the turn it started on.
            if now > self._negotiation_turn:
                self._become_idle()

    def _become_idle(self):
        self._state = TraderState.IDLE
        self.counter_count = 0
        self._pending_offer = None

    # ------------------------------------------------------------------ #
    # Showing what the trader has
    # ------------------------------------------------------------------ #
    def describe_items(self) -> str:
        """Return a description of the trader's wares."""
        lines = [f'{self.name}: "{self.GREETING}"', "  Wares (unlimited supply):"]
        lines += [f"   - {item.name}" for item in self.inventory]
        lines.append("  Rough values: "
                     + ", ".join(f"1 {r} = {self.PRICES[r]}" for r in RESOURCES))
        lines.append("  Goods you buy go into your inventory as Water Flasks and Trail Rations (+1 each).")
        return "\n".join(lines)

    def show_items(self):
        """Print the trader's wares (the 'show_items' step in the diagrams)."""
        print(self.describe_items())

    # ------------------------------------------------------------------ #
    # Personality hooks (overridden by subclasses)
    # ------------------------------------------------------------------ #
    def required_margin(self) -> float:
        """Extra value (as a fraction) the trader wants for this evaluation."""
        return max(self.min_margin, self.base_margin)

    @classmethod
    def make_goods(cls, resource: str) -> Item:
        """One unit of a good the trader sells, as an inventory item worth +1."""
        if resource == "water":
            return Water("Water Flask", cls.PRICES["water"], 1)
        return Food("Trail Rations", cls.PRICES["food"], 1)

    def is_insulting(self, offer: TradeOffer) -> bool:
        """True if the offer is so low the trader ends the talks immediately."""
        return False

    def counter_strategies(self) -> List[Callable]:
        """The ways this trader tries to build a counter-offer, in order."""
        return [self._shrink_request, self._raise_offer]

    # ------------------------------------------------------------------ #
    # Public entry points
    # ------------------------------------------------------------------ #
    def trade(self, player, offer: TradeOffer) -> TradeResponse:
        """
        Present an offer (or a counter-offer) to the trader. This is the method
        the Player/Brain should call; it checks everything and returns a
        TradeResponse describing what happened.
        """
        self._refresh()

        if self._state == TraderState.TRADE_ACCEPTED:
            return TradeResponse(TradeStatus.UNAVAILABLE, self.BUSY_ACCEPTED_LINE)
        if self._state == TraderState.MAD:
            return TradeResponse(TradeStatus.UNAVAILABLE, self.BUSY_MAD_LINE)

        problem = self._validate(player, offer)
        if problem:
            return TradeResponse(TradeStatus.INVALID, problem)

        if self._pending_offer is not None and offer == self._pending_offer:
            return self.accept_trade(player, offer)

        return self.evaluate_offer(player, offer)

    def accept_counter_offer(self, player) -> TradeResponse:
        """Accept the trader's most recent counter-offer."""
        self._refresh()
        if self._pending_offer is None:
            return TradeResponse(TradeStatus.INVALID, "There is no counter-offer to accept.")
        return self.trade(player, self._pending_offer)

    def walk_away(self):
        """The player ends a negotiation without a deal (no hard feelings)."""
        self._refresh()
        if self._state == TraderState.COUNTER_OFFERING:
            self._become_idle()

    # ------------------------------------------------------------------ #
    # Decision making (the Evaluating Offer state)
    # ------------------------------------------------------------------ #
    def evaluate_offer(self, player, offer: TradeOffer) -> TradeResponse:
        """
        Decide whether to accept, counter, or reject. Expects an offer that has
        already passed validation (trade() does this for you).
        """
        margin = self.required_margin()  # decided once so a whole evaluation is consistent
        self._state = TraderState.EVALUATING

        if self.check_offer_fairness(offer, margin):
            return self.accept_trade(player, offer)

        # The offer is too low. Can the trader still be bothered to haggle?
        if self.is_insulting(offer) or not self.check_patience():
            return self.reject_trade()

        counter = self.make_counter_offer(player, offer, margin)
        if counter is None:
            return self.reject_trade()  # no workable deal exists
        return self.present_trade(counter)

    def value_of(self, bundle: Bundle) -> float:
        """The total trade value of a bundle."""
        return sum(self.PRICES[r] * bundle.amount(r) for r in RESOURCES)

    def check_offer_fairness(self, offer: TradeOffer, margin: Optional[float] = None) -> bool:
        """True if what the trader receives is worth enough for what it gives."""
        if margin is None:
            margin = self.required_margin()
        received = self.value_of(offer.offered)
        given = self.value_of(offer.requested)
        return received + EPSILON >= given * (1 + margin)

    def check_patience(self) -> bool:
        """True if the trader will still make another counter-offer."""
        return self.counter_count < self.patience_limit

    # ------------------------------------------------------------------ #
    # Actions (the outcomes in the state diagram)
    # ------------------------------------------------------------------ #
    def accept_trade(self, player, offer: TradeOffer) -> TradeResponse:
        """Trade Accepted: swap the resources and rest until the next turn."""
        self.exchange_resources(player, offer)
        self._state = TraderState.TRADE_ACCEPTED
        self._ready_turn = Trader.current_turn + 1
        self._pending_offer = None
        return TradeResponse(TradeStatus.ACCEPTED, self.ACCEPT_LINE, offer)

    def present_trade(self, counter: TradeOffer) -> TradeResponse:
        """Counter-Offering: put a new proposal on the table."""
        self.counter_count += 1
        self._state = TraderState.COUNTER_OFFERING
        self._pending_offer = counter
        self._negotiation_turn = Trader.current_turn
        return TradeResponse(TradeStatus.COUNTERED, self.COUNTER_LINE, counter)

    def reject_trade(self) -> TradeResponse:
        """Mad / Reject Trade: end the talks and refuse to deal for a while."""
        self.end_negotiation()
        self._state = TraderState.MAD
        self._ready_turn = Trader.current_turn + self.cooldown_turns
        return TradeResponse(TradeStatus.REJECTED, self.REJECT_LINE)

    def end_negotiation(self):
        """Throw away any counter-offer that was on the table."""
        self._pending_offer = None

    def exchange_resources(self, player, offer: TradeOffer):
        """
        Move the resources. The player pays the offer's gold and hands over
        its inventory items, and receives `requested` as inventory items
        (one Water Flask or Trail Rations per unit) to use whenever they like.
        """
        problem = self._validate(player, offer)
        if problem:
            raise ValueError(problem)
        if offer.offered.gold:
            player.change_curr_gold(-offer.offered.gold)
        for item in offer.items:
            player.remove_item(item)
        for resource in TRADER_GOODS:
            for _ in range(offer.requested.amount(resource)):
                player.collect_item(self.make_goods(resource))

    # ------------------------------------------------------------------ #
    # Building counter-offers
    # ------------------------------------------------------------------ #
    def make_counter_offer(self, player, offer: TradeOffer, margin: float) -> Optional[TradeOffer]:
        """Try each strategy in turn; return the first fair, affordable counter."""
        for strategy in self.counter_strategies():
            counter = strategy(player, offer, margin)
            if (counter is not None
                    and counter != offer
                    and self._validate(player, counter) is None
                    and self.check_offer_fairness(counter, margin)):
                return counter
        return None

    def _shrink_request(self, player, offer: TradeOffer, margin: float) -> Optional[TradeOffer]:
        """Counter by giving less: keep the player's payment, cut what they get."""
        budget = self.value_of(offer.offered) / (1 + margin)
        amounts = {r: offer.requested.amount(r) for r in RESOURCES}

        def total():
            return sum(self.PRICES[r] * amounts[r] for r in RESOURCES)

        while total() > budget + EPSILON:
            # Remove one unit from whichever resource is worth the most.
            biggest = max((r for r in RESOURCES if amounts[r] > 0),
                          key=lambda r: self.PRICES[r] * amounts[r])
            amounts[biggest] -= 1

        smaller = Bundle(**amounts)
        if smaller.is_empty():
            return None  # the payment can't even buy one unit
        return replace(offer, requested=smaller)

    def _raise_offer(self, player, offer: TradeOffer, margin: float) -> Optional[TradeOffer]:
        """Counter by asking for more: keep what they get, raise the payment."""
        needed = self.value_of(offer.requested) * (1 + margin) - self.value_of(offer.offered)
        gold = offer.offered.gold
        items = list(offer.items)

        # Ask for more gold first
        spare_gold = self._held(player, "gold") - gold
        if needed > EPSILON and spare_gold > 0:
            extra = min(spare_gold, math.ceil((needed - EPSILON) / self.PRICES["gold"]))
            gold += extra
            needed -= extra * self.PRICES["gold"]

        # Then more of the player's food and water items, smallest first,
        # skipping any of the kind they are asking for
        if needed > EPSILON:
            spare_items = self._spare_items(player, items, offer.requested)
            for item in sorted(spare_items, key=lambda i: i.bonus):
                if needed <= EPSILON:
                    break
                items.append(item)
                needed -= item.bonus * self.PRICES[_item_resource(item)]

        if needed > EPSILON:
            return None  # the player can't afford a fair price
        return TradeOffer.paying(gold, items, offer.requested)

    @staticmethod
    def _spare_items(player, already_offered, requested: Bundle) -> list:
        """The player's food and water items not already in the offer, minus the kind requested."""
        left = Counter(item.name for item in already_offered)
        spare = []
        for item in getattr(player, "inventory", []):
            if left[item.name] > 0:
                left[item.name] -= 1      # this copy is already in the offer
                continue
            resource = _item_resource(item)
            if resource is not None and requested.amount(resource) == 0:
                spare.append(item)
        return spare

    # ------------------------------------------------------------------ #
    # Checking that an offer is actually possible
    # ------------------------------------------------------------------ #
    @staticmethod
    def _held(player, resource: str) -> int:
        """Whole units of a resource the player currently has."""
        return int(math.floor(getattr(player, PLAYER_STOCK_ATTR[resource], 0)))

    def _validate(self, player, offer: TradeOffer) -> Optional[str]:
        """Return a reason the offer is impossible, or None if it is fine."""
        if offer.offered.is_empty() or offer.requested.is_empty():
            return "A trade needs something offered and something requested."

        for resource in RESOURCES:
            if resource not in TRADER_GOODS and offer.requested.amount(resource):
                return f"I don't sell {resource}. I only sell {' and '.join(TRADER_GOODS)}."

        for resource in RESOURCES:
            if offer.offered.amount(resource) and offer.requested.amount(resource):
                return f"You can't offer and request {resource} in the same trade."

        have_gold = self._held(player, "gold")
        if offer.offered.gold > have_gold:
            return f"You only have {have_gold} gold but offered {offer.offered.gold}."

        # Food and water are paid with inventory items, and must match their worth
        backed = TradeOffer.paying(offer.offered.gold, offer.items, offer.requested).offered
        if backed != offer.offered:
            return "Pay for goods with gold, or with food and water items from your inventory."

        held = Counter(item.name for item in getattr(player, "inventory", []))
        for name, count in Counter(item.name for item in offer.items).items():
            if count > held[name]:
                return f"You only have {held[name]} {name} but offered {count}."
        return None

    def __repr__(self):
        return f"<{self.trader_type} state={self.state.name} counters={self.counter_count}>"


class GrumpyTrader(Trader):
    """
    Short-tempered and greedy. Wants a big margin, only makes two counter-offers
    before losing his temper, sulks for several turns afterwards, and storms off
    immediately if an offer is insultingly low. His counter-offers demand that
    the player pay more rather than accept less.
    """
    GREETING = "What do you want? Make it quick."
    ACCEPT_LINE = "Hmph. Fine. Take it and go."
    COUNTER_LINE = "Is that the best you've got? Try this."
    REJECT_LINE = "Enough! Get out of my sight!"
    BUSY_ACCEPTED_LINE = "We're done for today. Leave me be."
    BUSY_MAD_LINE = "I said get lost!"

    INSULT_RATIO = 0.5  # offers worth under half of what is asked are insulting

    def __init__(self, rng: Optional[random.Random] = None):
        super().__init__(patience_limit=2, base_margin=0.30, cooldown_turns=3, rng=rng)

    def is_insulting(self, offer: TradeOffer) -> bool:
        return self.value_of(offer.offered) < self.INSULT_RATIO * self.value_of(offer.requested)

    def counter_strategies(self) -> List[Callable]:
        return [self._raise_offer, self._shrink_request]


class FickleTrader(Trader):
    """
    Changes its mind. The margin it demands is re-rolled for every offer, so the
    same offer can be refused one moment and accepted the next. Once it has made
    a counter-offer, though, it sticks to it.
    """
    GREETING = "Ah, a customer! Let's see what mood I'm in today..."
    ACCEPT_LINE = "You know what? Yes! Deal!"
    COUNTER_LINE = "Hmm, on second thought, what about this?"
    REJECT_LINE = "I've changed my mind about the whole thing. Goodbye!"

    def __init__(self, rng: Optional[random.Random] = None):
        # base_margin is the highest margin it might demand; min_margin the lowest.
        super().__init__(patience_limit=4, base_margin=0.45, min_margin=0.0, rng=rng)

    def required_margin(self) -> float:
        return self.rng.uniform(self.min_margin, self.base_margin)


class FriendlyTrader(Trader):
    """
    Starts with a decent margin but warms up to the player: every counter-offer
    lowers the margin it demands. Very patient, but never gives goods away
    (it always keeps a small minimum profit).
    """
    GREETING = "Welcome, friend! Sit, rest, let's find a deal that suits us both."
    ACCEPT_LINE = "Wonderful! Safe travels, friend."
    COUNTER_LINE = "Close! Let's meet in the middle, shall we?"
    REJECT_LINE = "Sorry, friend, we just can't agree today."

    SOFTENING_PER_COUNTER = 0.05  # margin drops by this much per counter-offer

    def __init__(self, rng: Optional[random.Random] = None):
        super().__init__(patience_limit=5, base_margin=0.20, min_margin=0.05, rng=rng)

    def required_margin(self) -> float:
        softened = self.base_margin - self.SOFTENING_PER_COUNTER * self.counter_count
        return max(self.min_margin, softened)


# Every kind of trader the game can place on the map
TRADER_TYPES = (Trader, GrumpyTrader, FickleTrader, FriendlyTrader)


def create_random_trader(rng: Optional[random.Random] = None) -> Trader:
    """Create a trader of a randomly chosen type (the player can't tell which)."""
    chooser = rng if rng is not None else random
    return chooser.choice(TRADER_TYPES)()


class _DemoPlayer:
    """A minimal stand-in for the real Player, used only by the demo."""

    def __init__(self):
        self.curr_gold = 5
        self.curr_water = 6
        self.curr_food = 6
        self.max_water = 20
        self.max_food = 20
        self.inventory = [Food("Rabbit", 3, 4), Food("Mushrooms", 2, 3), Water("River Water", 2, 3)]

    def collect_item(self, item):
        self.inventory.append(item)

    def remove_item(self, item):
        for index, held in enumerate(self.inventory):
            if held.name == item.name:
                return self.inventory.pop(index)
        raise ValueError(f"No {item.name} in the inventory.")

    def change_curr_gold(self, amount: int):
        self.curr_gold += amount

    def change_curr_water(self, amount: int):
        self.curr_water += amount

    def change_curr_food(self, amount: int):
        self.curr_food += amount

    def __str__(self):
        return (f"You have {self.curr_gold} gold, {self.curr_water}/{self.max_water} water, "
                f"{self.curr_food}/{self.max_food} food, and {len(self.inventory)} items.")


def parse_bundle(text: str) -> Bundle:
    """Turn text like '2 food and 1 gold' into a Bundle."""
    tokens = [t for t in text.replace(",", " ").replace("+", " ").split() if t.lower() != "and"]
    if not tokens or len(tokens) % 2:
        raise ValueError("Write amounts like '2 food and 1 gold'.")
    amounts = {}
    for i in range(0, len(tokens), 2):
        try:
            count = int(tokens[i])
        except ValueError:
            raise ValueError(f"'{tokens[i]}' is not a whole number.")
        resource = tokens[i + 1].lower()
        if resource not in RESOURCES:
            raise ValueError(f"'{resource}' isn't tradeable. Use gold, water, or food.")
        amounts[resource] = amounts.get(resource, 0) + count
    return Bundle(**amounts)


def parse_offer(text: str) -> TradeOffer:
    """Turn text like '2 food and 1 gold for 3 water' into a TradeOffer."""
    parts = text.lower().split(" for ")
    if len(parts) != 2:
        raise ValueError("Write an offer like: 2 food and 1 gold for 3 water")
    return TradeOffer(parse_bundle(parts[0]), parse_bundle(parts[1]))


def _play_interactively():
    """Let a person haggle with a trader of their choice."""
    print("Pick a trader:")
    for number, kind in enumerate(TRADER_TYPES, start=1):
        print(f"  {number}. {kind.__name__}")
    print(f"  {len(TRADER_TYPES) + 1}. Random")
    try:
        choice = input("> ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return
    if choice.isdigit() and 1 <= int(choice) <= len(TRADER_TYPES):
        trader = TRADER_TYPES[int(choice) - 1]()
    else:
        trader = create_random_trader()

    player = _DemoPlayer()
    Trader.reset_clock()
    print()
    trader.show_items()
    print("\nAt the > prompt, type one of:")
    print("  an offer, written as: <what you give> for <what you get>")
    print("      example:  3 gold for 3 water   (the full game also lets you pay with items)")
    print("  accept   take the trader's last counter-offer")
    print("  next     let a day pass (traders trade once per day)")
    print("  quit     leave (exit and q also work)\n")

    while True:
        print(f"[turn {Trader.current_turn}] {player}")
        try:
            command = input("> ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if command == "":
            continue
        if command in ("quit", "exit", "q"):
            break
        if command == "next":
            Trader.advance_turn()
            print("A new day dawns.\n")
            continue
        if command in ("accept", "a"):
            response = trader.accept_counter_offer(player)
        else:
            try:
                response = trader.trade(player, parse_offer(command))
            except ValueError as error:
                print(f"  Sorry, I didn't understand that. {error}")
                print("  (Or type accept, next, or quit.)\n")
                continue
        print(f"  Trader: {response}\n")


def _run_automated_demo():
    """Show every trader type facing a haggler who accepts, and one who won't budge."""
    scenarios = (("accepts the first counter-offer", True),
                 ("never changes the offer", False))
    # trader's opening margin, so each personality has to decide how to react
    nearly_fair = TradeOffer.paying(3, [Food("Rabbit", 3, 4)], Bundle(water=8))
    for kind in TRADER_TYPES:
        for description, accepts_counter in scenarios:
            Trader.reset_clock()
            trader = kind(rng=random.Random(3))
            player = _DemoPlayer()
            print(f"=== {kind.__name__}: player {description} ===")
            print(f"  {player}")
            print(f"  Player offers: {nearly_fair}")
            for _ in range(10):
                response = trader.trade(player, nearly_fair)
                print(f"  Trader: {response}")
                if response.countered and accepts_counter:
                    print("  Player accepts the counter-offer.")
                    response = trader.accept_counter_offer(player)
                    print(f"  Trader: {response}")
                if not response.countered or accepts_counter:
                    break
            print(f"  Result: {trader.state.value}. {player}\n")


if __name__ == "__main__":
    import sys
    if "--auto" in sys.argv:
        _run_automated_demo()
    else:
        _play_interactively()