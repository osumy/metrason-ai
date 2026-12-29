"""Interactive CLI human agent for playing Metrason."""

from __future__ import annotations

from metrason.core.agent import Agent
from metrason.core.game import Game
from metrason.games.metrason.state import Action, MetrasonState, Player


class HumanAgent(Agent[MetrasonState, Action, int]):
    """CLI agent that displays the board and prompts the user to choose a legal move."""

    def __init__(self, name: str = "Human", use_color: bool = False) -> None:
        super().__init__(name=name)
        self.use_color = use_color

    def select_action(
        self, game: Game[MetrasonState, Action, int], state: MetrasonState
    ) -> Action:
        actions = list(game.actions(state))
        if not actions:
            raise RuntimeError("No legal actions available for HumanAgent.")

        player_label = Player(game.to_move(state)).label
        print()
        print(game.display(state))
        print(f"\n{player_label}'s turn ({len(actions)} legal moves):")
        for idx, act in enumerate(actions):
            end = "\n" if (idx + 1) % 6 == 0 else "  "
            print(f"[{idx:>2}] {str(act):<8}", end=end)
        if len(actions) % 6 != 0:
            print()

        while True:
            raw = input("Choose move index ('?' for help, 'q' to quit): ").strip()
            if raw.lower() == "q":
                raise KeyboardInterrupt("User quit the game.")
            if raw == "?":
                print(
                    "Notation: B(r,c)=Place brick, H(r,c)=Place brick with reserve hat, "
                    "P(r,c)=Pick up wall hat, PASS=Pass turn."
                )
                continue
            try:
                choice = int(raw)
            except ValueError:
                print(f"Invalid input {raw!r}. Enter a number between 0 and {len(actions) - 1}.")
                continue
            if 0 <= choice < len(actions):
                return actions[choice]
            print(f"Choice {choice} out of range [0, {len(actions) - 1}].")
