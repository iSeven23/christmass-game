import math
import random
import json
import time
import os
import sys
import ctypes
from pathlib import Path

import pygame

from config import (
    FPS,
    GOLD,
    GREEN,
    HEIGHT,
    RED,
    SKY_BOTTOM,
    SKY_TOP,
    TITLE,
    WHITE,
    WIDTH,
)
from entities import MovingPlatform, Player
from levels import load_level
from powerups import PowerupState, draw_powerup
from audio import ChristmasAudio


if sys.platform == "win32":
    os.environ.setdefault("SDL_HINT_WINDOWS_DPI_AWARENESS", "permonitorv2")
    os.environ.setdefault("SDL_HINT_WINDOWS_DPI_SCALING", "0")
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except (AttributeError, OSError):
            pass

pygame.init()
try:
    pygame.mixer.init(frequency=22050, size=-16, channels=1)
    mixer_available = True
except pygame.error:
    mixer_available = False

christmas_audio = ChristmasAudio() if mixer_available else None
if christmas_audio is not None:
    christmas_audio.start()

RESOLUTIONS = [
    (960, 540),
    (1280, 720),
    (1600, 900),
    (1920, 1080),
]
settings_path = Path(__file__).resolve().parent / "settings.json"


def load_settings():
    if not settings_path.exists():
        return {"resolution": [960, 540]}
    try:
        with settings_path.open("r", encoding="utf-8") as settings_file:
            data = json.load(settings_file)
        if not isinstance(data, dict):
            return {"resolution": [960, 540]}
        resolution_value = data.get("resolution", [960, 540])
        if not isinstance(resolution_value, list) or len(resolution_value) != 2:
            return {"resolution": [960, 540]}
        if not all(isinstance(value, int) and not isinstance(value, bool) for value in resolution_value):
            return {"resolution": [960, 540]}
        resolution = tuple(resolution_value)
        if resolution not in RESOLUTIONS:
            resolution = (960, 540)
        return {"resolution": list(resolution)}
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return {"resolution": [960, 540]}


class _WinRect(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class _WinMonitorInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_ulong),
        ("rcMonitor", _WinRect),
        ("rcWork", _WinRect),
        ("dwFlags", ctypes.c_ulong),
    ]


def get_window_hwnd():
    if sys.platform != "win32":
        return None
    try:
        return pygame.display.get_wm_info().get("window")
    except pygame.error:
        return None


def get_monitor_rects(hwnd=None):
    if sys.platform != "win32":
        desktop_sizes = pygame.display.get_desktop_sizes()
        if desktop_sizes:
            width, height = desktop_sizes[0]
            rect = (0, 0, width, height)
            return rect, rect
        return None, None
    try:
        user32 = ctypes.windll.user32
        user32.MonitorFromWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        user32.MonitorFromWindow.restype = ctypes.c_void_p
        user32.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WinMonitorInfo)]
        user32.GetMonitorInfoW.restype = ctypes.c_int

        hmonitor = user32.MonitorFromWindow(hwnd, 2 if hwnd else 1)
        if hmonitor:
            info = _WinMonitorInfo()
            info.cbSize = ctypes.sizeof(_WinMonitorInfo)
            if user32.GetMonitorInfoW(hmonitor, ctypes.byref(info)):
                mon = (
                    info.rcMonitor.left,
                    info.rcMonitor.top,
                    info.rcMonitor.right,
                    info.rcMonitor.bottom,
                )
                work = (
                    info.rcWork.left,
                    info.rcWork.top,
                    info.rcWork.right,
                    info.rcWork.bottom,
                )
                return mon, work

        work_area = _WinRect()
        if user32.SystemParametersInfoW(48, 0, ctypes.byref(work_area), 0):
            work = (work_area.left, work_area.top, work_area.right, work_area.bottom)
            desktop_sizes = pygame.display.get_desktop_sizes()
            if desktop_sizes:
                mon = (0, 0, desktop_sizes[0][0], desktop_sizes[0][1])
            else:
                mon = work
            return mon, work
    except (AttributeError, OSError):
        pass
    return None, None


