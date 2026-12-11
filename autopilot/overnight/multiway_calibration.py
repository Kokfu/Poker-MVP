"""Calibrate multiway Coach on isolated, synthetic Hold'em decision spots."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime
from itertools import combinations
import json
from math import comb, log, sqrt
import os
from pathlib import Path
from random import Random
import sys

# Limit native numerical libraries before importing them in the spawned workers.
for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

import eval7
import numpy as np

BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND))

from coach.multiway import DEFAULT_ITERATIONS, MAX_PUBLIC_ACTIONS, PublicAction, advise_multiway
from poker_analyzer import FULL_DECK, starting_hand_label

DECK = tuple(FULL_DECK)
CARDS = {card: eval7.Card(card) for card in DECK}
STREETS = ("preflop", "flop", "turn", "river")
BOARD_SIZE = (0, 3, 4, 5)
FAMILIES = ("tight", "loose-passive", "aggressive", "card-blind")
OPPONENT_WEIGHTS = (32, 31, 17, 12, 8)
BIG_BLIND = 2
STACK = 100 * BIG_BLIND
ARMS = {"A": (False, False), "B": (True, False), "C": (False, True), "D": (True, True)}
TRUTH_DRAWS = 200_000
HOLDOUT_START = 13_000_000
HOLDOUT_LIMIT = 13_100_000
HOLDOUT_SIZE = 19000
BOOTSTRAP_SEED = 121213
BOOTSTRAP_REPS = 10_000
RANK = {rank: value for value, rank in enumerate("23456789TJQKA", 2)}
STRAIGHTS = ({14, 2, 3, 4, 5}, *(set(range(low, low + 5)) for low in range(2, 11)))


@dataclass(frozen=True)
class Policy:
    preflop_fraction: float
    preflop_raise: float
    # Strong made hand, draw, pair, air.
    open_bet: tuple[float, float, float, float]
    call_bet: tuple[float, float, float, float]


POLICIES = {
    "tight": Policy(.15, .55, (.78, .45, .25, .04), (.98, .77, .35, .015)),
    "loose-passive": Policy(.50, .12, (.32, .13, .11, .05), (.98, .94, .94, .12)),
    "aggressive": Policy(.35, .82, (.94, .79, .72, .47), (.99, .87, .72, .20)),
    "card-blind": Policy(.55, .35, (.37, .37, .37, .37), (.55, .55, .55, .55)),
}


def preflop_score(hand):
    first, second = hand
    high, low = sorted((RANK[first[0]], RANK[second[0]]), reverse=True)
    if high == low:
        return 18 + high * 1.15
    suited = first[1] == second[1]
    return high + .63 * low + 2.25 * suited + .55 * max(0, 4 - (high - low))


def preflop_cutoff(fraction):
    # The cutoff is based on physical starting hands. Equal scores stay grouped.
    scores = sorted(map(preflop_score, combinations(DECK, 2)), reverse=True)
    return scores[round(fraction * len(scores)) - 1]


PREFLOP_CUTOFF = {
    (name, raised): preflop_cutoff(policy.preflop_fraction * (.7 if raised else 1))
    for name, policy in POLICIES.items() if name != "card-blind"
    for raised in (False, True)
}


def preflop_continue(name, hand, *, raised=False):
    if name == "card-blind":
        return POLICIES[name].preflop_fraction
    score = preflop_score(hand)
    if score >= PREFLOP_CUTOFF[name, raised]:
        return .98
    if raised and score >= PREFLOP_CUTOFF[name, False]:
        return .22
    return .014


def postflop_bucket(hand, board):
    joined = hand + board
    value = eval7.evaluate([CARDS[card] for card in joined])
    category = eval7.handtype(value)
    if len(board) == 5 and value == eval7.evaluate([CARDS[card] for card in board]):
        return 3
    hole_ranks = {RANK[card[0]] for card in hand}
    board_ranks = {RANK[card[0]] for card in board}
    private_pair = len(hole_ranks) == 1 or bool(hole_ranks & board_ranks)
    if category in {"Straight", "Flush", "Full House", "Quads", "Straight Flush"}:
        return 0
    if category in {"Two Pair", "Trips"} and private_pair:
        return 0
    if len(board) < 5:
        ranks = board_ranks | hole_ranks
        straight_draw = any(len(seq - ranks) == 1 and seq & hole_ranks for seq in STRAIGHTS)
        flush_draw = any(sum(card[1] == suit for card in joined) == 4 for suit in {c[1] for c in hand})
        if straight_draw or flush_draw:
            return 1
    if private_pair:
        return 2
    return 3


def enter_postflop(name, hand, board, size, *, opening):
    policy = POLICIES[name]
    if name == "card-blind":
        return policy.open_bet[0] if opening else policy.call_bet[0]
    bucket = postflop_bucket(hand, board)
    if opening:
        return policy.open_bet[bucket]
    multiplier = .78 if size > .8 and bucket != 0 else 1.0
    return multiplier * policy.call_bet[bucket]


@dataclass(frozen=True)
class Spot:
    seed: int
    hero: tuple[str, ...]
    board: tuple[str, ...]
    opponents: tuple[tuple[str, str], ...]
    families: tuple[str, ...]
    pot: int
    to_call: int
    street: str
    actions: tuple[PublicAction, ...]


def draw_conditioned(rng, available, policy):
    """Sample this seat's cards and policy draws conditional on its survival."""
    while True:
        first, second = rng.sample(available, 2)
        if policy((first, second)):
            available.remove(first)
            available.remove(second)
            return first, second


