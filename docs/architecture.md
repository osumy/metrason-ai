# Architecture & Decoupling Design

This project strictly separates **game-agnostic abstractions**, **classic adversarial search algorithms**, **Metrason game rules**, **simulation environment**, **machine-learning evaluation**, and **presentation layers**.

## Component Diagram

```mermaid
flowchart TD
    subgraph Core["metrason.core (100% Game-Agnostic)"]
        GameABC["Game[S, A, P] (ABC)"]
        Env["TurnBasedEnv[S, A, P]"]
        AgentABC["Agent[S, A, P] (ABC)"]
    end

    subgraph Search["metrason.search (AIMA Ch. 5 Pseudocode)"]
        Minimax["minimax_search()"]
        AlphaBeta["alpha_beta_search()"]
    end

    subgraph Games["metrason.games"]
        Metrason["MetrasonGame (Game)"]
        TTT["TicTacToeGame (Game)\n(decoupling proof)"]
        Features["MetrasonFeatureExtractor"]
    end

    subgraph Agents["metrason.agents"]
        ABAgent["AlphaBetaAgent (Agent)"]
        RandAgent["RandomAgent (Agent)"]
        GreedyAgent["MetrasonGreedyAgent (Agent)"]
        HumanAgent["HumanAgent (Agent)"]
        MLEval["LinearModelEval (JSON)"]
        HeurEval["heuristic_eval & move_order"]
    end

    subgraph ML["metrason.ml & metrason.eval"]
        Dataset["Self-Play Generator"]
        Trainer["OLS / Ridge / MLP Trainer"]
        Bench["Benchmarks & GIF Renderer"]
    end

    subgraph UI["Interfaces"]
        CLI["scripts/demo.py (CLI)"]
        Web["metrason.web (HTTP + Canvas)"]
    end

    Env --> GameABC
    Env --> AgentABC
    ABAgent --> AgentABC
    ABAgent --> AlphaBeta
    AlphaBeta --> GameABC
    Minimax --> GameABC
    Metrason -.implements.-> GameABC
    TTT -.implements.-> GameABC
    RandAgent --> AgentABC
    GreedyAgent --> AgentABC
    HumanAgent --> AgentABC
    MLEval --> Features
    HeurEval --> Features
    Dataset --> Env
    Trainer --> Dataset
    Bench --> Env
    CLI --> Env
    Web --> Env
```

## Key Design Guarantees

1. **Zero Game-Specific Code in `core/` or `search/`**
   - Enforced automatically by an AST-based pytest check (`test_core_and_search_have_zero_metrason_game_imports`).
   - Verified functionally by solving `TicTacToeGame` using the exact same `TurnBasedEnv`, `AlphaBetaAgent`, and `alpha_beta_search` with zero modifications.

2. **Agent Independence from `Env`**
   - `Agent.select_action(game, state)` takes only the formal `Game` rule specification and an immutable `state` snapshot.
   - An `Agent` never holds a reference to `TurnBasedEnv`, preventing accidental state mutation or environment coupling.

3. **Immutable, Hashable States**
   - `MetrasonState` uses a flat row-major tuple of ints (`W * (W + 1) // 2` elements) and a tuple of frozen `Hat` dataclasses.
   - Transitions create new states without mutating parent states — eliminating `deepcopy` overhead and making recursive search safe and fast.

4. **Pure-JSON Model Serialization**
   - Trained `LinearRegression`, `Ridge`, and `MLPRegressor` models are exported to human-readable JSON (`models/*.json`) and evaluated with pure Python stdlib in `metrason/agents/ml_eval.py`.
   - No `pickle` security risks and zero runtime dependency on `scikit-learn` or `numpy` to play the game.
