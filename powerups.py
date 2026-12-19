import math
import random
import time
from dataclasses import dataclass, field

import pygame


@dataclass
class PowerupState:
    visible: list = field(default_factory=list)
    giant_until: float = 0.0
    star_until: float = 0.0
    mini_until: float = 0.0
    next_spawn: float = 0.0

    def reset(self, now=None):
        if now is None:
            now = time.perf_counter()
        self.visible.clear()
        self.giant_until = 0.0
        self.star_until = 0.0
        self.mini_until = 0.0
        self.next_spawn = now + 15.0

    def pause(self, pause_duration):
        if self.giant_until:
            self.giant_until += pause_duration
        if self.star_until:
            self.star_until += pause_duration
        if self.mini_until:
            self.mini_until += pause_duration
        self.next_spawn += pause_duration

    def activate(self, player, kind, now=None):
        if now is None:
            now = time.perf_counter()
        player.deactivate_giant()
        player.deactivate_mini()
        player.super_star_until = 0.0
        player.mini_until = 0.0
        self.giant_until = 0.0
        self.star_until = 0.0
        self.mini_until = 0.0

        if kind == "giant":
            player.activate_giant()
            self.giant_until = now + 3.0
        elif kind == "star":
            player.activate_super_star(now + 3.0)
            self.star_until = now + 3.0
        elif kind == "mini":
            player.activate_mini()
            player.mini_until = now + 3.0
            self.mini_until = now + 3.0

    def update(self, player, platforms, player_view, world_width, screen_width,
               screen_height, now=None):
        if now is None:
            now = time.perf_counter()
        if self.giant_until and now >= self.giant_until:
            player.deactivate_giant()
            self.giant_until = 0.0
        if self.star_until and now >= self.star_until:
            player.super_star_until = 0.0
            self.star_until = 0.0
        if self.mini_until and now >= self.mini_until:
            player.deactivate_mini()
            player.mini_until = 0.0
            self.mini_until = 0.0
        if not self.visible and now >= self.next_spawn:
            spawn_random_powerup(
                self,
                player,
                platforms,
                player_view,
                world_width,
                screen_width,
                screen_height,
            )
            self.next_spawn = now + 45.0

    def is_giant_active(self, now=None):
        if now is None:
            now = time.perf_counter()
        return now < self.giant_until

    def is_star_active(self, now=None):
        if now is None:
            now = time.perf_counter()
        return now < self.star_until


class Powerup(pygame.Rect):
    def __init__(self, x, y, kind):
        super().__init__(x, y, 30, 30)
        self.kind = kind


def spawn_random_powerup(state, player, platforms, player_view, world_width,
                         screen_width, screen_height):
    if state.visible:
        return
    camera_x = max(
        0,
        min(player_view, world_width - screen_width),
    )
    visible_platforms = [
        platform
        for platform in platforms
        if platform.right >= camera_x
        and platform.left <= camera_x + screen_width
        and 100 <= platform.top <= screen_height - 40
    ]
    if not visible_platforms:
        visible_platforms = platforms
    platform = random.choice(visible_platforms)
    min_x = max(camera_x + 60, platform.left + 10)
    max_x = min(camera_x + screen_width - 60, platform.right - 40)
    if max_x < min_x:
        min_x = max(camera_x + 30, platform.left)
        max_x = min(camera_x + screen_width - 30, platform.right - 30)
    x = random.randint(int(min_x), max(int(max_x), int(min_x)))
    kind = random.choice(("giant", "star", "mini"))
    state.visible.append(Powerup(x, platform.top - 34, kind))


def draw_powerup(surface, powerup, camera_x, tick, white):
    x = powerup.centerx - camera_x
    y = powerup.centery + math.sin(tick * 0.12 + powerup.x) * 3
    if powerup.kind == "giant":
        color = (255, 110, 180)
        inner = (255, 210, 235)
    elif powerup.kind == "star":
        color = (255, 205, 55)
        inner = (255, 248, 180)
    else:
        color = (110, 190, 255)
        inner = (210, 235, 255)
    pygame.draw.circle(surface, color, (int(x), int(y)), 17)
    pygame.draw.circle(surface, inner, (int(x - 5), int(y - 5)), 6)
    if powerup.kind == "giant":
        pygame.draw.rect(surface, white, (int(x - 8), int(y - 2), 16, 5), border_radius=2)
    elif powerup.kind == "star":
        pygame.draw.polygon(
            surface,
            white,
            [(int(x), int(y - 9)), (int(x + 3), int(y - 3)),
             (int(x + 9), int(y)), (int(x + 3), int(y + 3)),
             (int(x), int(y + 9)), (int(x - 3), int(y + 3)),
             (int(x - 9), int(y)), (int(x - 3), int(y - 3))],
        )
    else:
        pygame.draw.rect(surface, white, (int(x - 7), int(y - 8), 14, 16), border_radius=5)