def center_window(borderless=False):
    if sys.platform != "win32":
        return
    try:
        hwnd = get_window_hwnd()
        if not hwnd:
            return
        mon_rect, work_rect = get_monitor_rects(hwnd)
        if mon_rect is None or work_rect is None:
            return

        user32 = ctypes.windll.user32
        user32.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WinRect)]
        user32.GetWindowRect.restype = ctypes.c_int
        user32.SetWindowPos.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint,
        ]
        user32.SetWindowPos.restype = ctypes.c_int

        win_rect = _WinRect()
        if not user32.GetWindowRect(hwnd, ctypes.byref(win_rect)):
            return
        outer_width = win_rect.right - win_rect.left
        outer_height = win_rect.bottom - win_rect.top

        bounds = mon_rect if borderless else work_rect
        area_left, area_top, area_right, area_bottom = bounds
        area_width = area_right - area_left
        area_height = area_bottom - area_top

        x = area_left + (area_width - outer_width) // 2
        y = area_top + (area_height - outer_height) // 2
        x = max(area_left, x)
        y = max(area_top, y)

        user32.SetWindowPos(hwnd, None, x, y, 0, 0, 0x0001 | 0x0004)
    except (AttributeError, OSError):
        pass


def apply_window_resolution(resolution):
    global window
    hwnd = get_window_hwnd()
    mon_rect, work_rect = get_monitor_rects(hwnd)

    borderless = False
    target_size = resolution
    if mon_rect is not None and work_rect is not None:
        mon_width = mon_rect[2] - mon_rect[0]
        mon_height = mon_rect[3] - mon_rect[1]
        work_width = work_rect[2] - work_rect[0]
        work_height = work_rect[3] - work_rect[1]
        if resolution[0] >= work_width or resolution[1] >= work_height:
            borderless = True
            target_size = (min(resolution[0], mon_width), min(resolution[1], mon_height))

    flags = pygame.NOFRAME if borderless else pygame.RESIZABLE
    window = pygame.display.set_mode(target_size, flags)
    pygame.display.set_caption(TITLE)
    pygame.event.pump()
    center_window(borderless=borderless)
    return window


def get_viewport(window_width, window_height):
    if window_width <= 0 or window_height <= 0:
        return None
    scale = min(window_width / WIDTH, window_height / HEIGHT)
    rendered_width = max(1, round(WIDTH * scale))
    rendered_height = max(1, round(HEIGHT * scale))
    offset_x = (window_width - rendered_width) // 2
    offset_y = (window_height - rendered_height) // 2
    int_scale = round(scale)
    exact_integer_scale = (
        int_scale >= 1
        and rendered_width == WIDTH * int_scale
        and rendered_height == HEIGHT * int_scale
    )
    return rendered_width, rendered_height, offset_x, offset_y, exact_integer_scale


settings = load_settings()
window_size = tuple(settings["resolution"])

screen = pygame.Surface((WIDTH, HEIGHT))
window = apply_window_resolution(window_size)
clock = pygame.time.Clock()


def present_screen():
    window_width, window_height = window.get_size()
    viewport = get_viewport(window_width, window_height)
    if viewport is None:
        return
    rendered_width, rendered_height, offset_x, offset_y, exact_integer_scale = viewport

    if rendered_width == WIDTH and rendered_height == HEIGHT:
        scaled = screen
    elif exact_integer_scale:
        scaled = pygame.transform.scale(
            screen,
            (rendered_width, rendered_height),
        )
    else:
        scaled = pygame.transform.smoothscale(
            screen,
            (rendered_width, rendered_height),
        )
    window.fill((0, 0, 0))
    window.blit(scaled, (offset_x, offset_y))
    pygame.display.flip()
font = pygame.font.SysFont("arial", 26, bold=True)
small_font = pygame.font.SysFont("arial", 18, bold=True)
sky_background = pygame.Surface((WIDTH, HEIGHT))

for y in range(HEIGHT):
    amount = y / HEIGHT
    color = (
        int(SKY_TOP[0] * (1 - amount) + SKY_BOTTOM[0] * amount),
        int(SKY_TOP[1] * (1 - amount) + SKY_BOTTOM[1] * amount),
        int(SKY_TOP[2] * (1 - amount) + SKY_BOTTOM[2] * amount),
    )
    pygame.draw.line(sky_background, color, (0, y), (WIDTH, y))