def make_spot(seed):
    """Condition each seated player on staying active with no unseen runout."""
    rng = Random(seed)
    count = rng.choices(range(2, 7), OPPONENT_WEIGHTS)[0]
    decision = rng.randrange(len(STREETS))
    families = tuple(rng.choice(FAMILIES) for _ in range(count))
    exposed = rng.sample(DECK, 2 + BOARD_SIZE[decision])
    hero, board = tuple(exposed[:2]), tuple(exposed[2:])
    available = [card for card in DECK if card not in exposed]
    opener = families[0]
    hands = [draw_conditioned(rng, available, lambda hand: rng.random() < preflop_continue(opener, hand))]
    initial_pot = BIG_BLIND * (count + 1)
    raise_preflop = rng.random() < POLICIES[opener].preflop_raise
    additional = rng.choice((4, 6, 8)) if raise_preflop else 0
    later_bets = []
    pot = initial_pot + additional * (count + 1)
    paid = BIG_BLIND + additional
    for street_index in range(1, decision + 1):
        public_board = board[:BOARD_SIZE[street_index]]
        fraction = rng.choice((.35, .55, .75, 1.1))
        # Preserve chips for the decision, so no side pot or runout is forced.
        target = min(max(BIG_BLIND, round(pot * fraction)), STACK - paid - 1)
        wager = 0
        if target >= BIG_BLIND and rng.random() < enter_postflop(
            opener, hands[0], public_board, fraction, opening=True,
        ):
            wager = target
        later_bets.append((public_board, wager, wager / pot))
        if street_index < decision:
            paid += wager
            pot += wager * (count + 1)

    def follower_stayed(name, hand):
        if rng.random() >= preflop_continue(name, hand):
            return False
        if additional and decision and rng.random() >= preflop_continue(name, hand, raised=True):
            return False
        for public_board, wager, fraction in later_bets[:-1]:
            if wager and rng.random() >= enter_postflop(name, hand, public_board, fraction, opening=False):
                return False
        return True

    for name in families[1:]:
        hands.append(draw_conditioned(rng, available, lambda hand: follower_stayed(name, hand)))

    actions = [PublicAction(seat, "preflop", "limp") for seat in range(2, count + 1)]
    if additional:
        pot_before_raise = initial_pot - 1
        actions.append(PublicAction(1, "preflop", "raise", (additional + 1) / pot_before_raise))
    else:
        actions.append(PublicAction(1, "preflop", "limp"))
    if not decision:
        return Spot(seed, hero, board, tuple(hands), families, initial_pot + additional, additional,
                    STREETS[decision], tuple(actions))

    if additional:
        actions.extend(PublicAction(seat, "preflop", "call") for seat in range(2, count + 1))
    for index, (_, wager, fraction) in enumerate(later_bets, 1):
        street = STREETS[index]
        actions.append(PublicAction(1, street, "bet", fraction) if wager else PublicAction(1, street, "check"))
        if index < decision:
            actions.extend(PublicAction(seat, street, "call" if wager else "check") for seat in range(2, count + 1))

    assert len(actions) <= MAX_PUBLIC_ACTIONS
    to_call = later_bets[-1][1]
    return Spot(seed, hero, board, tuple(hands), families, pot + to_call, to_call,
                STREETS[decision], tuple(actions))


