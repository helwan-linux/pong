#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Helwan Pong - Ultimate Edition (v2.0)

Classic Pong rebuilt for Helwan Linux:
  * delta-time physics with angle control (hit with the paddle edge to steer)
  * human-like CPU opponent with Easy / Normal / Hard levels
  * 1 player (keyboard or mouse) and 2 player local modes
  * first-to-N and timed matches (with sudden death on a tie)
  * optional power-ups, particles, ball trail, screen shake, synthesized sound
  * saved options and statistics

Requires: python, python-pygame
"""

import array
import json
import math
import os
import random
import sys
from collections import deque

import pygame

VERSION = "2.0.0"

# --------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------
W, H = 800, 500
FPS = 120                       # frame cap, physics is delta-time based

PADDLE_W = 14
PADDLE_H = 90
PADDLE_SPEED = 520.0            # px / second
PADDLE_MARGIN = 26
BALL_R = 9
BALL_START = 380.0              # px / second
BALL_MAX = 820.0
MAX_BOUNCE_ANGLE = math.radians(58)
SERVE_FIRST = 2.4               # 3-2-1 countdown
SERVE_NEXT = 1.1
POWER_TIME = 9.0

# Catppuccin Mocha
BASE = (30, 30, 46)
MANTLE = (24, 24, 37)
CRUST = (17, 17, 27)
TEXT = (205, 214, 244)
SUBTEXT = (166, 173, 200)
OVERLAY = (108, 112, 134)
SURFACE0 = (49, 50, 68)
SURFACE1 = (69, 71, 90)
SURFACE2 = (88, 91, 112)
BLUE = (137, 180, 250)
RED = (243, 139, 168)
GREEN = (166, 227, 161)
YELLOW = (249, 226, 175)
MAUVE = (203, 166, 247)
TEAL = (148, 226, 213)
PEACH = (250, 179, 135)

LEFT_COLOR = MAUVE
RIGHT_COLOR = BLUE

# CPU levels: speed (px/s), reaction delay (s), aim error (px, sigma),
# chance of a blunder per return, and whether it predicts wall bounces.
DIFFS = {
    "Easy":   dict(speed=280.0, react=0.34, sigma=46.0, blunder=0.26, predict=False),
    "Normal": dict(speed=340.0, react=0.24, sigma=34.0, blunder=0.15, predict=True),
    "Hard":   dict(speed=460.0, react=0.13, sigma=19.0, blunder=0.06, predict=True),
}

MATCHES = {
    "First to 5": ("points", 5),
    "First to 7": ("points", 7),
    "First to 11": ("points", 11),
    "Timed 60s": ("time", 60),
    "Timed 90s": ("time", 90),
    "Timed 120s": ("time", 120),
}

POWER_KINDS = {
    "GROW": (GREEN, "+"),
    "SHRINK": (RED, "-"),
    "SLOW": (TEAL, "S"),
}

DEFAULT_CFG = {"difficulty": "Normal", "match": "First to 5", "powerups": False, "sound": True}


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def lerp(a, b, t):
    return a + (b - a) * t


def lerp_color(c1, c2, t):
    t = clamp(t, 0.0, 1.0)
    return (int(lerp(c1[0], c2[0], t)), int(lerp(c1[1], c2[1], t)), int(lerp(c1[2], c2[2], t)))


def base_dir():
    return os.path.dirname(os.path.abspath(__file__))


def save_path():
    root = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(root, "hel-pong", "save.json")


# --------------------------------------------------------------------------
# Sound (synthesized, no asset files needed)
# --------------------------------------------------------------------------
class Sfx:
    def __init__(self):
        self.ok = False
        self.sounds = {}
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(44100, -16, 1, 512)
            self.freq, fmt, self.ch = pygame.mixer.get_init()
            if fmt != -16:
                return
            mk = self._tone
            self.sounds = {
                "paddle": mk([(520, 520, 0.07)], "square", 0.22),
                "wall": mk([(300, 260, 0.06)], "tri", 0.35),
                "score": mk([(440, 180, 0.38)], "tri", 0.4),
                "beep": mk([(660, 660, 0.09)], "tri", 0.35),
                "go": mk([(990, 990, 0.2)], "tri", 0.4),
                "power": mk([(500, 1100, 0.22)], "tri", 0.35),
                "nav": mk([(700, 700, 0.03)], "tri", 0.25),
                "select": mk([(880, 1000, 0.07)], "tri", 0.3),
                "win": mk([(523, 523, 0.12), (659, 659, 0.12), (784, 784, 0.12), (1047, 1047, 0.3)], "square", 0.22),
                "lose": mk([(392, 392, 0.16), (330, 330, 0.16), (262, 262, 0.16), (196, 196, 0.36)], "tri", 0.4),
            }
            self.ok = True
        except Exception as exc:  # no audio device etc.
            print(f"Audio disabled: {exc}")

    def _tone(self, segs, wave, vol):
        sr = self.freq
        data = array.array("h")
        phase = 0.0
        for f0, f1, dur in segs:
            n = int(sr * dur)
            for i in range(n):
                f = f0 + (f1 - f0) * i / n
                phase += 2 * math.pi * f / sr
                s = math.sin(phase)
                if wave == "square":
                    s = 0.7 if s >= 0 else -0.7
                elif wave == "tri":
                    s = (2 / math.pi) * math.asin(s)
                env = min(1.0, i / (sr * 0.004)) * (1 - i / n) ** 1.3
                v = int(32767 * vol * s * env)
                for _ in range(self.ch):
                    data.append(v)
        return pygame.mixer.Sound(buffer=data.tobytes())

    def play(self, name):
        if self.ok and name in self.sounds:
            self.sounds[name].play()


# --------------------------------------------------------------------------
# Game objects
# --------------------------------------------------------------------------
class Ball:
    def __init__(self):
        self.x = W / 2
        self.y = H / 2
        self.vx = 0.0
        self.vy = 0.0
        self.trail = deque(maxlen=16)

    @property
    def speed(self):
        return math.hypot(self.vx, self.vy)

    def center(self):
        self.x, self.y = W / 2, H / 2
        self.vx = self.vy = 0.0
        self.trail.clear()

    def launch(self, direction):
        ang = math.radians(random.uniform(-25, 25))
        self.vx = direction * BALL_START * math.cos(ang)
        self.vy = BALL_START * math.sin(ang)


class Paddle:
    def __init__(self, side):
        self.side = side                      # 0 = left, 1 = right
        self.x = PADDLE_MARGIN if side == 0 else W - PADDLE_MARGIN - PADDLE_W
        self.color = LEFT_COLOR if side == 0 else RIGHT_COLOR
        self.reset()

    def reset(self):
        self.y = H / 2                        # centre
        self.h = float(PADDLE_H)
        self.target_h = float(PADDLE_H)
        self.effect_time = 0.0
        self.vy = 0.0
        self.glow = 0.0

    @property
    def rect(self):
        return pygame.Rect(int(self.x), int(self.y - self.h / 2), PADDLE_W, int(self.h))

    def set_effect(self, h, seconds):
        self.target_h = float(h)
        self.effect_time = seconds

    def step(self, dt, direction=0, target=None, speed=PADDLE_SPEED):
        old = self.y
        if direction:
            self.y += direction * speed * dt
        elif target is not None:
            self.y += clamp(target - self.y, -speed * dt, speed * dt)
        self.h += (self.target_h - self.h) * min(1.0, dt * 8)
        self.y = clamp(self.y, self.h / 2, H - self.h / 2)
        self.vy = (self.y - old) / dt if dt > 0 else 0.0
        if self.effect_time > 0:
            self.effect_time -= dt
            if self.effect_time <= 0:
                self.target_h = float(PADDLE_H)
        self.glow = max(0.0, self.glow - dt * 4)


class AI:
    """CPU opponent that behaves like a person: it reacts late, predicts
    imperfectly, drifts back to the middle and sometimes misjudges a shot."""

    def __init__(self, params, side):
        self.p = params
        self.side = side
        self.timer = 0.0
        self.target = H / 2
        self.offset = 0.0
        self.was_toward = False

    def roll_offset(self, paddle, ball):
        # the faster the ball, the harder it is to judge - just like for a person
        heat = clamp((ball.speed - BALL_START) / (BALL_MAX - BALL_START), 0.0, 1.0)
        if random.random() < self.p["blunder"] * (1 + heat):
            self.offset = random.choice((-1, 1)) * random.uniform(0.7, 1.2) * (paddle.h / 2 + BALL_R)
        else:
            self.offset = random.gauss(0, self.p["sigma"] * (1 + 0.9 * heat))

    @staticmethod
    def predict(paddle, ball):
        front = paddle.x + (PADDLE_W if paddle.side == 0 else 0)
        if ball.vx == 0:
            return ball.y
        t = (front - ball.x) / ball.vx
        if t < 0:
            return ball.y
        span = H - 2 * BALL_R
        y = (ball.y + ball.vy * t - BALL_R) % (2 * span)
        if y > span:
            y = 2 * span - y
        return y + BALL_R

    def update(self, dt, paddle, ball):
        toward = ball.vx < 0 if self.side == 0 else ball.vx > 0
        if toward and not self.was_toward:
            self.roll_offset(paddle, ball)
            self.timer = self.p["react"]          # reaction delay
        self.was_toward = toward
        self.timer -= dt
        if self.timer <= 0:
            self.timer = self.p["react"] * random.uniform(0.8, 1.25)
            if toward:
                y = self.predict(paddle, ball) if self.p["predict"] else ball.y
                self.target = y + self.offset
            else:
                self.target = H / 2 + (ball.y - H / 2) * 0.3
        paddle.step(dt, target=self.target, speed=self.p["speed"])


class PowerUp:
    def __init__(self, kind, x, y):
        self.kind = kind
        self.x = x
        self.y = y
        self.life = 10.0


# --------------------------------------------------------------------------
# Main game
# --------------------------------------------------------------------------
class PongGame:
    def __init__(self):
        pygame.mixer.pre_init(44100, -16, 1, 512)
        pygame.init()
        pygame.display.set_caption("Helwan Pong - Ultimate Edition")
        self.setup_icon()
        self.screen = self.open_window()
        self.clock = pygame.time.Clock()

        self.canvas = pygame.Surface((W, H))
        self.fx = pygame.Surface((W, H), pygame.SRCALPHA)
        self.bg = self.make_background()
        self.glow_cache = {}

        self.f_s = pygame.font.Font(None, 22)
        self.f_m = pygame.font.Font(None, 30)
        self.f_l = pygame.font.Font(None, 44)
        self.f_score = pygame.font.Font(None, 80)
        self.f_title = pygame.font.Font(None, 96)
        self.f_huge = pygame.font.Font(None, 170)

        self.cfg = dict(DEFAULT_CFG)
        self.stats = self.default_stats()
        self.load()
        self.sfx = Sfx()

        self.t = 0.0
        self.state = "MENU"                   # MENU, PLAYING, PAUSED, GAMEOVER
        self.menu_name = "main"
        self.sel = 0
        self.menu_stack = []

        self.paddles = [Paddle(0), Paddle(1)]
        self.ais = [None, None]
        self.ball = Ball()
        self.scores = [0, 0]
        self.two_player = False
        self.use_mouse = False
        self.particles = []
        self.popups = []
        self.powerups = []
        self.shake = 0.0
        self.flash = [0.0, 0.0]
        self.result = {}
        self.demo = self.make_demo_ball()
        self.build_menus()

    # ---- setup helpers -------------------------------------------------
    def open_window(self):
        flags = pygame.SCALED | pygame.RESIZABLE
        for kwargs in ({"vsync": 1}, {}):
            try:
                return pygame.display.set_mode((W, H), flags, **kwargs)
            except Exception:
                continue
        return pygame.display.set_mode((W, H))

    def setup_icon(self):
        paths = [
            os.path.join(base_dir(), "hel-pong.png"),
            "hel-pong.png",
            "/usr/share/pixmaps/hel-pong.png",
            "/usr/share/icons/hicolor/scalable/apps/hel-pong.png",
            os.path.expanduser("~/.local/share/icons/hel-pong.png"),
        ]
        for path in paths:
            try:
                if os.path.exists(path):
                    img = pygame.image.load(path)
                    pygame.display.set_icon(pygame.transform.smoothscale(img, (64, 64)))
                    return
            except Exception as exc:
                print(f"Icon load warning: {exc}")

    def make_background(self):
        bg = pygame.Surface((W, H))
        for y in range(H):
            bg.fill(lerp_color(MANTLE, BASE, y / H), (0, y, W, 1))
        grid = (36, 37, 54)
        for x in range(0, W, 40):
            pygame.draw.line(bg, grid, (x, 0), (x, H))
        for y in range(0, H, 40):
            pygame.draw.line(bg, grid, (0, y), (W, y))
        for y in range(6, H, 26):
            pygame.draw.rect(bg, SURFACE1, (W // 2 - 2, y, 4, 14), border_radius=2)
        pygame.draw.rect(bg, SURFACE0, (0, 0, W, H), 3)
        return bg

    def make_demo_ball(self):
        return {"x": W / 2, "y": H / 2, "vx": 210.0, "vy": 150.0, "trail": deque(maxlen=22)}

    def default_stats(self):
        s = {"games": 0, "best_rally": 0}
        for d in DIFFS:
            s[d] = {"w": 0, "l": 0}
        return s

    def load(self):
        try:
            with open(save_path(), "r", encoding="utf-8") as fh:
                data = json.load(fh)
            for k, v in data.get("cfg", {}).items():
                if k in self.cfg:
                    self.cfg[k] = v
            if self.cfg["difficulty"] not in DIFFS:
                self.cfg["difficulty"] = "Normal"
            if self.cfg["match"] not in MATCHES:
                self.cfg["match"] = "First to 5"
            st = data.get("stats", {})
            self.stats["games"] = int(st.get("games", 0))
            self.stats["best_rally"] = int(st.get("best_rally", 0))
            for d in DIFFS:
                self.stats[d]["w"] = int(st.get(d, {}).get("w", 0))
                self.stats[d]["l"] = int(st.get(d, {}).get("l", 0))
        except Exception:
            pass

    def save(self):
        try:
            path = save_path()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                json.dump({"cfg": self.cfg, "stats": self.stats}, fh, indent=2)
        except Exception as exc:
            print(f"Save warning: {exc}")

    def play(self, name):
        if self.cfg["sound"]:
            self.sfx.play(name)

    # ---- menus ---------------------------------------------------------
    def build_menus(self):
        def btn(label, do):
            return {"label": label, "do": do}

        def choice(label, key, values, fmt=str):
            return {"label": label, "key": key, "values": values, "fmt": fmt}

        onoff = lambda v: "ON" if v else "OFF"
        self.menus = {
            "main": [
                btn("Single Player", lambda: self.start_match(False)),
                btn("Two Players", lambda: self.start_match(True)),
                btn("Options", lambda: self.goto("options")),
                btn("How to Play", lambda: self.goto("help")),
                btn("Stats", lambda: self.goto("stats")),
                btn("Quit", self.quit),
            ],
            "options": [
                choice("CPU Level", "difficulty", list(DIFFS)),
                choice("Match", "match", list(MATCHES)),
                choice("Power-ups", "powerups", [False, True], onoff),
                choice("Sound", "sound", [True, False], onoff),
                btn("Back", self.back),
            ],
            "pause": [
                btn("Resume", self.resume),
                btn("Restart", lambda: self.start_match(self.two_player)),
                btn("Main Menu", self.to_main),
            ],
            "gameover": [
                btn("Play Again", lambda: self.start_match(self.two_player)),
                btn("Main Menu", self.to_main),
            ],
            "help": [btn("Back", self.back)],
            "stats": [btn("Back", self.back)],
        }
        # (first y, step, width)
        self.layout = {
            "main": (172, 52, 300),
            "options": (170, 56, 460),
            "pause": (190, 52, 300),
            "gameover": (318, 52, 300),
            "help": (436, 52, 300),
            "stats": (436, 52, 300),
        }

    def item_rects(self):
        y0, step, w = self.layout[self.menu_name]
        return [pygame.Rect((W - w) // 2, y0 + i * step, w, 42) for i in range(len(self.menus[self.menu_name]))]

    def goto(self, name):
        self.menu_stack.append((self.menu_name, self.sel))
        self.menu_name = name
        self.sel = 0
        self.play("select")

    def back(self):
        if self.menu_stack:
            self.menu_name, self.sel = self.menu_stack.pop()
        else:
            self.menu_name, self.sel = "main", 0
        self.play("select")

    def to_main(self):
        self.state = "MENU"
        self.menu_name = "main"
        self.menu_stack = []
        self.sel = 0
        self.save()

    def activate(self, item, direction=1):
        if "values" in item:
            vals = item["values"]
            cur = vals.index(self.cfg[item["key"]])
            self.cfg[item["key"]] = vals[(cur + direction) % len(vals)]
            self.play("select")
            self.save()
        else:
            self.play("select")
            item["do"]()

    def quit(self):
        self.save()
        pygame.quit()
        sys.exit()

    # ---- match flow ----------------------------------------------------
    def start_match(self, two_player):
        self.two_player = two_player
        self.kind, val = MATCHES[self.cfg["match"]]
        self.target_points = val if self.kind == "points" else 0
        self.time_left = float(val) if self.kind == "time" else 0.0
        self.scores = [0, 0]
        self.sudden = False
        self.rally = 0
        self.best_rally = 0
        self.match_time = 0.0
        self.last_hitter = None
        for p in self.paddles:
            p.reset()
        self.ais = [None, None]
        if not two_player:
            self.ais[0] = AI(DIFFS[self.cfg["difficulty"]], 0)
        self.particles.clear()
        self.popups.clear()
        self.powerups.clear()
        self.pu_timer = random.uniform(6, 9)
        self.ball.center()
        self.begin_serve(random.choice((-1, 1)), SERVE_FIRST, True)
        self.use_mouse = False
        self.state = "PLAYING"
        self.menu_stack = []

    def begin_serve(self, direction, seconds, countdown):
        self.ball.center()
        self.serve_dir = direction
        self.serve_timer = seconds
        self.serve_total = seconds
        self.serve_count = countdown
        self.last_number = 0
        self.rally = 0
        self.last_hitter = None

    def pause(self):
        if self.state == "PLAYING":
            self.state = "PAUSED"
            self.menu_name = "pause"
            self.sel = 0
            self.play("select")

    def resume(self):
        self.state = "PLAYING"
        self.menu_name = "main"
        self.play("select")

    def goal(self, scorer):
        self.scores[scorer] += 1
        self.flash[scorer] = 1.0
        self.shake = 10.0
        x = W - 4 if scorer == 0 else 4
        self.burst(x, self.ball.y, self.paddles[scorer].color, 46, 420)
        self.play("score")
        for p in self.paddles:
            p.target_h = float(PADDLE_H)
            p.effect_time = 0.0
        self.powerups.clear()
        if self.rally > self.best_rally:
            self.best_rally = self.rally

        done = False
        if self.kind == "points" and self.scores[scorer] >= self.target_points:
            done = True
        if self.sudden:
            done = True
        if done:
            self.finish()
            return
        # serve towards the player who just conceded
        self.begin_serve(-1 if scorer == 1 else 1, SERVE_NEXT, False)

    def finish(self):
        l, r = self.scores
        winner = 1 if r > l else 0
        if self.two_player:
            title = "PLAYER 2 WINS!" if winner == 1 else "PLAYER 1 WINS!"
            color = RIGHT_COLOR if winner == 1 else LEFT_COLOR
            self.play("win")
            new_record = False
        else:
            human_won = winner == 1
            title = "VICTORY!" if human_won else "DEFEAT"
            color = GREEN if human_won else RED
            d = self.cfg["difficulty"]
            self.stats["games"] += 1
            self.stats[d]["w" if human_won else "l"] += 1
            new_record = self.best_rally > self.stats["best_rally"]
            if new_record:
                self.stats["best_rally"] = self.best_rally
            self.play("win" if human_won else "lose")
        self.save()
        self.result = {"title": title, "color": color, "record": new_record}
        self.state = "GAMEOVER"
        self.menu_name = "gameover"
        self.sel = 0

    # ---- effects -------------------------------------------------------
    def burst(self, x, y, color, n, speed, spread=math.tau, base=0.0):
        for _ in range(n):
            a = base + random.uniform(-spread / 2, spread / 2)
            s = random.uniform(0.25, 1.0) * speed
            life = random.uniform(0.25, 0.7)
            self.particles.append([x, y, math.cos(a) * s, math.sin(a) * s, life, life, color, random.uniform(1.5, 3.6)])

    def popup(self, text, x, y, color):
        self.popups.append([text, x, y, 1.2, color])

    def get_glow(self, color, radius):
        key = (color, radius)
        s = self.glow_cache.get(key)
        if s is None:
            s = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            for r in range(radius, 0, -1):
                a = int(120 * (1 - r / radius) ** 2.2)
                pygame.draw.circle(s, (*color, a), (radius, radius), r)
            self.glow_cache[key] = s
        return s

    # ---- input ---------------------------------------------------------
    def handle_events(self):
        focus_lost = getattr(pygame, "WINDOWFOCUSLOST", None)
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                self.quit()
            elif focus_lost is not None and e.type == focus_lost:
                self.pause()
            elif e.type == pygame.KEYDOWN:
                self.on_key(e)
            elif e.type == pygame.MOUSEMOTION:
                self.on_motion(e.pos)
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button in (1, 3):
                self.on_click(e.pos, e.button)

    def on_key(self, e):
        k = e.key
        if k == pygame.K_F11 or (k == pygame.K_RETURN and e.mod & pygame.KMOD_ALT):
            try:
                pygame.display.toggle_fullscreen()
            except Exception:
                pass
            return
        if k == pygame.K_m:
            self.cfg["sound"] = not self.cfg["sound"]
            self.save()
            return

        if self.state == "PLAYING":
            if k in (pygame.K_p, pygame.K_ESCAPE, pygame.K_SPACE):
                self.pause()
            return

        items = self.menus[self.menu_name]
        if k in (pygame.K_UP, pygame.K_w):
            self.sel = (self.sel - 1) % len(items)
            self.play("nav")
        elif k in (pygame.K_DOWN, pygame.K_s):
            self.sel = (self.sel + 1) % len(items)
            self.play("nav")
        elif k in (pygame.K_LEFT, pygame.K_a) and "values" in items[self.sel]:
            self.activate(items[self.sel], -1)
        elif k in (pygame.K_RIGHT, pygame.K_d) and "values" in items[self.sel]:
            self.activate(items[self.sel], 1)
        elif k in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.activate(items[self.sel])
        elif k == pygame.K_ESCAPE or k == pygame.K_BACKSPACE:
            if self.state == "PAUSED":
                self.resume()
            elif self.state == "GAMEOVER":
                self.to_main()
            elif self.menu_name != "main":
                self.back()
        elif k == pygame.K_p and self.state == "PAUSED":
            self.resume()

    def on_motion(self, pos):
        if self.state == "PLAYING":
            self.use_mouse = not self.two_player
            return
        for i, r in enumerate(self.item_rects()):
            if r.collidepoint(pos) and self.sel != i:
                self.sel = i
                self.play("nav")

    def pause_button_rect(self):
        return pygame.Rect(W - 96, 12, 84, 28)

    def on_click(self, pos, button):
        if self.state == "PLAYING":
            if button == 1 and self.pause_button_rect().collidepoint(pos):
                self.pause()
            return
        for i, r in enumerate(self.item_rects()):
            if r.collidepoint(pos):
                self.sel = i
                self.activate(self.menus[self.menu_name][i], -1 if button == 3 else 1)
                return

    def read_human_inputs(self):
        k = pygame.key.get_pressed()
        up = k[pygame.K_UP]
        down = k[pygame.K_DOWN]
        w = k[pygame.K_w]
        s = k[pygame.K_s]
        if self.two_player:
            return int(s) - int(w), int(down) - int(up), None
        d = int(down or s) - int(up or w)
        if d:
            self.use_mouse = False
        target = pygame.mouse.get_pos()[1] if self.use_mouse else None
        return None, d, target

    # ---- simulation ----------------------------------------------------
    def update(self, dt):
        self.t += dt
        self.shake = max(0.0, self.shake - 45 * dt)
        for i in range(2):
            self.flash[i] = max(0.0, self.flash[i] - dt * 2.5)
        self.update_particles(dt)
        if self.state == "PLAYING":
            self.update_play(dt)
        elif self.state == "MENU":
            self.update_demo(dt)

    def update_particles(self, dt):
        damp = 0.985 ** (dt * 60)
        for p in self.particles:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[2] *= damp
            p[3] *= damp
            p[4] -= dt
        self.particles = [p for p in self.particles if p[4] > 0]
        for pp in self.popups:
            pp[2] -= 28 * dt
            pp[3] -= dt
        self.popups = [pp for pp in self.popups if pp[3] > 0]

    def update_demo(self, dt):
        d = self.demo
        d["x"] += d["vx"] * dt
        d["y"] += d["vy"] * dt
        if d["x"] < BALL_R or d["x"] > W - BALL_R:
            d["vx"] *= -1
            d["x"] = clamp(d["x"], BALL_R, W - BALL_R)
        if d["y"] < BALL_R or d["y"] > H - BALL_R:
            d["vy"] *= -1
            d["y"] = clamp(d["y"], BALL_R, H - BALL_R)
        d["trail"].append((d["x"], d["y"]))

    def update_play(self, dt):
        self.control_paddles(dt)
        b = self.ball

        # serve countdown
        if self.serve_timer > 0:
            self.serve_timer -= dt
            if self.serve_count:
                n = max(1, math.ceil(self.serve_timer / (SERVE_FIRST / 3)))
                if self.serve_timer > 0 and n != self.last_number:
                    self.last_number = n
                    self.play("beep")
            if self.serve_timer <= 0:
                b.launch(self.serve_dir)
                self.play("go")
            return

        self.match_time += dt
        if self.kind == "time" and not self.sudden:
            self.time_left -= dt
            if self.time_left <= 0:
                self.time_left = 0.0
                if self.scores[0] == self.scores[1]:
                    self.sudden = True
                    self.popup("SUDDEN DEATH!", W / 2, H / 2 - 60, YELLOW)
                    self.shake = 6.0
                else:
                    self.finish()
                    return

        self.step_ball(dt)
        if self.state == "PLAYING":
            self.update_powerups(dt)

    def control_paddles(self, dt):
        left_dir, right_dir, mouse_y = self.read_human_inputs()
        for i, p in enumerate(self.paddles):
            ai = self.ais[i]
            if ai is not None:
                ai.update(dt, p, self.ball)
            elif i == 0:
                p.step(dt, direction=left_dir or 0)
            else:
                if right_dir:
                    p.step(dt, direction=right_dir)
                elif mouse_y is not None:
                    p.step(dt, target=mouse_y, speed=PADDLE_SPEED * 1.8)
                else:
                    p.step(dt)

    def step_ball(self, dt):
        b = self.ball
        n = max(1, int(math.ceil(b.speed * dt / 4.0)))
        sub = dt / n
        for _ in range(n):
            b.x += b.vx * sub
            b.y += b.vy * sub
            if b.y < BALL_R:
                b.y = BALL_R
                b.vy = abs(b.vy)
                self.wall_hit()
            elif b.y > H - BALL_R:
                b.y = H - BALL_R
                b.vy = -abs(b.vy)
                self.wall_hit()
            for p in self.paddles:
                self.paddle_hit(p)
            if b.x < -BALL_R * 2:
                self.goal(1)
                return
            if b.x > W + BALL_R * 2:
                self.goal(0)
                return
        b.trail.append((b.x, b.y))

    def wall_hit(self):
        self.play("wall")
        self.burst(self.ball.x, self.ball.y, SUBTEXT, 5, 120)

    def paddle_hit(self, p):
        b = self.ball
        if (p.side == 0 and b.vx >= 0) or (p.side == 1 and b.vx <= 0):
            return
        r = p.rect
        if p.side == 0 and b.x <= r.left:
            return
        if p.side == 1 and b.x >= r.right:
            return
        cx = clamp(b.x, r.left, r.right)
        cy = clamp(b.y, r.top, r.bottom)
        if (b.x - cx) ** 2 + (b.y - cy) ** 2 > BALL_R ** 2:
            return

        rel = clamp((b.y - p.y) / (p.h / 2 + BALL_R), -1.0, 1.0)
        angle = rel * MAX_BOUNCE_ANGLE
        speed = min(BALL_MAX, b.speed * 1.04 + 8)
        direction = 1 if p.side == 0 else -1
        vx = direction * speed * math.cos(angle)
        vy = speed * math.sin(angle) + p.vy * 0.18          # a little "english"
        sp = math.hypot(vx, vy)
        if sp > BALL_MAX:
            vx, vy = vx * BALL_MAX / sp, vy * BALL_MAX / sp
        b.vx, b.vy = vx, vy
        b.x = r.right + BALL_R if p.side == 0 else r.left - BALL_R

        self.rally += 1
        self.last_hitter = p.side
        p.glow = 1.0
        self.shake = max(self.shake, 2.0 + min(4.0, self.rally * 0.25))
        self.burst(b.x, b.y, p.color, 12, 260, spread=math.pi, base=0.0 if p.side == 0 else math.pi)
        self.play("paddle")

    # ---- power-ups -----------------------------------------------------
    def update_powerups(self, dt):
        if not self.cfg["powerups"]:
            return
        b = self.ball
        self.pu_timer -= dt
        if self.pu_timer <= 0 and not self.powerups:
            self.pu_timer = random.uniform(7, 12)
            kind = random.choice(list(POWER_KINDS))
            self.powerups.append(PowerUp(kind, random.uniform(280, W - 280), random.uniform(70, H - 70)))
        for pu in list(self.powerups):
            pu.life -= dt
            if pu.life <= 0:
                self.powerups.remove(pu)
                continue
            if math.hypot(b.x - pu.x, b.y - pu.y) < BALL_R + 16:
                owner = self.last_hitter
                if owner is None:
                    owner = 0 if b.vx > 0 else 1
                self.apply_power(pu, owner)
                self.powerups.remove(pu)

    def apply_power(self, pu, owner):
        color = POWER_KINDS[pu.kind][0]
        self.play("power")
        self.burst(pu.x, pu.y, color, 24, 260)
        if pu.kind == "GROW":
            self.paddles[owner].set_effect(150, POWER_TIME)
            self.popup("BIG PADDLE", pu.x, pu.y - 20, color)
        elif pu.kind == "SHRINK":
            self.paddles[1 - owner].set_effect(54, POWER_TIME)
            self.popup("SHRINK!", pu.x, pu.y - 20, color)
        elif pu.kind == "SLOW":
            b = self.ball
            factor = max(0.7, (BALL_START * 0.85) / max(b.speed, 1.0))
            b.vx *= min(1.0, factor)
            b.vy *= min(1.0, factor)
            self.popup("SLOW BALL", pu.x, pu.y - 20, color)

    # ---- drawing -------------------------------------------------------
    def text(self, surf, s, font, color, center=None, topleft=None, midright=None, shadow=True):
        img = font.render(s, True, color)
        rect = img.get_rect()
        if center:
            rect.center = center
        elif topleft:
            rect.topleft = topleft
        elif midright:
            rect.midright = midright
        if shadow:
            sh = font.render(s, True, CRUST)
            surf.blit(sh, rect.move(2, 2))
        surf.blit(img, rect)
        return rect

    def draw(self):
        c = self.canvas
        c.blit(self.bg, (0, 0))
        self.fx.fill((0, 0, 0, 0))

        if self.state == "MENU":
            self.draw_demo(c)
        else:
            self.draw_game(c)
        c.blit(self.fx, (0, 0))

        if self.state == "PLAYING":
            self.draw_hud(c)
        elif self.state == "MENU":
            self.draw_menu_screen(c)
        elif self.state == "PAUSED":
            self.draw_hud(c)
            self.dim(c, 170)
            self.text(c, "PAUSED", self.f_title, BLUE, center=(W // 2, 120))
            self.draw_items(c)
            self.footer(c, "P / Esc: resume")
        elif self.state == "GAMEOVER":
            self.draw_hud(c)
            self.dim(c, 190)
            self.draw_gameover(c)

        self.screen.fill(CRUST)
        ox = oy = 0
        if self.shake > 0.1:
            ox = int(random.uniform(-self.shake, self.shake))
            oy = int(random.uniform(-self.shake, self.shake))
        self.screen.blit(c, (ox, oy))

    def dim(self, surf, alpha):
        ov = pygame.Surface((W, H), pygame.SRCALPHA)
        ov.fill((10, 10, 18, alpha))
        surf.blit(ov, (0, 0))

    def ball_color(self):
        t = (self.ball.speed - BALL_START) / (BALL_MAX - BALL_START)
        return lerp_color(BLUE, RED, t * 1.2)

    def draw_trail(self, trail, color, rmax):
        n = len(trail)
        for i, (x, y) in enumerate(trail):
            f = (i + 1) / n
            pygame.draw.circle(self.fx, (*color, int(80 * f)), (int(x), int(y)), max(1, int(rmax * f)))

    def draw_ball(self, surf, x, y, color):
        glow = self.get_glow(color, 34)
        self.fx.blit(glow, (x - 34, y - 34))
        pygame.draw.circle(surf, color, (int(x), int(y)), BALL_R)
        pygame.draw.circle(surf, lerp_color(color, (255, 255, 255), 0.7), (int(x - 2), int(y - 2)), 3)

    def draw_demo(self, surf):
        d = self.demo
        self.draw_trail(d["trail"], BLUE, BALL_R)
        self.draw_ball(surf, d["x"], d["y"], BLUE)

    def draw_paddle(self, surf, p):
        r = p.rect
        col = lerp_color(p.color, (255, 255, 255), p.glow * 0.8)
        for k in (4, 3, 2, 1):
            pygame.draw.rect(self.fx, (*p.color, 16 + int(p.glow * 18)), r.inflate(k * 9, k * 9), border_radius=8 + k * 3)
        pygame.draw.rect(surf, col, r, border_radius=6)
        pygame.draw.rect(surf, lerp_color(col, (255, 255, 255), 0.45), (r.x + 3, r.y + 5, 3, max(4, r.h - 10)), border_radius=2)
        if p.effect_time > 0:
            frac = p.effect_time / POWER_TIME
            bar = pygame.Rect(r.centerx - 14, r.bottom + 6, int(28 * frac), 3)
            pygame.draw.rect(surf, YELLOW, bar, border_radius=1)

    def draw_game(self, surf):
        for pu in self.powerups:
            color, glyph = POWER_KINDS[pu.kind]
            pulse = 1 + 0.12 * math.sin(self.t * 6)
            blink = pu.life > 2.5 or int(self.t * 8) % 2 == 0
            if blink:
                self.fx.blit(self.get_glow(color, 36), (pu.x - 36, pu.y - 36))
                pygame.draw.circle(surf, SURFACE0, (int(pu.x), int(pu.y)), int(15 * pulse))
                pygame.draw.circle(surf, color, (int(pu.x), int(pu.y)), int(15 * pulse), 2)
                self.text(surf, glyph, self.f_m, color, center=(int(pu.x), int(pu.y)), shadow=False)

        for p in self.paddles:
            self.draw_paddle(surf, p)

        b = self.ball
        col = self.ball_color()
        if b.vx or b.vy:
            self.draw_trail(b.trail, col, BALL_R)
        self.draw_ball(surf, b.x, b.y, col)

        for p in self.particles:
            a = int(255 * clamp(p[4] / p[5], 0, 1))
            pygame.draw.circle(self.fx, (*p[6], a), (int(p[0]), int(p[1])), max(1, int(p[7] * p[4] / p[5] + 0.5)))
        surf.blit(self.fx, (0, 0))
        self.fx.fill((0, 0, 0, 0))

        for text, x, y, life, color in self.popups:
            s = self.f_m.render(text, True, color)
            s.set_alpha(int(255 * clamp(life / 0.5, 0, 1)))
            surf.blit(s, s.get_rect(center=(int(x), int(y))))

    def draw_hud(self, surf):
        # scores
        names = ("CPU", "YOU") if not self.two_player else ("P1", "P2")
        for i, x in enumerate((W // 2 - 90, W // 2 + 90)):
            f = self.flash[i]
            col = lerp_color(self.paddles[i].color, YELLOW, f)
            self.text(surf, str(self.scores[i]), self.f_score, col, center=(x, 52))
            self.text(surf, names[i], self.f_s, SUBTEXT, center=(x, 92))

        # mode info
        if self.kind == "time":
            t = int(math.ceil(self.time_left))
            label = "SUDDEN DEATH" if self.sudden else f"{t // 60}:{t % 60:02d}"
            col = YELLOW if self.sudden else (RED if t <= 10 else TEXT)
            self.text(surf, label, self.f_l, col, topleft=(24, 16))
        else:
            self.text(surf, f"First to {self.target_points}", self.f_m, SUBTEXT, topleft=(24, 18))
        if not self.two_player:
            self.text(surf, self.cfg["difficulty"], self.f_s, OVERLAY, topleft=(24, 50))

        if self.rally >= 3:
            self.text(surf, f"RALLY {self.rally}", self.f_m, lerp_color(YELLOW, RED, self.rally / 20), center=(W // 2, H - 24))

        # pause button
        r = self.pause_button_rect()
        hover = r.collidepoint(pygame.mouse.get_pos())
        pygame.draw.rect(surf, SURFACE2 if hover else SURFACE0, r, border_radius=6)
        self.text(surf, "Pause", self.f_s, TEXT, center=r.center, shadow=False)

        # countdown
        if self.state == "PLAYING" and self.serve_timer > 0:
            if self.serve_count:
                n = max(1, math.ceil(self.serve_timer / (SERVE_FIRST / 3)))
                frac = (self.serve_timer / (SERVE_FIRST / 3)) % 1.0
                img = self.f_huge.render(str(n), True, lerp_color(YELLOW, TEXT, 1 - frac))
                img.set_alpha(int(60 + 150 * frac))
                surf.blit(img, img.get_rect(center=(W // 2, H // 2 - 70)))
            else:
                self.text(surf, "GET READY", self.f_m, SUBTEXT, center=(W // 2, H // 2 - 70))

    def draw_items(self, surf):
        items = self.menus[self.menu_name]
        for i, (item, r) in enumerate(zip(items, self.item_rects())):
            sel = i == self.sel
            pygame.draw.rect(surf, SURFACE2 if sel else SURFACE0, r, border_radius=9)
            if sel:
                pygame.draw.rect(surf, BLUE, r, 2, border_radius=9)
            if "values" in item:
                self.text(surf, item["label"], self.f_m, TEXT, topleft=(r.x + 18, r.y + 11), shadow=False)
                val = item["fmt"](self.cfg[item["key"]])
                self.text(surf, f"<  {val}  >" if sel else val, self.f_m, YELLOW if sel else BLUE, midright=(r.right - 18, r.centery), shadow=False)
            else:
                self.text(surf, item["label"], self.f_m, TEXT, center=r.center, shadow=False)

    def footer(self, surf, msg):
        self.text(surf, msg, self.f_s, OVERLAY, center=(W // 2, H - 16), shadow=False)

    def draw_menu_screen(self, surf):
        name = self.menu_name
        if name == "main":
            bob = math.sin(self.t * 2) * 4
            self.text(surf, "HELWAN PONG", self.f_title, BLUE, center=(W // 2, int(78 + bob)))
            self.text(surf, f"ULTIMATE EDITION   v{VERSION}", self.f_s, SUBTEXT, center=(W // 2, 124))
            self.draw_items(surf)
            self.footer(surf, "Up/Down + Enter, or use the mouse   |   F11 fullscreen   |   M mute")
        elif name == "options":
            self.text(surf, "OPTIONS", self.f_title, BLUE, center=(W // 2, 90))
            self.draw_items(surf)
            hints = {
                "difficulty": {"Easy": "Relaxed CPU - great for warming up",
                               "Normal": "Fair fight - reacts late and makes mistakes",
                               "Hard": "Fast, accurate CPU - you have to outplay it"},
                "match": {k: ("Race to the target score" if v[0] == "points" else "Highest score when time runs out (tie = sudden death)") for k, v in MATCHES.items()},
                "powerups": {True: "Grab orbs with the ball: BIG paddle, SHRINK rival, SLOW ball",
                             False: "Pure classic Pong"},
                "sound": {True: "Sound effects on", False: "Sound effects off"},
            }
            item = self.menus[name][self.sel]
            if "key" in item:
                self.text(surf, hints[item["key"]][self.cfg[item["key"]]], self.f_s, SUBTEXT, center=(W // 2, 458), shadow=False)
            self.footer(surf, "Left/Right (or click) to change   |   Esc: back")
        elif name == "help":
            self.text(surf, "HOW TO PLAY", self.f_title, BLUE, center=(W // 2, 80))
            lines = [
                ("1 Player:  W / S  or  Up / Down  or the Mouse", TEXT),
                ("2 Players:  Left = W / S    Right = Up / Down", TEXT),
                ("P / Esc: Pause     F11: Fullscreen     M: Mute", SUBTEXT),
                ("", TEXT),
                ("Hit the ball with the EDGE of your paddle to steer it.", GREEN),
                ("Hit while moving to add spin. Every hit speeds the ball up.", GREEN),
                ("", TEXT),
                ("Power-ups (optional):", YELLOW),
                ("+  BIG paddle for you     -  SHRINK your rival     S  SLOW the ball", SUBTEXT),
                ("The paddle that touched the ball last gets the credit.", SUBTEXT),
            ]
            y = 150
            for s, col in lines:
                if s:
                    self.text(surf, s, self.f_m, col, center=(W // 2, y), shadow=False)
                y += 28
            self.draw_items(surf)
        elif name == "stats":
            self.text(surf, "STATS", self.f_title, BLUE, center=(W // 2, 80))
            st = self.stats
            y = 160
            self.text(surf, f"Games played vs CPU: {st['games']}", self.f_m, TEXT, center=(W // 2, y), shadow=False)
            y += 44
            for d in DIFFS:
                w, l = st[d]["w"], st[d]["l"]
                tot = w + l
                pct = f"{round(100 * w / tot)}%" if tot else "-"
                self.text(surf, f"{d}:   {w} wins   {l} losses   ({pct})", self.f_m, SUBTEXT, center=(W // 2, y), shadow=False)
                y += 38
            y += 14
            self.text(surf, f"Longest rally: {st['best_rally']} hits", self.f_m, YELLOW, center=(W // 2, y), shadow=False)
            self.draw_items(surf)

    def draw_gameover(self, surf):
        panel = pygame.Rect(170, 60, 460, 380)
        pygame.draw.rect(surf, SURFACE0, panel, border_radius=16)
        pygame.draw.rect(surf, self.result["color"], panel, 3, border_radius=16)
        self.text(surf, self.result["title"], self.f_title, self.result["color"], center=(W // 2, 130))
        self.text(surf, f"{self.scores[0]}  -  {self.scores[1]}", self.f_score, TEXT, center=(W // 2, 205))
        left, right = ("CPU", "YOU") if not self.two_player else ("P1", "P2")
        self.text(surf, f"{left}  vs  {right}", self.f_s, SUBTEXT, center=(W // 2, 245), shadow=False)
        m = int(self.match_time)
        self.text(surf, f"Longest rally: {self.best_rally}     Time: {m // 60}:{m % 60:02d}", self.f_m, TEXT, center=(W // 2, 275), shadow=False)
        if self.result["record"]:
            self.text(surf, "NEW RALLY RECORD!", self.f_m, YELLOW, center=(W // 2, 300), shadow=False)
        self.draw_items(surf)

    # ---- main loop -----------------------------------------------------
    def run(self):
        while True:
            dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
            self.handle_events()
            self.update(dt)
            self.draw()
            pygame.display.flip()


if __name__ == "__main__":
    PongGame().run()