def draw_sky(camera_x):
    screen.blit(sky_background, (0, 0))

    for index in range(18):
        x = (index * 137 - camera_x * 0.18) % (WIDTH + 180) - 90
        y = 90 + (index * 53) % 290
        pygame.draw.circle(screen, WHITE, (int(x), y), 2 + index % 3)


def draw_platform(rect, camera_x):
    x = rect.x - camera_x
    pygame.draw.rect(screen, GREEN, (x, rect.y, rect.width, rect.height), border_radius=5)
    pygame.draw.rect(screen, WHITE, (x, rect.y, rect.width, 11), border_radius=5)

    for offset in range(10, rect.width, 38):
        tip_x = x + offset
        pygame.draw.polygon(
            screen,
            WHITE,
            [(tip_x - 7, rect.y + 8), (tip_x, rect.y + 24), (tip_x + 7, rect.y + 8)],
        )


def draw_coin(rect, camera_x, tick):
    x = rect.centerx - camera_x
    y = rect.centery + math.sin(tick * 0.08 + rect.x) * 4
    pygame.draw.circle(screen, GOLD, (int(x), int(y)), 14)
    pygame.draw.circle(screen, (255, 232, 135), (int(x - 3), int(y - 3)), 5)
    pygame.draw.polygon(
        screen,
        (175, 130, 20),
        [
            (int(x), int(y - 8)),
            (int(x + 7), int(y)),
            (int(x), int(y + 8)),
            (int(x - 7), int(y)),
        ],
    )




def spawn_snow():
    return [
        (
            random.randint(0, WIDTH),
            random.randint(0, HEIGHT),
            random.randint(1, 3),
            random.randint(1, 3),
        )
        for _ in range(55)
    ]


level_cache = {}


def load_cached_level(level_number):
    return load_level(level_number)


