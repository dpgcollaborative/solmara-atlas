"""Fit the national single-year counts to known household sizes.

The allocation describes co-residence on one date. Age gaps are simulation
assumptions, with no inference about parents, partners, carers or headship.
The last age class, 100, includes everyone aged 100 or more.
"""

from math import isfinite
from random import Random


def _minor_counts(rows, total, rng):
    """Systematically round weighted shares, capping at the available places."""
    free = [size - 1 for _, size, _ in rows]
    if total > sum(free):
        raise ValueError("Too few adults for one adult per household")
    # Prefer at most two thirds minors, rounded to whole people.
    # Relax that preference for small examples with a fixed, larger cohort.
    capacity = [min(size - 1, (2 * size + 1) // 3) for _, size, _ in rows]
    if total > sum(capacity):
        capacity = free
    # Give a two-person home a smaller chance of including a child. Larger
    # homes more often have two adults. Vary propensity within each zone.
    weights = [
        max(0, 20 * (n - 1) + 7) * rate * (1 + int(1000 * rng.random()))
        for n, (_, _, rate) in zip(free, rows)
    ]
    counts = [0] * len(rows)
    while total:
        mass = sum(weights)
        # Freeze saturated homes before the final draw, redistributing their
        # excess across the rest. Integer arithmetic preserves the exact total.
        saturated = [
            i for i, w in enumerate(weights) if w and w * total >= capacity[i] * mass
        ]
        if not saturated:
            remainder = rng.randrange(mass)
            for i, weight in enumerate(weights):
                if weight:
                    counts[i], remainder = divmod(weight * total + remainder, mass)
            break
        for i in saturated:
            weights[i] = 0
            counts[i] = capacity[i]
            total -= capacity[i]
    return counts


def _deck(counts, start, stop, rng):
    ages = [a for a in range(start, stop) for _ in range(counts[a])]
    rng.shuffle(ages)
    return ages


def _children(counts, rows, rng):
    """Draw larger groups first while a wide range of ages is available."""
    deck = _deck(counts, 0, 18, rng)
    sizes = _minor_counts(rows, len(deck), rng)
    result = [[] for _ in rows]
    for i in sorted(range(len(rows)), key=sizes.__getitem__, reverse=True):
        ages = result[i]
        young = 0
        infants = 0
        for _ in range(sizes[i]):
            # Prefer a nearby, distinct age. Preserve possible same-age
            # co-residents. Sampling consumes only actual remaining ages.
            if ages:
                for _ in range(8):
                    age = deck[-1]
                    if (
                        age not in ages
                        and abs(age - ages[-1]) <= 7
                        and (age >= 5 or young < 3)
                    ):
                        break
                    slot = int(rng.random() * len(deck))
                    deck[-1], deck[slot] = deck[slot], age
                # Avoid concentrating infants and preschoolers where another
                # age remains available. Leave unusually young toy cohorts intact.
                if (deck[-1] == 0 and infants >= 2) or (deck[-1] < 5 and young >= 3):
                    for slot, age in enumerate(deck):
                        if age >= 5:
                            deck[-1], deck[slot] = age, deck[-1]
                            break
            infants += deck[-1] == 0
            young += deck[-1] < 5
            ages.append(deck.pop())
    return result


def _take_adult(counts, preferred, minimum):
    """Take a compatible age nearest to a proposed age, using each slot once."""
    for distance in range(101):
        for age in (preferred + distance, preferred - distance):
            if minimum <= age <= 100 and counts[age]:
                counts[age] -= 1
                return age
    raise ValueError("No compatible adult for a household with children")


def _small_home_weight(age):
    """Relative preference for small homes. The knots are scenario choices."""
    knots = ((18, 1), (25, 7), (45, 8), (55, 12), (65, 36), (80, 65), (100, 25))
    for (a, x), (b, y) in zip(knots, knots[1:]):
        if age <= b:
            return x + (age - a) * (y - x) / (b - a)


def _adults(counts, rows, groups, rng):
    # A small cohort can contain too few older adults for the sampled groups.
    # In that case placing the oldest children together in the largest homes
    # minimises the number of adults needed above every age threshold.
    if sum(counts[33:]) < sum(map(bool, groups)):
        oldest_ages = [max(g) for g in groups if g]
        for age in range(17, 2, -1):
            if sum(a >= age for a in oldest_ages) > sum(counts[age + 16 :]):
                children = sorted(a for g in groups for a in g)
                for i in sorted(range(len(rows)), key=lambda i: -rows[i][1]):
                    n = min(len(children), rows[i][1] - 1)
                    groups[i] = [children.pop() for _ in range(n)]
                break

    families = sorted((g for g in groups if g), key=max, reverse=True)
    singles = [g for (_, size, _), g in zip(rows, groups) if size == 1]
    # Reserve one-person homes before sampling adults for larger homes. In a
    # sparse age profile, leave all scarce compatible adults for minors first.
    adult_ages = range(18, 101)
    weights = [counts[a] * _small_home_weight(a) for a in adult_ages]
    if singles and sum(counts[33:]) >= len(families) + len(singles):
        for group, target in zip(
            singles, rng.choices(adult_ages, weights, k=len(singles))
        ):
            group.append(_take_adult(counts, target, 18))

    # The oldest minors have the fewest compatible ages. Reserve one adult
    # first in those homes. A wide span of child ages reduces the target gap.
    for ages in families:
        oldest = max(ages)
        youngest = min(ages)
        minimum = max(18, oldest + 16)
        if rng.random() < 0.035:
            # Allow a skipped generation, as in the two-person home on Pyr.
            target = youngest + 45 + int(16 * rng.random())
        else:
            gap = 17 + int(26 * rng.random())
            target = max(minimum, oldest + gap - (oldest - youngest) // 4)
        ages.append(_take_adult(counts, target, minimum))

    # Some two-adult homes draw from the same age preference as singles.
    # A nearby second age implies no relationship in either type of home.
    pairs = [
        g
        for (_, size, _), g in zip(rows, groups)
        if size == 2 and not g and rng.random() < 0.30
    ]
    if pairs:
        for group, target in zip(pairs, rng.choices(adult_ages, weights, k=len(pairs))):
            group.append(_take_adult(counts, target, 18))
    for (_, size, _), ages in zip(rows, groups):
        if ages and len(ages) < size and (size == 2 or rng.random() < 0.55):
            # Draw within the valid interval. Clamping after the draw would
            # place all proposals below adulthood in the single age 18.
            low, high = max(18, ages[-1] - 11), min(100, ages[-1] + 11)
            target = low + int((high - low + 1) * rng.random())
            ages.append(_take_adult(counts, target, 18))
    deck = _deck(counts, 18, 101, rng)
    for (_, size, _), ages in zip(rows, groups):
        while len(ages) < size:
            ages.append(deck.pop())
        rng.shuffle(ages)


def allocate(homes, named, controls, seed) -> dict[str, list[int]]:
    """Return one age per resident, preserving authored households in ID order.

    homes contains (household ID, place ID, zone, size). All modelled slots
    use the same national age pool. Zone birth rates influence the chance
    of children at home, without treating annual births as children present.
    """
    counts = list(controls["age_targets"])
    if len(counts) != 101 or any(type(n) is not int or n < 0 for n in counts):
        raise ValueError("Expected 101 non-negative integer age counts")
    rates = {}
    for zone, data in controls["zones"].items():
        rate = data.get("births_per_1000")
        if type(rate) not in (int, float) or not isfinite(rate) or rate <= 0:
            raise ValueError(f"Expected a positive birth rate for {zone}")
        rates[zone] = max(1, round(1000 * rate))
    if type(seed) not in (str, int):
        raise ValueError("Set a string or integer seed")
    rng = Random(seed)
    result = {}
    rows = []
    seen = set()
    for key, _, zone, size in sorted(homes):
        if key in seen:
            raise ValueError(f"duplicate household {key}")
        seen.add(key)
        if type(size) is not int or size < 1:
            raise ValueError(f"Invalid household size for {key}")
        if zone not in rates:
            raise ValueError(f"Unknown zone {zone}")
        if key not in named:
            rows.append((key, size, rates[zone]))
            continue
        ages = list(named[key])
        if len(ages) != size:
            raise ValueError(f"Named household size mismatch for {key}")
        for age in ages:
            if type(age) is not int or not 0 <= age <= 100 or not counts[age]:
                raise ValueError(f"Named age outside target for {key}")
            counts[age] -= 1
        oldest_child = max((a for a in ages if a < 18), default=0)
        if max(ages) < max(18, oldest_child + 16):
            raise ValueError(f"No compatible adult in named household {key}")
        result[key] = ages
    if len(result) != len(named):
        raise ValueError("Named people in unknown households")
    if sum(counts) != sum(size for _, size, _ in rows):
        raise ValueError("Age total differs from household capacity")
    rng.shuffle(rows)
    groups = _children(counts, rows, rng)
    _adults(counts, rows, groups, rng)
    result.update((row[0], ages) for row, ages in zip(rows, groups))
    return result
