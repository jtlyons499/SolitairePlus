"""Shared table geometry for Blind Man's Bluff."""

def opponent_centers(count):
    if not 1 <= count <= 5:
        return ()
    return tuple((round(683 + (i - (count - 1) / 2) * min(340, 920 / max(1, count - 1))), 184) for i in range(count))


def chip_centers(count):
    return ((800, 560), *((x + 55, y + 90) for x, y in opponent_centers(count)))
