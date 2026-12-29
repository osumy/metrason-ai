# Problem Statement: Metrason (Original & Proposed Variant)

> Formal specification of the **Metrason** adversarial board game — contrasting the original assignment specification (`Metrason.pdf` & course lecture notes) with our analyzed, mathematically justified enhancements.

---

## 1. Original Game Specification (`Metrason.pdf` + Lecture Notes)

**Metrason** is a deterministic, two-player, turn-based, zero-sum adversarial game with perfect information. Two players — **Orange** (`0`) and **Pink** (`1`) — take turns building a running-bond brick pyramid upward from a flat ground row while competing to capture three floating paper hats.

### 1.1 Components
- **Ground (Base Row)**: Horizontal line of `W` bricks side-by-side.
  - `Metrason.pdf`: `W = 15` (120 total brick slots).
  - Construct prototype demo: `W = 13` (91 total brick slots).
- **Bricks**: Unlimited supply of Orange bricks (Player 0) and Pink bricks (Player 1).
- **Hats**: Exactly **3** paper hats, each capable of covering one brick. Initially unowned (*free*) and placed at random sky coordinates.

### 1.2 Coordinate Geometry (Running-Bond Pyramid)
- Row `r` (0-indexed from the ground, height `r + 1`) contains `W - r` valid brick slots: `c ∈ {0, 1, ..., W - 1 - r}`.
- A brick at `(r, c)` with `r > 0` rests half on `(r - 1, c)` and half on `(r - 1, c + 1)`.
- Its horizontal center is `x = c + 0.5 * r`, placing the apex `(W - 1, 0)` at `x = (W - 1) / 2`.
- Total brick slots in a full pyramid of base `W`:

$$T(W) = \sum_{r=0}^{W-1} (W - r) = \frac{W(W + 1)}{2}$$

### 1.3 Legal Actions per Turn
Each turn consists of **exactly one** of the following:
1. **`PLACE_BRICK(r, c)`**: Place a brick of the active player's color on an empty legal slot `(r, c)`.
2. **`PICKUP_HAT(r, c)`**: Remove one of the active player's own hats currently sitting on the wall and move it into the player's **reserve (rest)** pool. The brick underneath remains on the wall.
3. **`PLACE_WITH_HAT(r, c)`**: Place a new brick on a legal empty slot `(r, c)` and simultaneously deploy one hat from the player's **reserve** onto it. (A hat returned from reserve must drop onto a valid brick slot — it cannot be dropped into empty sky.)

### 1.4 Brick Support & Wall-Hat Blocking Rule
A slot `(r, c)` is brick-legal iff:
1. `0 <= r < W` and `0 <= c < W - r`, and `(r, c)` is empty.
2. If `r > 0`, both supporting bricks `(r - 1, c)` and `(r - 1, c + 1)` are occupied **and neither carries a hat**.
3. Neither horizontal neighbor `(r, c - 1)` nor `(r, c + 1)` currently carries a hat.

Thus, a hat placed on a brick freezes the slots directly to its left and right and prevents that brick from supporting the row above — creating a tactical trade-off between *locking territory* and *removing your own hat to reopen the climb*.

### 1.5 Free Hats & Capture Rules
A free hat is either:
- **Inside the potential pyramid**: aligned with a specific valid slot `(r, c)`.
- **In the margin**: floating outside the left (`side="left"`) or right (`side="right"`) geometric boundary of the pyramid at some row `r`.

