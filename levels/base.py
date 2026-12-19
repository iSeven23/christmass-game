import pygame
from dataclasses import dataclass, field

from entities import Enemy, MovingPlatform


@dataclass
class LevelData:
    name: str
    world_width: int
    start: tuple
    platforms: list
    coin_positions: list
    enemy_positions: list
    goal: pygame.Rect
    moving_platforms: list = field(default_factory=list)


def scale_enemy_speed(level_number):
    return 1.5 * (1 + (level_number - 1) * 0.05)


def build_level(level_number, data):
    difficulty = scale_enemy_speed(level_number)
    platforms = [pygame.Rect(*platform) for platform in data.platforms]
    for platform_index, left_bound, right_bound, speed in data.moving_platforms:
        platform = platforms[platform_index]
        platforms[platform_index] = MovingPlatform(
            platform.x,
            platform.y,
            platform.width,
            platform.height,
            left_bound,
            right_bound,
            speed,
        )
    coins = [pygame.Rect(x, y, 28, 28) for x, y in data.coin_positions]
    enemies = []
    for x, y, left, right in data.enemy_positions:
        enemy_rect = pygame.Rect(x, y, 38, 32)
        platform = next(
            (
                platform
                for platform in platforms
                if platform.left <= enemy_rect.centerx <= platform.right
                and abs(platform.top - enemy_rect.bottom) <= 2
            ),
            None,
        )
        enemies.append(
            Enemy(
                x,
                y,
                left,
                right,
                difficulty,
                platform=platform,
                idle_pauses=(level_number == 5),
            )
        )
    goal = pygame.Rect(*data.goal)
    return platforms, coins, enemies, data.world_width, goal
