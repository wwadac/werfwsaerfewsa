"""Server-side draw. Call within the transaction that charges for the spin."""
import secrets

# Original draw order also breaks ties when sorting the guarantee ladder.
PRIZES = (
    ("osetia", 130, 6.4985), ("ingushetia", 180, 3),
    ("dagestan", 199, 2.25), ("russia", 199, 1.875),
    ("chechnya", 250, 1), ("ttgirls", 599, .001),
    ("caucasus", 350, .375), ("all", 799, .0005),
)
LADDER = sorted(PRIZES, key=lambda prize: prize[1])
TOTAL = sum(weight for _, _, weight in PRIZES)


def next_stage(completed):
    return next((p for p in LADDER if p[0] not in completed), None)


def threshold(cost):
    return (cost * 90 + 99) // 100


def credit_progress(progress, completed, amount):
    stage = next_stage(completed)
    return min(threshold(stage[1]), progress + amount) if stage else 0


def draw(progress, completed, repeat):
    stage = next_stage(completed)
    guaranteed = stage and progress >= threshold(stage[1])
    winner = None
    if guaranteed:
        winner = stage
        completed = [*completed, stage[0]]
        progress = 0
    else:
        roll = secrets.SystemRandom().random() * 100
        boosted = next((p for p in PRIZES if p[0] == repeat), None)
        for prize in PRIZES:
            weight = prize[2]
            if boosted:
                weight = weight + 1 if boosted == prize else weight * (1 - 1 / (TOTAL - boosted[2]))
            roll -= weight
            if roll < 0:
                winner = prize
                break
    if winner and winner[1] <= 199:
        repeat = winner[0]
    return (winner[0] if winner else None), progress, completed, repeat