def true_equity(spot):
    """Enumerate cheap runouts and sample preflop runouts independently."""
    known = set(spot.hero + spot.board)
    for hand in spot.opponents:
        known.update(hand)
    missing = 5 - len(spot.board)
    remaining = [CARDS[card] for card in DECK if card not in known]
    prefixes = [[CARDS[card] for card in hand + spot.board] for hand in (spot.hero, *spot.opponents)]
    runouts = comb(len(remaining), missing)
    if runouts <= 10_000:
        completions = map(list, combinations(remaining, missing))
        bound = 0.0
    else:
        truth_rng = Random((spot.seed << 32) | 0x54525554)
        runouts = TRUTH_DRAWS
        completions = (truth_rng.sample(remaining, missing) for _ in range(runouts))
        bound = sqrt(log(2 / .05) / (2 * runouts))  # Hoeffding, per spot, at 95%.
    share = 0.0
    evaluate = eval7.evaluate
    for completion in completions:
        hero_rank = evaluate(prefixes[0] + completion)
        tied = 1
        for prefix in prefixes[1:]:
            rank = evaluate(prefix + completion)
            if rank > hero_rank:
                break
            if rank == hero_rank:
                tied += 1
        else:
            share += 1.0 / tied
    return share / runouts, bound, runouts


def evaluate_spot(task):
    seed, iterations = task
    spot = make_spot(seed)
    truth, bound, truth_draws = true_equity(spot)
    advice_seed = (seed << 32) | 0x41445643
    recommendations = {}
    for arm, (actions, implicit) in ARMS.items():
        if implicit and not spot.board:
            recommendations[arm] = recommendations["B" if actions else "A"]
            continue
        os.environ["POKER_COACH_MULTIWAY_RANGES"] = str(int(actions))
        os.environ["POKER_COACH_MULTIWAY_IMPLICIT"] = str(int(implicit))
        advice = advise_multiway(
            list(spot.hero), list(spot.board), len(spot.opponents), spot.pot, spot.to_call,
            iterations, advice_seed, actions=spot.actions if actions else (),
        )
        recommendations[arm] = {"equity": advice["equity"], "action": advice["action"]}
    return {
        **asdict(spot),
        "truth": truth,
        "truth_bound": bound,
        "truth_draws": truth_draws,
        "arm": recommendations,
    }

def lower_priority():
    if sys.platform == "win32":
        from ctypes import wintypes, windll

        kernel = windll.kernel32
        kernel.GetCurrentProcess.restype = wintypes.HANDLE
        kernel.SetPriorityClass.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        if not kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x00004000):
            raise OSError("could not start a below-normal-priority calibration worker")


def register_journal(path, start, spots, iterations, workers, holdout):
    # Exclusive files refuse an accidental restart. The holdout marker is also
    # fixed to the overnight job folder, independent of the requested output.
    if holdout:
        guard = Path(os.environ["LOCALAPPDATA"]) / "Temp" / "poker-1212-multiway" / "holdout-started.json"
        with guard.open("x", encoding="utf-8") as marker:
            json.dump({"at": datetime.now().astimezone().isoformat(), "journal": str(path.resolve()),
                       "start": start, "spots": spots}, marker)
    with path.with_suffix(".meta.json").open("x", encoding="utf-8") as handle:
        json.dump({"start": start, "spots": spots, "iterations": iterations,
                   "workers": workers, "holdout": holdout}, handle)