When a new brick is placed at `(r, c)`:
1. **Inside capture**: If `(r, c)` matches a free inside hat, the hat lands on `(r, c)` and becomes owned by the active player.
2. **Margin capture**: If one or more free margin hats sit at row `r`, horizontal alignment is not required — the hat is captured and lands on `(r, c)`.
3. **Simultaneous inside + margin (Original PDF §5.3)**: Only the inside hat at `(r, c)` is captured; the margin hat remains free. *(In the professor's quick Construct prototype, an event-handler bug captured both hats at once — see §2.4 below.)*
4. At most **one** hat may sit on any brick at a time.

### 1.6 Termination & Winner Determination
1. **Three-Hat Victory**: If either player owns all **3** hats (wall + reserve combined), the game ends immediately and that player wins.
2. **No Legal Brick Placement (PDF §8.2 & §10)**: When it is player `p`'s turn and no legal brick placement exists:
   - Compute the **provisional winner** from the **highest non-empty row**:
     - Only Orange bricks → Orange wins provisionally.
     - Only Pink bricks → Pink wins provisionally.
     - Both Orange and Pink bricks → Draw provisionally.
   - If `p` is already provisionally winning, or owns no wall hats:
     - **Endgame Reopen Fallback (proposed enhancement)**: Before terminating, check the *other* player (`opp = 1 - p`). If `opp` is **not** strictly winning (`provisional_winner != opp`) and still holds at least one hat on the wall, hand the turn back to `opp` so they may choose **`PICKUP_HAT`** (reopening the wall to keep playing) or **`PASS`** (accepting the current outcome).
     - Otherwise, the game terminates immediately with the provisional result.
   - Else `p` may choose either **`PICKUP_HAT`** (removing a wall hat to reopen brick placement and continue the game) or **`PASS`** (accepting the current outcome and ending the game).

---

## 2. Proposed Enhanced Variant & Mathematical Analysis

Every modification proposed for this project is configurable via `GameConfig` (`metrason/games/metrason/config.py`) so the original rules (`original_15`, `prototype_13`) and proposed variants (`proposed_17`, `proposed_17_tiered`, `proposed_18`, `proposed_19`, `proposed_20`) can be directly compared and benchmarked.

### 2.1 Configurable Board Size: Default `W = 15` (Analysis of `13` to `20`)

The playable default follows the exact **`Metrason.pdf`** specification:
- **Base width**: **`W = 15`** (`T(15) = 120` bricks), configurable at runtime from `7` to `22` in the **Settings** drawer or via `--base-width` in CLI.
- **Initial hat layout**: **`random`** (all 3 free hats placed at independent random heights inside the pyramid or margins), with optional symmetric modes: **`symmetric_tiered`** (two margin hats share a row, center hat offset by ≥ 2 rows) and **`symmetric_center_race`** (all 3 share one row).
- **Double free-hat capture win**: **OFF by default** (exact PDF §5.3: only the inside hat is captured; margin hat remains free), with a toggle in **Settings** to enable the proposed instant-win variant.
- **Starting player**: **Random coin flip** by default (configurable to Orange or Pink).
- **Game modes**: **Play vs AI** (default, with separate color choice and AI model selector: Alpha-Beta with Ridge/Linear/MLP/Heuristic eval, Greedy, or Random), **Two players** (local Human vs Human), and **AI vs AI**.

We also benchmark `W = 17`–`20` (`proposed_17`–`proposed_20`) to analyze scaling inside the professor's recommended range:

| Base Width `W` | Total Bricks `T(W)` | Parity | Hatless Last-Brick Winner | Exact Center on Row 0? | Full-Game Feasibility |
|---:|---:|---|---|---|---|
| 13 (prototype) | 91 | Odd | Player 1 (first) | Yes (`c=6`) | Large tree, early cutoff helpful |
| 15 (PDF original) | 120 | Even | Player 2 (second) | Yes (`c=7`) | Large tree |
| **17 (proposed default)** | **153** | **Odd** | **Player 1 (first)** | **Yes (`c=8`)** | **Requires cutoff + EvalFn** |
| 18 | 171 | Odd | Player 1 (first) | Even row 0; odd row 5 (`c=6`) | Requires cutoff + EvalFn |
| 19 | 190 | Even | Player 2 (second) | Yes (`c=9`) | Requires cutoff + EvalFn |
| 20 | 210 | Even | Player 2 (second) | Even row 0; odd row 5 (`c=7`) | Very deep; slowest simulations |

> **Parity Correction Note**: During the lecture, the formula `13 * 12 / 2` was briefly mentioned informally, which yields 78 (even). The exact triangular number is `T(W) = W(W + 1) / 2`, so `T(13) = 91` (odd → Player 1 places the apex brick in a hatless game), while `T(15) = 120` (even → Player 2 places the apex).

**Why `W = 17`?**
- Falls squarely inside the professor's recommended **17–20** range, making full-tree search to terminal leaves infeasible and cleanly motivating depth-limited Alpha-Beta search (`H-MINIMAX`) paired with a **machine-learned evaluation function**.
- Odd width (`17`) provides an exact single-column vertical axis of symmetry on even rows (including ground row `r = 0` and target row `r = 4`).
- `T(17) = 153` is large enough for rich midgame hat tactics yet ~27% smaller than `T(20) = 210`, allowing fast generation of thousands of self-play training games for regression fitting.

### 2.2 Number of Hats: Keeping `num_hats = 3`
Following the lecture analysis, we keep **exactly 3 free hats**:
- **2 hats** makes the "capture all hats" instant win too trivial (often ending prematurely).
- **4+ hats** dilutes each hat's tactical significance, making the all-hats victory virtually unreachable and cluttering the pyramid.
- **3 hats** forces a compelling tension: neither player can casually concede two hats, and the odd count guarantees one player eventually holds a structural majority if all hats are captured.

### 2.3 Randomized Yet Symmetric Initial Hat Placement
In the original Construct demo (`play.tyact.com/Metrason/v1/102`), every reload starts all 3 paper hats clustered together near the bottom center and scatters them outward to arbitrary sky or margin coordinates. While lively, unrestricted randomness can unfairly spawn a free hat on row `0` (instant Turn-1 capture) or heavily skew one side.

To preserve **both match-to-match variety AND exact mirror fairness** with 3 hats:

- **`symmetric_tiered` (default in `proposed_17` and `proposed_17_tiered`)**:
  - Randomly samples **distinct** heights for the center hat (`r_center`, odd-width row) and the symmetric margin pair (`r_margin`), always separated vertically by **at least 2 rows** (`|r_center - r_margin| >= 2`).
  - Produces either an **arch** (high center prize, lower flanking hats) or an **inverted-V** (low center prize, higher flanking hats) while preserving 100% left-right mirror fairness.
  - Because `r_center` and `r_margin` differ, the 3 hats sit naturally across different sky elevations instead of one flat horizontal line.
- **`symmetric_center_race` (selectable preset `proposed_17_center_race`, `proposed_18`–`20`)**:
  - When `target_row` is unspecified (`None`), each new match randomly selects `r_target` from valid **odd-width** mid-pyramid rows in `[max(2, W // 6), min(W - 3, W // 2)]` (on `W = 17`, rows **`{2, 4, 6, 8}`**).
  - Places **1 free inside hat** at the exact horizontal center `(r_target, (W - r_target) // 2)` and **2 free margin hats** symmetrically flanking left and right at the **same row `r_target`**, creating the horizontal same-row Double-Free-Hat race.
- **`random` (original PDF §2 preset `original_15`)**:
  - Samples 3 distinct coordinates uniformly across inside pyramid slots and left/right margin rows — all 3 hats can sit at 3 completely independent heights (matching the unrestricted demo rule).

In the web UI, all presets open with a smooth **bottom-center scatter animation** inspired by the original demo before settling into their randomized coordinates.

### 2.4 Double Free-Hat Capture Win (Critical Analysis)
In the lecture, the professor noted the Construct prototype bug where landing on an inside hat sharing a row with a margin hat captured both hats simultaneously — and asked us to analyze whether formalizing this as a **bonus instant-win condition** makes the game richer or breaks it.

Our exact rule (`allow_double_free_hat_win=True` in `proposed_17`):
- Triggered **ONLY** by a regular **`PLACE_BRICK`** landing on a **free inside hat** while at least one **free margin hat** exists on the same row.
- **Strictly forbidden** from being triggered using a hat deployed from **reserve** (`PLACE_WITH_HAT` cannot target any slot that would capture a free hat). This preserves the invariant *"at most 1 hat per brick during normal play"* and prevents artificial reserve-hat exploits.
- **Tie-breaker**: If both left and right margin hats exist on that row, the nearest margin hat is captured (left breaks ties).

**Does it break the game?**
- With **random** initial hats, placing an inside + margin hat on row `0` would allow a Turn-1 instant win — which *would* trivialize the game.
- With our **`symmetric_center_race`** setup (`r_target = 4`), it creates a fascinating **"Race vs. Defuse"** dynamic:
  - Climbing straight to `(4, 6)` threatens an instant victory if a margin hat remains on row 4.
  - A defending player has **two concrete counterplays**: (a) place any brick on row 4 to claim a margin hat and *defuse* the bomb, or (b) block the supporting triangle below `(4, 6)` with an owned wall hat!
  - Empirical validation comparing `proposed_17` vs `proposed_17_tiered` vs `original_15` is documented in [`docs/performance-report.md`](performance-report.md).

### 2.5 Randomized Starting Player
Unlike the prototype (which always started with Orange), `GameConfig.first_player = None` flips a fair coin at episode start, and all benchmark tournaments alternate Orange/Pink equally to eliminate first-player bias.

---

## 3. Formal Proof of Finiteness & Acyclicity

Every non-terminal game tree path in Metrason is **strictly finite and acyclic**, guaranteeing that exact Minimax and Alpha-Beta search terminate without cycle detection.

**Proof:** Consider the lexicographic potential pair for any state `s`:

$$\Phi(s) = \big(T(W) - \text{total\_bricks}(s),\; \text{wall\_hats}(s)\big)$$

Every legal action strictly decreases `Φ(s)` (or terminates the game immediately):
- **`PLACE_BRICK`**: increases `total_bricks` by `+1`, so the first component strictly decreases by `1`.
- **`PLACE_WITH_HAT`**: increases `total_bricks` by `+1`, so the first component strictly decreases by `1`.
- **`PICKUP_HAT`**: leaves `total_bricks` unchanged and decreases `wall_hats` by `1` (from at most `3` to `>= 0`), so the second component strictly decreases by `1`.
- **`PASS`**: immediately reaches a terminal state.

Since `0 <= total_bricks <= T(W)` and `0 <= wall_hats <= 3`, every sequence of consecutive pickups has length at most `3`, and every game terminates in at most `2 · T(W)` (tightly bounded by `T(W) + 3 · T(W)` worst case; typically far fewer) plies with **zero cycles**. ∎

---

## 4. Summary of Proposed Changes vs. Original

| Dimension | Original (`Metrason.pdf`) | Prototype (`v1/102`) | Proposed Default (`proposed_17`) |
|---|---|---|---|
| Base width `W` | `15` (`T=120`, even) | `13` (`T=91`, odd) | `17` (`T=153`, odd) |
| Number of free hats | `3` | `3` | `3` (retained after analysis) |
| Initial hat placement | Random coordinates | Random coordinates | Symmetric center-race (`r=4`) |
| Simultaneous inside+margin | Capture inside only | Bug: captures both | Explicit **Double Free-Hat Win** (free hats only) |
| Reserve hat on free hat | Disallowed (1 hat/brick) | Buggy | Strictly disallowed |
| Endgame blocked + wall hat | Pickup or stop | Missing button | Explicit `PICKUP_HAT` or `PASS` |
| Starting player | Fixed / unspecified | Always Orange | Random coin flip (balanced in eval) |
| Rule configurability | Fixed | Fixed | Full `GameConfig` presets for ablation |
