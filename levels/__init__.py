from levels import level1, level2, level3, level4, level5
from levels.base import build_level


LEVELS = {
    1: level1.DATA,
    2: level2.DATA,
    3: level3.DATA,
    4: level4.DATA,
    5: level5.DATA,
}


def load_level(level_number):
    return LEVELS[level_number], build_level(level_number, LEVELS[level_number])