def calibrate(args, parser):
    if not 1 <= args.workers <= 6:
        parser.error("--workers must be 1 to 6")
    if args.holdout:
        if HOLDOUT_SIZE is None or HOLDOUT_START + HOLDOUT_SIZE > HOLDOUT_LIMIT:
            parser.error("a fixed holdout size must be committed first")
        if args.start is not None or args.spots is not None or args.iterations != DEFAULT_ITERATIONS:
            parser.error("holdout size, first seed and advice iterations are frozen")
        start, spots = HOLDOUT_START, HOLDOUT_SIZE
    else:
        start = args.start if args.start is not None else 0
        spots = args.spots if args.spots is not None else 64
        if start < 0 or spots < 1 or start + spots > 50_000:
            parser.error("development seeds must be in the range 0 to 49,999")
        if args.iterations < 1:
            parser.error("--iterations must be positive")

    lower_priority()
    register_journal(args.output, start, spots, args.iterations, args.workers, args.holdout)
    tasks = ((seed, args.iterations) for seed in range(start, start + spots))
    with (args.output.open("x", encoding="utf-8", buffering=1) as journal,
          ProcessPoolExecutor(max_workers=args.workers, initializer=lower_priority) as pool):
        print(f"start {datetime.now().astimezone().isoformat()} seeds={start}..{start + spots - 1} "
              f"workers={args.workers} advice_draws={args.iterations}", flush=True)
        for index, row in enumerate(pool.map(evaluate_spot, tasks, chunksize=2), 1):
            journal.write(json.dumps(row, separators=(",", ":")) + "\n")
            if index % 100 == 0 or index == spots:
                print(f"progress {datetime.now().astimezone().isoformat()} {index}/{spots}", flush=True)
    print(f"exit {datetime.now().astimezone().isoformat()} code=0", flush=True)


def load_journal(path):
    with path.with_suffix(".meta.json").open(encoding="utf-8") as handle:
        meta = json.load(handle)
    with path.open(encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle]
    if not rows:
        raise ValueError("the run journal has no complete spots")
    expected = range(meta["start"], meta["start"] + meta["spots"])
    if [row["seed"] for row in rows] != list(expected):
        raise ValueError("spot journal must contain the entire registered consecutive sequence")
    if meta["holdout"] and (meta["spots"] != HOLDOUT_SIZE or meta["start"] != HOLDOUT_START):
        raise ValueError("holdout journal does not match frozen seed range")
    return rows, meta


def outcomes(rows):
    """Return per-arm regrets and errors aligned for paired analysis."""
    price = np.array([row["to_call"] for row in rows], dtype=float)
    total = price + np.array([row["pot"] for row in rows])
    facing = price > 0
    truth = np.array([row["truth"] for row in rows])
    truth_bounds = np.array([row["truth_bound"] for row in rows])
    signed = truth * total - price
    correct_continue = truth >= price / total
    correct_bet = truth >= np.minimum(.6, [2 / (len(row["families"]) + 1) for row in rows])
    arms = {}
    for name in ARMS:
        accuracy = np.array([row["arm"][name]["equity"] for row in rows])
        action = np.array([row["arm"][name]["action"] for row in rows])
        wrong = (action != "fold") != correct_continue
        arms[name] = {
            "action": action,
            "regret": np.where(wrong, np.abs(signed) / BIG_BLIND, 0),
            "equity_error": np.abs(accuracy - truth) * 100,
            "decision_error": wrong,
            "bet_agreement": (action == "bet") == correct_bet,
        }
    return facing, arms, facing & (truth_bounds > 0) & (np.abs(signed) <= truth_bounds * total)