def show_loading_screen(level_number):
    loading_font = pygame.font.SysFont("arial", 34, bold=True)
    sub_font = pygame.font.SysFont("arial", 20)
    loading_started = time.perf_counter()

    while time.perf_counter() - loading_started < 0.55:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                raise SystemExit

        elapsed = time.perf_counter() - loading_started
        progress = min(elapsed / 0.55, 1.0)
        screen.fill((25, 55, 95))
        title = loading_font.render(
            f"Caricamento livello {level_number}",
            True,
            WHITE,
        )
        screen.blit(title, (WIDTH // 2 - title.get_width() // 2, HEIGHT // 2 - 40))

        bar_x = WIDTH // 2 - 180
        bar_y = HEIGHT // 2 + 15
        pygame.draw.rect(screen, (190, 215, 235), (bar_x, bar_y, 360, 18), border_radius=9)
        pygame.draw.rect(screen, GOLD, (bar_x, bar_y, int(360 * progress), 18), border_radius=9)
        screen.blit(sub_font.render("Preparazione mondo...", True, WHITE),
                    (WIDTH // 2 - 75, bar_y + 32))
        present_screen()
        clock.tick(60)


snow = spawn_snow()
dev_mode = False
dev_combo_pressed = False
current_level = 1
show_loading_screen(current_level)
level_data, level_objects = load_cached_level(current_level)
platforms, coins, enemies, world_width, goal = level_objects
player = Player(*level_data.start)
collected = 0
deaths = 0
level_deaths = 0
tick = 0
won = False
level_completed = False
level_start_time = time.perf_counter()
level_elapsed = 0.0
completed_elapsed = 0.0
completed_new_best = False
death_screen = False
death_started_at = 0.0
death_level_percent = 0
stomp_cooldown = 10.0
stomp_ready_at = time.perf_counter()
powerup_state = PowerupState()
powerup_state.reset()

stats_path = Path(__file__).resolve().parent / "best_times.json"


def load_best_times():
    if not stats_path.exists():
        return {}
    try:
        with stats_path.open("r", encoding="utf-8") as stats_file:
            data = json.load(stats_file)
        if not isinstance(data, dict):
            return {}
        bests = {}
        for level, seconds in data.items():
            try:
                value = float(seconds)
            except (TypeError, ValueError):
                continue
            if math.isfinite(value) and value >= 0:
                bests[str(level)] = value
        return bests
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return {}


best_times = load_best_times()


def save_best_times():
    try:
        with stats_path.open("w", encoding="utf-8") as stats_file:
            json.dump(best_times, stats_file, indent=2)
    except OSError:
        pass


def format_time(seconds):
    minutes = int(seconds // 60)
    remaining = seconds - minutes * 60
    return f"{minutes:02d}:{remaining:05.2f}"


paused = False
menu_mode = "main"
menu_selected = 0
pause_started_at = 0.0


def set_pause_state(next_paused):
    global paused, pause_started_at
    global level_start_time, stomp_ready_at, death_started_at

    if next_paused == paused:
        return

    now = time.perf_counter()
    if next_paused:
        paused = True
        pause_started_at = now
        if christmas_audio is not None:
            christmas_audio.set_paused(True)
        for enemy in enemies:
            enemy.pause_timer(now)
    else:
        paused = False
        if christmas_audio is not None:
            christmas_audio.set_paused(False)
        pause_duration = now - pause_started_at
        level_start_time += pause_duration
        stomp_ready_at += pause_duration
        powerup_state.pause(pause_duration)
        if death_screen:
            death_started_at += pause_duration
        for enemy in enemies:
            enemy.resume_timer(pause_duration)


def save_settings():
    try:
        with settings_path.open("w", encoding="utf-8") as settings_file:
            json.dump(settings, settings_file, indent=2)
    except OSError:
        pass


def set_window_resolution(resolution):
    global window_size
    window_size = resolution
    settings["resolution"] = list(resolution)
    apply_window_resolution(resolution)
    save_settings()


def draw_pause_menu():
    overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    overlay.fill((15, 25, 45, 190))
    screen.blit(overlay, (0, 0))

    panel = pygame.Rect(WIDTH // 2 - 190, 125, 380, 290)
    pygame.draw.rect(screen, (28, 55, 92), panel, border_radius=16)
    pygame.draw.rect(screen, GOLD, panel, 3, border_radius=16)

    if menu_mode == "main":
        title = font.render("PAUSA", True, WHITE)
        screen.blit(title, (WIDTH // 2 - title.get_width() // 2, 155))
        labels = ["Riprendi", "Opzioni", "Esci"]
    else:
        title = font.render("OPZIONI", True, WHITE)
        screen.blit(title, (WIDTH // 2 - title.get_width() // 2, 155))
        labels = [
            f"{width} x {height}" + ("  <--" if (width, height) == window_size else "")
            for width, height in RESOLUTIONS
        ]
        labels.append("Indietro")

    for index, label in enumerate(labels):
        label_rect = pygame.Rect(WIDTH // 2 - 130, 205 + index * 38, 260, 34)
        color = (75, 125, 175) if index == menu_selected else (40, 82, 125)
        pygame.draw.rect(screen, color, label_rect, border_radius=8)
        text = small_font.render(label, True, WHITE)
        screen.blit(text, (label_rect.centerx - text.get_width() // 2,
                           label_rect.centery - text.get_height() // 2))


def start_death_screen():
    global death_screen, death_started_at, death_level_percent
    global deaths, level_deaths

    if death_screen or level_completed or won:
        return

    deaths += 1
    level_deaths += 1
    start_x = level_data.start[0]
    progress = (player.rect.centerx - start_x) / max(goal.centerx - start_x, 1)
    death_level_percent = max(0, min(100, round(progress * 100)))
    death_screen = True
    death_started_at = time.perf_counter()


def restart_level_after_death():
    global platforms, coins, enemies, world_width, goal
    global collected, level_elapsed, level_start_time, stomp_ready_at
    global death_screen, level_completed
    _, level_objects = load_cached_level(current_level)
    platforms, coins, enemies, world_width, goal = level_objects
    player.start_x, player.start_y = level_data.start
    player.reset()
    collected = 0
    level_elapsed = 0.0
    level_start_time = time.perf_counter()
    stomp_ready_at = time.perf_counter()
    player.deactivate_giant()
    player.deactivate_mini()
    player.super_star_until = 0.0
    player.mini_until = 0.0
    powerup_state.reset()
    death_screen = False
    level_completed = False


def stomp_ready():
    return time.perf_counter() >= stomp_ready_at


def start_stomp_cooldown():
    global stomp_ready_at
    stomp_ready_at = time.perf_counter() + stomp_cooldown


def get_stomp_remaining():
    return max(0.0, stomp_ready_at - time.perf_counter())


def load_current_level(level_number):
    global current_level, level_data, platforms, coins, enemies
    global world_width, goal, collected, level_deaths
    global level_start_time, level_elapsed, level_completed, stomp_ready_at, death_screen
    show_loading_screen(level_number)
    current_level = level_number
    level_data, level_objects = load_cached_level(level_number)
    platforms, coins, enemies, world_width, goal = level_objects
    player.start_x, player.start_y = level_data.start
    player.reset()
    collected = 0
    level_deaths = 0
    level_elapsed = 0.0
    level_start_time = time.perf_counter()
    level_completed = False
    death_screen = False
    stomp_ready_at = time.perf_counter()
    player.deactivate_giant()
    player.deactivate_mini()
    player.super_star_until = 0.0
    player.mini_until = 0.0
    powerup_state.reset()


def reset_game():
    global deaths, won, stomp_ready_at, death_screen, level_completed
    deaths = 0
    won = False
    death_screen = False
    level_completed = False
    load_current_level(1)


running = True
while running:
    dt = clock.tick(FPS) / (1000 / 60)
    dt = max(0.5, min(dt, 1.5))
    held_keys = pygame.key.get_pressed()
    dev_combo_active = (
        (held_keys[pygame.K_LSHIFT] or held_keys[pygame.K_RSHIFT])
        and held_keys[pygame.K_e]
        and held_keys[pygame.K_r]
    )
    if not dev_combo_active:
        dev_combo_pressed = False

    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            if christmas_audio is not None and christmas_audio.channel is not None:
                christmas_audio.channel.stop()
            running = False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and paused:
            window_width, window_height = window.get_size()
            viewport = get_viewport(window_width, window_height)
            if viewport is None:
                continue
            rendered_width, rendered_height, offset_x, offset_y, _ = viewport
            if not pygame.Rect(offset_x, offset_y, rendered_width, rendered_height).collidepoint(event.pos):
                continue
            mouse_x = round((event.pos[0] - offset_x) * WIDTH / rendered_width)
            mouse_y = round((event.pos[1] - offset_y) * HEIGHT / rendered_height)
            labels_count = 3 if menu_mode == "main" else 5
            for index in range(labels_count):
                label_rect = pygame.Rect(WIDTH // 2 - 130, 205 + index * 38, 260, 34)
                if label_rect.collidepoint(mouse_x, mouse_y):
                    menu_selected = index
                    if menu_mode == "main":
                        if index == 0:
                            set_pause_state(False)
                        elif index == 1:
                            menu_mode = "options"
                            menu_selected = next(
                                (resolution_index for resolution_index, resolution in enumerate(RESOLUTIONS)
                                 if resolution == window_size),
                                0,
                            )
                        else:
                            running = False
                    elif index < len(RESOLUTIONS):
                        set_window_resolution(RESOLUTIONS[index])
                    else:
                        menu_mode = "main"
                        menu_selected = 0
        if event.type == pygame.KEYDOWN:
            held_keys = pygame.key.get_pressed()
            dev_combo_active = (
                (held_keys[pygame.K_LSHIFT] or held_keys[pygame.K_RSHIFT])
                and held_keys[pygame.K_e]
                and held_keys[pygame.K_r]
            )
            if dev_combo_active and not dev_combo_pressed:
                dev_mode = not dev_mode
                dev_combo_pressed = True
            if dev_mode and event.key == pygame.K_F1:
                powerup_state.activate(player, "giant")
            elif dev_mode and event.key == pygame.K_F2:
                powerup_state.activate(player, "star")
            elif dev_mode and event.key == pygame.K_F3:
                powerup_state.activate(player, "mini")
            elif dev_mode and event.key == pygame.K_F5:
                player.fly_mode = not player.fly_mode
                player.vy = 0

            if event.key == pygame.K_ESCAPE:
                if menu_mode == "options" and paused:
                    menu_mode = "main"
                    menu_selected = 0
                else:
                    set_pause_state(not paused)
                    menu_mode = "main"
                    menu_selected = 0
            elif paused:
                menu_count = 3 if menu_mode == "main" else 5
                if event.key in (pygame.K_UP, pygame.K_w):
                    menu_selected = (menu_selected - 1) % menu_count
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    menu_selected = (menu_selected + 1) % menu_count
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    if menu_mode == "main":
                        if menu_selected == 0:
                            set_pause_state(False)
                        elif menu_selected == 1:
                            menu_mode = "options"
                            menu_selected = next(
                                (resolution_index for resolution_index, resolution in enumerate(RESOLUTIONS)
                                 if resolution == window_size),
                                0,
                            )
                        elif menu_selected == 2:
                            running = False
                    else:
                        if menu_selected < len(RESOLUTIONS):
                            set_window_resolution(RESOLUTIONS[menu_selected])
                        else:
                            menu_mode = "main"
                            menu_selected = 0
            elif (
                event.key in (pygame.K_SPACE, pygame.K_UP, pygame.K_w)
                and not death_screen
                and not level_completed
                and not won
                and not player.fly_mode
            ):
                player.jump()
            held_keys = pygame.key.get_pressed()
            dev_combo_active = (
                (held_keys[pygame.K_LSHIFT] or held_keys[pygame.K_RSHIFT])
                and held_keys[pygame.K_e]
                and held_keys[pygame.K_r]
            )
            if event.key == pygame.K_r and not paused and not dev_combo_active:
                reset_game()
            if event.key in (pygame.K_RETURN, pygame.K_RIGHT) and level_completed and not paused:
                if current_level < 5:
                    load_current_level(current_level + 1)
                else:
                    won = True
                    level_completed = False

    if paused:
        pass
    elif death_screen:
        if time.perf_counter() - death_started_at >= 1.2:
            death_screen = False
            restart_level_after_death()
    elif not won and not level_completed:
        level_elapsed = time.perf_counter() - level_start_time
        previous_player_bottom = player.rect.bottom

        now = time.perf_counter()
        player_view = max(
            0,
            min(player.rect.centerx - WIDTH // 2, world_width - WIDTH),
        )
        powerup_state.update(
            player,
            platforms,
            player_view,
            world_width,
            WIDTH,
            HEIGHT,
            now,
        )

        remaining_powerups = []
        for powerup in powerup_state.visible:
            if player.rect.colliderect(powerup):
                powerup_state.activate(player, powerup.kind, now)
            else:
                remaining_powerups.append(powerup)
        powerup_state.visible[:] = remaining_powerups

        for platform in platforms:
            if isinstance(platform, MovingPlatform):
                platform.update_platform(dt)
            if isinstance(platform, MovingPlatform) and player.on_ground:
                if (
                    abs(player.rect.bottom - platform.top) <= 8
                    and player.rect.right > platform.left
                    and player.rect.left < platform.right
                ):
                    player.rect.x += platform.dx

        player.update(platforms, dt)

        for enemy in enemies:
            enemy.update(dt)
            if player.get_hitbox().colliderect(enemy.get_hitbox()):
                enemy_hitbox = enemy.get_hitbox()
                giant_active = powerup_state.is_giant_active(now)
                star_active = powerup_state.is_star_active(now)
                came_from_above = (
                    previous_player_bottom <= enemy_hitbox.top + 8
                    and player.vy >= 0
                )
                if giant_active and not enemy.is_squashed:
                    enemy.stomp()
                elif came_from_above and not enemy.is_squashed and stomp_ready():
                    enemy.stomp()
                    start_stomp_cooldown()
                    player.vy = -9.0
                    player.rect.bottom = enemy_hitbox.top - 1
                elif not enemy.is_squashed and not dev_mode and not star_active:
                    start_death_screen()
                    break

        remaining_coins = []
        for coin in coins:
            if player.rect.colliderect(coin):
                collected += 1
            else:
                remaining_coins.append(coin)
        coins[:] = remaining_coins

        if (
            not death_screen
            and player.rect.top > HEIGHT + 100
            and not powerup_state.is_star_active(now)
        ):
            start_death_screen()

        if not death_screen and player.rect.colliderect(goal):
            level_elapsed = time.perf_counter() - level_start_time
            level_completed = True
            completed_elapsed = level_elapsed
            level_key = str(current_level)
            previous_best = best_times.get(level_key)
            completed_new_best = previous_best is None or completed_elapsed < previous_best
            if completed_new_best:
                best_times[level_key] = completed_elapsed
                save_best_times()

    camera_x = max(0, min(player.rect.centerx - WIDTH // 2, world_width - WIDTH))
    if not paused:
        tick += 1

    draw_sky(camera_x)

    for snow_x, snow_y, radius, speed in snow:
        drift_x = (snow_x + tick * speed * 0.15 - camera_x * 0.02) % WIDTH
        snow_y_position = (snow_y + tick * speed * 0.3) % HEIGHT
        pygame.draw.circle(screen, WHITE, (int(drift_x), int(snow_y_position)), radius)

    for platform in platforms:
        draw_platform(platform, camera_x)

    for coin in coins:
        draw_coin(coin, camera_x, tick)

    for powerup in powerup_state.visible:
        draw_powerup(screen, powerup, camera_x, tick, WHITE)

    for enemy in enemies:
        enemy.draw(screen, camera_x)

    goal_x = goal.x - camera_x
    pygame.draw.rect(screen, RED, (goal_x, goal.y, 55, 100), border_radius=5)
    pygame.draw.rect(screen, WHITE, (goal_x + 8, goal.y + 12, 39, 18), border_radius=5)
    pygame.draw.circle(screen, GOLD, (goal_x + 47, goal.y + 55), 5)

    player.draw(screen, camera_x)

    hud_font = pygame.font.SysFont("arial", 22, bold=True)
    hud_small_font = pygame.font.SysFont("arial", 16, bold=True)

    hud_box = pygame.Rect(18, 15, 450, 68)
    pygame.draw.rect(screen, (20, 40, 70), hud_box, border_radius=12)
    pygame.draw.rect(screen, (60, 95, 145), hud_box, 2, border_radius=12)
    best = best_times.get(str(current_level))
    best_text = format_time(best) if best is not None else "--:--.--"
    coin_text = hud_font.render(
        f"Livello {current_level}/5 - {level_data.name}",
        True,
        GOLD,
    )
    stats_text = hud_small_font.render(
        f"Tempo {format_time(level_elapsed)}   Morti {level_deaths}   Migliore {best_text}",
        True,
        WHITE,
    )
    screen.blit(coin_text, (32, 23))
    screen.blit(stats_text, (32, 52))
    now = time.perf_counter()
    giant_remaining = max(0.0, powerup_state.giant_until - now)
    star_remaining = max(0.0, powerup_state.star_until - now)
    mini_remaining = max(0.0, powerup_state.mini_until - now)
    active_powerup = None
    active_remaining = 0.0
    if giant_remaining > 0:
        active_powerup = "GIGANTE"
        active_remaining = giant_remaining
    elif star_remaining > 0:
        active_powerup = "SUPER-STAR"
        active_remaining = star_remaining
    elif mini_remaining > 0:
        active_powerup = "MINI-BABBONATALE"
        active_remaining = mini_remaining
    if active_powerup:
        powerup_text = hud_small_font.render(
            f"{active_powerup} {active_remaining:.1f}s",
            True,
            (255, 210, 235) if active_powerup == "GIGANTE"
            else (255, 248, 180) if active_powerup == "SUPER-STAR"
            else (210, 235, 255),
        )
        powerup_box = pygame.Rect(WIDTH - 190, 91, 172, 32)
        pygame.draw.rect(screen, (125, 45, 95), powerup_box, border_radius=8)
        pygame.draw.rect(screen, (255, 210, 235), powerup_box, 2, border_radius=8)
        screen.blit(
            powerup_text,
            (powerup_box.centerx - powerup_text.get_width() // 2,
             powerup_box.centery - powerup_text.get_height() // 2),
        )
    if dev_mode:
        dev_text = hud_small_font.render("DEV MODE: GOBLIN INVULNERABILI", True, GOLD)
        dev_box = pygame.Rect(WIDTH // 2 - dev_text.get_width() // 2 - 10, 15,
                              dev_text.get_width() + 20, 32)
        pygame.draw.rect(screen, (70, 60, 20), dev_box, border_radius=8)
        pygame.draw.rect(screen, GOLD, dev_box, 2, border_radius=8)
        screen.blit(dev_text, (dev_box.centerx - dev_text.get_width() // 2,
                               dev_box.centery - dev_text.get_height() // 2))
        dev_keys_text = hud_small_font.render(
            f"F1 Gigante  F2 Star  F3 Mini  F5 Fly {'ON' if player.fly_mode else 'OFF'}",
            True,
            GOLD,
        )
        dev_keys_box = pygame.Rect(WIDTH // 2 - dev_keys_text.get_width() // 2 - 10, 55,
                                   dev_keys_text.get_width() + 20, 28)
        pygame.draw.rect(screen, (70, 60, 20), dev_keys_box, border_radius=8)
        pygame.draw.rect(screen, GOLD, dev_keys_box, 2, border_radius=8)
        screen.blit(dev_keys_text, (dev_keys_box.centerx - dev_keys_text.get_width() // 2,
                                    dev_keys_box.centery - dev_keys_text.get_height() // 2))

    stomp_remaining = get_stomp_remaining()
    stomp_ready_now = stomp_remaining <= 0
    stomp_box = pygame.Rect(WIDTH - 190, 15, 172, 68)
    box_color = (55, 155, 95) if stomp_ready_now else (145, 70, 70)
    pygame.draw.rect(screen, box_color, stomp_box, border_radius=10)
    pygame.draw.rect(screen, WHITE, stomp_box, 2, border_radius=10)
    stomp_title = hud_font.render("STOMP", True, WHITE)
    if stomp_ready_now:
        stomp_status = hud_small_font.render("PRONTO", True, WHITE)
    else:
        stomp_status = hud_small_font.render(f"{stomp_remaining:.1f}s", True, WHITE)
    screen.blit(stomp_title, (stomp_box.centerx - stomp_title.get_width() // 2,
                              stomp_box.y + 10))
    screen.blit(stomp_status, (stomp_box.centerx - stomp_status.get_width() // 2,
                               stomp_box.y + 40))

    if death_screen:
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((255, 145, 145, 150))
        screen.blit(overlay, (0, 0))
        death_title = font.render(
            f"Sei Morto - {death_level_percent}% del livello",
            True,
            (255, 255, 255),
        )
        screen.blit(
            death_title,
            (WIDTH // 2 - death_title.get_width() // 2, HEIGHT // 2 - 20),
        )

    if level_completed:
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((15, 25, 45, 175))
        screen.blit(overlay, (0, 0))

        title = font.render(f"Livello {current_level} completato", True, WHITE)
        time_label = font.render(f"Tempo: {format_time(completed_elapsed)}", True, GOLD)
        best_label = font.render(
            f"Migliore: {format_time(best_times[str(current_level)])}",
            True,
            WHITE,
        )
        deaths_label = font.render(f"Morti: {level_deaths}", True, WHITE)
        hint = small_font.render(
            "Premi Invio o Freccia destra per continuare" if current_level < 5
            else "Premi Invio per terminare",
            True,
            GOLD,
        )

        panel_y = 155
        screen.blit(title, (WIDTH // 2 - title.get_width() // 2, panel_y))
        screen.blit(time_label, (WIDTH // 2 - time_label.get_width() // 2, panel_y + 52))
        screen.blit(best_label, (WIDTH // 2 - best_label.get_width() // 2, panel_y + 92))
        screen.blit(deaths_label, (WIDTH // 2 - deaths_label.get_width() // 2, panel_y + 132))
        screen.blit(hint, (WIDTH // 2 - hint.get_width() // 2, panel_y + 180))

    if won:
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((15, 25, 45, 170))
        screen.blit(overlay, (0, 0))
        message = font.render("Hai salvato il Natale!", True, WHITE)
        hint = small_font.render("Premi R per giocare di nuovo", True, GOLD)
        screen.blit(message, (WIDTH // 2 - message.get_width() // 2, 220))
        screen.blit(hint, (WIDTH // 2 - hint.get_width() // 2, 270))

    if paused:
        draw_pause_menu()

    present_screen()

pygame.quit()
