import random
import time

import pygame
from pathlib import Path

from config import DARK_GREEN, GRAVITY, GREEN, WHITE


class Player:
    _frame_cache = None

    def __init__(self, x, y):
        self.start_x = x
        self.start_y = y
        self.width = 28
        self.height = 36
        self.animation_tick = 0
        if Player._frame_cache is None:
            Player._frame_cache = self.load_sprite_frames()
        self.frames = Player._frame_cache
        self.reset()

    def reset(self):
        self.rect = pygame.Rect(self.start_x, self.start_y, self.width, self.height)
        self.vx = 0
        self.vy = 0
        self.on_ground = False
        self.facing = 1
        self.animation_tick = 0

    def get_hitbox(self):
        return pygame.Rect(
            self.rect.x + 3,
            self.rect.y + 2,
            self.width - 6,
            self.height - 4,
        )

    def load_sprite_frames(self):
        sprite_path = Path(__file__).resolve().parent / "sprite" / "sprite.png"
        sheet = pygame.image.load(sprite_path).convert_alpha()
        idle = self.split_explicit_frames(
            sheet,
            [(83, 55, 115, 193), (297, 76, 112, 172), (511, 76, 111, 172), (723, 76, 112, 172)],
        )
        walk = self.split_explicit_frames(
            sheet,
            [(51, 278, 174, 211), (283, 317, 145, 172), (496, 317, 134, 172),
             (724, 317, 107, 172), (917, 317, 149, 171), (1128, 317, 145, 172)],
        )
        jump = self.split_explicit_frames(
            sheet,
            [(70, 521, 136, 201), (281, 539, 153, 181), (487, 526, 163, 175), (709, 559, 131, 163)],
        )
        return {"idle": idle, "walk": walk, "jump": jump}

    def split_explicit_frames(self, sheet, rectangles):
        frames = []
        for x, y, width, height in rectangles:
            frame = sheet.subsurface(pygame.Rect(x, y, width, height)).copy()
            frame = self.keep_largest_alpha_shape(frame)
            frame = pygame.transform.smoothscale(frame, (self.width, self.height))
            frames.append(frame)
        return frames

    def keep_largest_alpha_shape(self, frame):
        width, height = frame.get_size()
        visited = set()
        components = []

        for y in range(height):
            for x in range(width):
                if (x, y) in visited:
                    continue
                if frame.get_at((x, y)).a < 32:
                    visited.add((x, y))
                    continue

                stack = [(x, y)]
                component = []
                visited.add((x, y))
                while stack:
                    px, py = stack.pop()
                    component.append((px, py))
                    for neighbor_x in range(max(0, px - 1), min(width, px + 2)):
                        for neighbor_y in range(max(0, py - 1), min(height, py + 2)):
                            neighbor = (neighbor_x, neighbor_y)
                            if neighbor in visited:
                                continue
                            visited.add(neighbor)
                            if frame.get_at(neighbor).a >= 32:
                                stack.append(neighbor)
                components.append(component)

        if not components:
            return frame

        largest = max(components, key=len)
        largest_set = set(largest)
        cleaned = frame.copy()
        for y in range(height):
            for x in range(width):
                if (x, y) not in largest_set:
                    cleaned.set_at((x, y), (0, 0, 0, 0))
        return cleaned

    def get_frame(self):
        if not self.on_ground:
            state = "jump"
            frame_index = min(len(self.frames[state]) - 1, self.animation_tick // 6)
            frame_index %= len(self.frames[state])
        elif abs(self.vx) > 0.5:
            state = "walk"
            frame_index = (self.animation_tick // 7) % len(self.frames[state])
        else:
            state = "idle"
            frame_index = (self.animation_tick // 12) % len(self.frames[state])
        return self.frames[state][frame_index]

    def update(self, platforms, dt):
        self.animation_tick += 1
        keys = pygame.key.get_pressed()
        move = (keys[pygame.K_RIGHT] or keys[pygame.K_d]) - (
            keys[pygame.K_LEFT] or keys[pygame.K_a]
        )

        target_vx = move * 5.0
        acceleration = 0.55 if self.on_ground else 0.32
        self.vx += (target_vx - self.vx) * acceleration
        if move:
            self.facing = move

        self.vy = min(self.vy + GRAVITY * dt, 14)

        hitbox = self.get_hitbox()
        hitbox.x += round(self.vx * dt)
        for platform in platforms:
            if hitbox.colliderect(platform):
                if self.vx > 0:
                    hitbox.right = platform.left
                elif self.vx < 0:
                    hitbox.left = platform.right
                self.vx = 0
        self.rect.x = hitbox.x - 3

        hitbox = self.get_hitbox()
        hitbox.y += round(self.vy * dt)
        self.on_ground = False
        for platform in platforms:
            if hitbox.colliderect(platform):
                if self.vy > 0:
                    hitbox.bottom = platform.top
                    self.vy = 0
                    self.on_ground = True
                elif self.vy < 0:
                    hitbox.top = platform.bottom
                    self.vy = 0
        self.rect.y = hitbox.y - 2

    def jump(self):
        if self.on_ground:
            self.vy = -12.5
            self.on_ground = False

    def draw(self, surface, camera_x):
        x = self.rect.x - camera_x
        y = self.rect.y
        frame = self.get_frame()
        if self.facing < 0:
            frame = pygame.transform.flip(frame, True, False)
        surface.blit(
            frame,
            (
                x + (self.width - frame.get_width()) // 2,
                y + (self.height - frame.get_height()) // 2,
            ),
        )


class Enemy:
    _frame_cache = None
    _flipped_cache = None
    _flipped_idle_cache = None

    def __init__(self, x, y, left, right, speed=1.5, platform=None, idle_pauses=False):
        self.rect = pygame.Rect(x, y, 38, 32)
        self.left = left
        self.right = right
        self.speed = speed
        self.platform = platform
        self.animation_tick = 0
        self.idle_pauses = idle_pauses
        self.is_idle = False
        self.is_warning = False
        self.is_squashed = False
        self.squashed_at = 0.0
        self.last_idle_time = time.perf_counter()
        self.next_idle_delay = random.uniform(5.0, 8.0)
        self.idle_started_at = 0.0
        if Enemy._frame_cache is None:
            Enemy._frame_cache = self.load_sprite_frames()
        self.frames = Enemy._frame_cache

    def get_hitbox(self):
        if self.is_squashed:
            return pygame.Rect(
                self.rect.x + 4,
                self.rect.bottom - 8,
                self.rect.width - 8,
                8,
            )
        return pygame.Rect(
            self.rect.x + 4,
            self.rect.y + 5,
            self.rect.width - 8,
            self.rect.height - 7,
        )

    def stomp(self):
        if self.is_squashed:
            return
        self.is_squashed = True
        self.is_idle = False
        self.is_warning = False
        self.squashed_at = time.perf_counter()
        if self.idle_pauses:
            self.last_idle_time = time.perf_counter()
            self.next_idle_delay = random.uniform(5.0, 8.0)

    def get_movement_bounds(self):
        if self.platform is None:
            return self.left, self.right
        margin = 2
        return (
            self.platform.left + margin,
            self.platform.right - self.rect.width - margin,
        )

    def pause_timer(self, now):
        self._pause_started_at = now

    def resume_timer(self, pause_duration):
        if hasattr(self, "_pause_started_at"):
            del self._pause_started_at
        self.squashed_at += pause_duration
        self.last_idle_time += pause_duration
        self.idle_started_at += pause_duration

    def load_sprite_frames(self):
        sprite_path = Path(__file__).resolve().parent / "sprite" / "sprite_goblin.png"
        sheet = pygame.image.load(sprite_path).convert_alpha()
        idle = self.split_explicit_frames(
            sheet,
            [(83, 55, 115, 193), (297, 76, 112, 172), (511, 76, 111, 172), (723, 76, 112, 172)],
        )
        walk = self.split_explicit_frames(
            sheet,
            [(51, 278, 174, 211), (283, 317, 145, 172), (496, 317, 134, 172),
             (724, 317, 107, 172), (917, 317, 149, 171), (1128, 317, 145, 172)],
        )
        jump = self.split_explicit_frames(
            sheet,
            [(70, 521, 136, 201), (281, 539, 153, 181), (487, 526, 163, 175), (709, 559, 131, 163)],
        )
        return {"idle": idle, "walk": walk, "jump": jump}

    def split_explicit_frames(self, sheet, rectangles):
        frames = []
        for x, y, width, height in rectangles:
            frame = sheet.subsurface(pygame.Rect(x, y, width, height)).copy()
            frame = self.keep_largest_alpha_shape(frame)
            frame = pygame.transform.smoothscale(frame, (self.rect.width, self.rect.height))
            frames.append(frame)
        return frames

    def keep_largest_alpha_shape(self, frame):
        width, height = frame.get_size()
        visited = set()
        components = []

        for y in range(height):
            for x in range(width):
                if (x, y) in visited:
                    continue
                if frame.get_at((x, y)).a < 32:
                    visited.add((x, y))
                    continue

                stack = [(x, y)]
                component = []
                visited.add((x, y))
                while stack:
                    px, py = stack.pop()
                    component.append((px, py))
                    for neighbor_x in range(max(0, px - 1), min(width, px + 2)):
                        for neighbor_y in range(max(0, py - 1), min(height, py + 2)):
                            neighbor = (neighbor_x, neighbor_y)
                            if neighbor in visited:
                                continue
                            visited.add(neighbor)
                            if frame.get_at(neighbor).a >= 32:
                                stack.append(neighbor)
                components.append(component)

        if not components:
            return frame

        largest = set(max(components, key=len))
        cleaned = frame.copy()
        for y in range(height):
            for x in range(width):
                if (x, y) not in largest:
                    cleaned.set_at((x, y), (0, 0, 0, 0))
        return cleaned

    def update(self, dt=1.0):
        self.animation_tick += 1
        now = time.perf_counter()

        if self.is_squashed:
            if now - self.squashed_at >= 3.5:
                self.is_squashed = False
                if self.idle_pauses:
                    self.last_idle_time = now
                    self.next_idle_delay = random.uniform(5.0, 8.0)
            return

        if self.idle_pauses:
            if self.is_idle:
                if now - self.idle_started_at >= 1.0:
                    self.is_idle = False
                    self.is_warning = False
                    self.last_idle_time = now
                    self.next_idle_delay = random.uniform(5.0, 8.0)
            else:
                elapsed_since_idle = now - self.last_idle_time
                if elapsed_since_idle >= self.next_idle_delay:
                    self.is_idle = True
                    self.is_warning = False
                    self.idle_started_at = now
                elif elapsed_since_idle >= self.next_idle_delay - 1.5:
                    self.is_warning = True
                else:
                    self.is_warning = False

        if self.is_idle:
            return

        movement_left, movement_right = self.get_movement_bounds()
        if movement_right < movement_left:
            movement_right = movement_left
        if self.rect.right <= movement_left:
            self.rect.left = movement_left
            self.speed = abs(self.speed)
        elif self.rect.left >= movement_right + self.rect.width:
            self.rect.right = movement_right + self.rect.width
            self.speed = -abs(self.speed)

        self.rect.x += round(self.speed)
        if self.rect.left <= movement_left:
            self.rect.left = movement_left
            self.speed = abs(self.speed)
        elif self.rect.right >= movement_right + self.rect.width:
            self.rect.right = movement_right + self.rect.width
            self.speed = -abs(self.speed)

    def draw(self, surface, camera_x):
        x = self.rect.x - camera_x
        y = self.rect.y
        if self.is_squashed:
            frame = self.frames["idle"][0]
            if self.speed < 0:
                frame = pygame.transform.flip(frame, True, False)
            frame = pygame.transform.smoothscale(frame, (self.rect.width, 12))
            surface.blit(
                frame,
                (
                    x + (self.rect.width - frame.get_width()) // 2,
                    y + self.rect.height - frame.get_height(),
                ),
            )
        elif self.is_idle:
            frame = self.frames["idle"][
                (self.animation_tick // 12) % len(self.frames["idle"])
            ]
            if self.speed < 0:
                if Enemy._flipped_idle_cache is None:
                    Enemy._flipped_idle_cache = [
                        pygame.transform.flip(frame, True, False)
                        for frame in self.frames["idle"]
                    ]
                frame = Enemy._flipped_idle_cache[
                    (self.animation_tick // 12) % len(Enemy._flipped_idle_cache)
                ]
            surface.blit(frame, (x + (self.rect.width - frame.get_width()) // 2,
                                 y + (self.rect.height - frame.get_height()) // 2))
        else:
            frame = self.frames["walk"][
                (self.animation_tick // 7) % len(self.frames["walk"])
            ]
            if self.speed < 0:
                if Enemy._flipped_cache is None:
                    Enemy._flipped_cache = [
                        pygame.transform.flip(frame, True, False)
                        for frame in self.frames["walk"]
                    ]
                frame = Enemy._flipped_cache[
                    (self.animation_tick // 7) % len(Enemy._flipped_cache)
                ]
            surface.blit(frame, (x + (self.rect.width - frame.get_width()) // 2,
                                 y + (self.rect.height - frame.get_height()) // 2))

        if not self.is_squashed and (self.is_idle or self.is_warning):
            marker_visible = self.is_idle or (self.animation_tick // 4) % 2 == 0
            if marker_visible:
                marker_x = x + self.rect.width // 2
                marker_y = y - 18
                pygame.draw.circle(surface, (210, 45, 45), (marker_x, marker_y), 9)
                pygame.draw.circle(surface, (255, 205, 205), (marker_x, marker_y), 9, 2)
                pygame.draw.line(
                    surface,
                    (255, 255, 255),
                    (marker_x, marker_y - 5),
                    (marker_x, marker_y + 2),
                    3,
                )
                pygame.draw.circle(surface, (255, 255, 255), (marker_x, marker_y + 6), 2)