def cohort_metrics(arms, facing, mask):
    count = int(mask.sum())
    facing_mask = mask & facing
    free_mask = mask & ~facing
    return {
        "spots": count,
        "facing_bet": int(facing_mask.sum()),
        "arms": {
            name: {
                "regret_bb": float(arm["regret"][facing_mask].mean()) if facing_mask.any() else None,
                "equity_error_pp": float(arm["equity_error"][mask].mean()) if count else None,
                "decision_error": float(arm["decision_error"][facing_mask].mean()) if facing_mask.any() else None,
                "bet_agreement": float(arm["bet_agreement"][free_mask].mean()) if free_mask.any() else None,
                "different_action": int((mask & (arm["action"] != arms["A"]["action"])).sum()),
                "different_fold": int((facing_mask & ((arm["action"] == "fold") !=
                                                    (arms["A"]["action"] == "fold"))).sum()),
            }
            for name, arm in arms.items()
        },
    }


def descriptive_tables(families, counts, streets, facing, arms):
    def summary(mask):
        return cohort_metrics(arms, facing, mask)

    return {
        "all": summary(np.ones(len(families), dtype=bool)),
        "family": {name: summary(families == name) for name in FAMILIES},
        "opponents": {count: summary(counts == count) for count in range(2, 7)},
        "street": {name: summary(streets == name) for name in STREETS},
        "family_by_opponents": {
            name: {count: summary((counts == count) & (families == name)) for count in range(2, 7)}
            for name in FAMILIES
        },
    }


def paired_bootstrap(differences):
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    observed = float(differences.mean())
    boot = np.empty(BOOTSTRAP_REPS)
    for start in range(0, BOOTSTRAP_REPS, 64):
        segment = boot[start:start + 64]
        resampled = rng.integers(len(differences), size=(len(segment), len(differences)), dtype=np.int32)
        segment[:] = differences[resampled].mean(axis=1)
    p_value = (1 + int(np.count_nonzero(boot - observed <= observed))) / (BOOTSTRAP_REPS + 1)
    return observed, np.quantile(boot, [.025, .975]).tolist(), p_value


def holm_rejections(tests):
    ordered = sorted(tests, key=lambda name: tests[name]["bootstrap_one_sided_p"])
    rejected = set()
    for index, name in enumerate(ordered):
        if tests[name]["bootstrap_one_sided_p"] > .05 / (len(ordered) - index):
            break
        rejected.add(name)
    return rejected


def latency_pass(name, latency):
    if latency is None:
        return None
    if name not in latency or "A" not in latency:
        return False
    try:
        arm = latency[name]
        return arm["2"] <= 1500 and arm["3"] <= 1500 and arm["5"] <= 1.10 * latency["A"]["5"]
    except KeyError:
        return False


def registered_gate(tables, facing, arms, latency):
    if int(facing.sum()) < 6000:
        return {"outcome": "insufficient facing-a-bet spots", "winner": None, "tests": {}}

    def test(name):
        delta, interval, p_value = paired_bootstrap((arms[name]["regret"] - arms["A"]["regret"])[facing])
        families = {}
        for family, row in tables["family"].items():
            arm_regret = row["arms"][name]["regret_bb"]
            base_regret = row["arms"]["A"]["regret_bb"]
            families[family] = (arm_regret is not None and base_regret is not None
                                and arm_regret <= 1.10 * base_regret)
        return {"delta_bb": delta, "ci95_bb": interval, "bootstrap_one_sided_p": p_value,
                "ci_below_zero": interval[1] < 0, "family_guards": families,
                "passes_latency": latency_pass(name, latency)}

    def passes_accuracy(result):
        return result["ci_below_zero"] and all(result["family_guards"].values())

    tests = {"D": test("D")}
    combined = tests["D"]
    if passes_accuracy(combined):
        if combined["passes_latency"]:
            return {"outcome": "D passed", "winner": "D", "tests": tests}
        if combined["passes_latency"] is None:
            return {"outcome": "D is awaiting latency", "winner": None, "tests": tests}

    fallback = {name: test(name) for name in ("B", "C")}
    rejected = holm_rejections(fallback)
    tests.update(fallback)
    eligible = []
    pending = False
    for name, result in fallback.items():
        result["holm_rejection"] = name in rejected
        if result["holm_rejection"] and passes_accuracy(result):
            if result["passes_latency"]:
                eligible.append(name)
            elif result["passes_latency"] is None:
                pending = True
    if pending:
        return {"outcome": "fallback arm is awaiting latency", "winner": None, "tests": tests}
    winner = min(eligible, key=lambda name: (tests[name]["delta_bb"], name)) if eligible else None
    return {"outcome": f"{winner} passed" if winner else "no arm passed", "winner": winner, "tests": tests}


def decision_family(row):
    actions = [action for action in row["actions"] if action["street"] == row["street"]]
    actor = actions[0]
    if row["to_call"]:
        actor = next(action for action in reversed(actions) if action["action"] in {"bet", "raise"})
    return row["families"][actor["seat"] - 1]


def worst_spots(rows, facing, arms):
    result = {}
    for name, arm in arms.items():
        indices = np.flatnonzero(facing & (arm["regret"] > 0))
        worst = sorted(indices, key=lambda index: (-arm["regret"][index], rows[index]["seed"]))[:12]
        example = []
        for index in worst:
            row = rows[index]
            hand = row["hero"]
            board = row["board"]
            hand_type = eval7.handtype(eval7.evaluate([CARDS[card] for card in hand + board])) if board else (
                starting_hand_label(hand)
            )
            example.append({"seed": row["seed"], "street": row["street"], "hero": hand, "board": board,
                            "hand_type": hand_type, "family": decision_family(row),
                            "opponents": len(row["opponents"]), "pot": row["pot"], "to_call": row["to_call"],
                            "truth": row["truth"], "truth_bound": row["truth_bound"], "advice": row["arm"][name],
                            "baseline_advice": row["arm"]["A"], "regret_bb": float(arm["regret"][index])})
        result[name] = example
    return result


def report(args):
    rows, meta = load_journal(args.journal)
    family = np.array([decision_family(row) for row in rows])
    counts = np.array([len(row["opponents"]) for row in rows])
    streets = np.array([row["street"] for row in rows])
    facing, arms, uncertain = outcomes(rows)
    tables = descriptive_tables(family, counts, streets, facing, arms)
    metadata = {
        **meta, "facing_bet": int(facing.sum()),
        "truth_max_95_bound_pp": max(row["truth_bound"] for row in rows) * 100,
        "truth_uncertain_facing_spots": int(uncertain.sum()),
        "truth_monte_carlo_spots": sum(row["truth_bound"] > 0 for row in rows),
    }
    output = {"run": metadata, "tables": tables, "worst_spots": worst_spots(rows, facing, arms)}
    if meta["holdout"]:
        latency = json.loads(args.latency.read_text(encoding="utf-8")) if args.latency else None
        output["gate"] = registered_gate(tables, facing, arms, latency)
    else:
        fraction = facing.mean()
        conservative = fraction - 3 * sqrt(fraction * (1 - fraction) / len(rows))
        output["holdout_size_at_dev_facing_rate_minus_3se"] = int(np.ceil(6000 / conservative)) if (
            conservative > 0
        ) else None
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(output, handle, indent=2)
        handle.write("\n")
    print(json.dumps({"run": metadata, "all": tables["all"], "gate": output.get("gate")}), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="produce one development or preregistered holdout journal")
    run.add_argument("--holdout", action="store_true")
    run.add_argument("--start", type=int, help="first development seed")
    run.add_argument("--spots", type=int, help="development spots")
    run.add_argument("--iterations", type=int, default=DEFAULT_ITERATIONS)
    run.add_argument("--workers", type=int, default=3)
    run.add_argument("--output", required=True, type=Path)
    summarize = sub.add_parser("report", help="summarize a completed journal without starting a new run")
    summarize.add_argument("journal", type=Path)
    summarize.add_argument("--output", required=True, type=Path)
    summarize.add_argument("--latency", type=Path, help="typical p95 milliseconds by arm and opponent count")
    args = parser.parse_args()
    if args.command == "run":
        calibrate(args, run)
    else:
        report(args)


if __name__ == "__main__":
    main()
