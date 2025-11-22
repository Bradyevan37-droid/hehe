"""
Ready-Player-One inspired mini-game (prototype)
- Python 3.8+
- pygame required
- Save as rpo_game.py and run: python rpo_game.py

Controls:
 - Move: WASD or Arrow keys
 - Dash / boost: SPACE
 - Toggle debug: D
 - Quit: ESC or window close

Gameplay:
 - Collect glowing orbs. Collect required_orbs to open portal.
 - Avoid enemies. You have limited lives.
 - Enter portal to go to next level (more enemies).
"""
import math
import random
import sys
import time
from collections import deque

import pygame

# Optional: if numpy is installed, use it for particle vectors; otherwise fall back.
try:
    import numpy as np
    HAVE_NUMPY = True
except Exception:
    HAVE_NUMPY = False

pygame.init()
WIDTH, HEIGHT = 1200, 700
SCREEN = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("Neon Quest — Ready-Player-One Inspired")
CLOCK = pygame.time.Clock()
FPS = 144

# Colors (neon palette)
BG = (8, 8, 16)
NEON_PINK = (255, 65, 140)
NEON_CYAN = (30, 230, 255)
NEON_YELLOW = (255, 230, 90)
NEON_PURPLE = (160, 80, 240)
WHITE = (255, 255, 255)
DARK = (20, 20, 30)

FONT = pygame.font.SysFont("dejavusans", 18)
BIG_FONT = pygame.font.SysFont("dejavusans", 36)

# Gameplay constants
PLAYER_SPEED = 340.0  # pixels / second
PLAYER_RADIUS = 18
PLAYER_DASH_SPEED = 700.0
PLAYER_DASH_TIME = 0.16
PLAYER_DASH_COOLDOWN = 1.0
INVULNERABLE_TIME = 1.2  # after hit
INITIAL_LIVES = 3

ORBS_PER_LEVEL = 5

ENEMY_RADIUS = 16
ENEMY_BASE_SPEED = 120.0
ENEMY_CHASE_RANGE = 240

PARTICLE_POOL = 300

# --- Utility helpers ---


def length(vx, vy):
    return math.hypot(vx, vy)


def clamp(n, a, b):
    return max(a, min(b, n))


def lerp(a, b, t):
    return a + (b - a) * t


# --- Particles ---


class Particle:
    __slots__ = ("x", "y", "vx", "vy", "life", "max_life", "size", "color")

    def __init__(self):
        self.x = self.y = self.vx = self.vy = 0.0
        self.life = 0.0
        self.max_life = 1.0
        self.size = 2
        self.color = NEON_CYAN

    def emit(self, x, y, vx, vy, life, size, color):
        self.x = x
        self.y = y
        self.vx = vx
        self.vy = vy
        self.life = life
        self.max_life = life
        self.size = size
        self.color = color

    def update(self, dt):
        if self.life <= 0:
            return
        self.life -= dt
        if self.life > 0:
            self.x += self.vx * dt
            self.y += self.vy * dt


class ParticleSystem:
    def __init__(self, max_particles=PARTICLE_POOL):
        self.particles = [Particle() for _ in range(max_particles)]
        self.idx = 0
        self.max = max_particles

    def spawn(self, x, y, count=8, speed=120, color=NEON_CYAN, size=2, life=0.6):
        for i in range(count):
            p = self.particles[self.idx]
            angle = random.random() * math.tau
            if HAVE_NUMPY:
                mag = np.random.normal(loc=speed, scale=speed * 0.35)
            else:
                mag = random.uniform(speed * 0.5, speed * 1.2)
            vx = math.cos(angle) * mag
            vy = math.sin(angle) * mag
            p.emit(x, y, vx, vy, life * random.uniform(0.7, 1.0), max(1, int(size * random.uniform(0.6, 1.6))), color)
            self.idx = (self.idx + 1) % self.max

    def update(self, dt):
        for p in self.particles:
            if p.life > 0:
                p.update(dt)

    def draw(self, surf):
        for p in self.particles:
            if p.life > 0:
                alpha = clamp(p.life / p.max_life, 0.0, 1.0)
                c = (int(p.color[0] * alpha + 10 * (1 - alpha)),
                     int(p.color[1] * alpha + 10 * (1 - alpha)),
                     int(p.color[2] * alpha + 10 * (1 - alpha)))
                s = max(1, int(p.size * alpha))
                pygame.draw.circle(surf, c, (int(p.x), int(p.y)), s)


# --- Game Entities ---


class Player:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.vx = 0.0
        self.vy = 0.0
        self.radius = PLAYER_RADIUS
        self.color = NEON_PINK
        self.dash_timer = 0.0
        self.dash_cooldown = 0.0
        self.invuln = 0.0
        self.lives = INITIAL_LIVES
        self.score = 0
        self.angle = 0.0

    def update(self, dt, keys):
        # Movement input
        dx = 0
        dy = 0
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            dy -= 1
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            dy += 1
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            dx -= 1
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            dx += 1
        norm = math.hypot(dx, dy)
        speed = PLAYER_SPEED
        if self.dash_timer > 0:
            speed = PLAYER_DASH_SPEED
        if norm > 0:
            dx /= norm
            dy /= norm
            self.vx = dx * speed
            self.vy = dy * speed
        else:
            # slight damping
            self.vx = lerp(self.vx, 0, min(1, dt * 8))
            self.vy = lerp(self.vy, 0, min(1, dt * 8))

        # Apply movement
        self.x += self.vx * dt
        self.y += self.vy * dt

        # Clamp to screen with margin
        margin = 8
        self.x = clamp(self.x, margin + self.radius, WIDTH - margin - self.radius)
        self.y = clamp(self.y, margin + self.radius, HEIGHT - margin - self.radius)

        # timers
        if self.dash_timer > 0:
            self.dash_timer -= dt
            if self.dash_timer <= 0:
                self.dash_timer = 0.0
                self.dash_cooldown = PLAYER_DASH_COOLDOWN
        if self.dash_cooldown > 0:
            self.dash_cooldown -= dt
            if self.dash_cooldown <= 0:
                self.dash_cooldown = 0.0
        if self.invuln > 0:
            self.invuln -= dt
            if self.invuln < 0:
                self.invuln = 0.0

    def start_dash(self):
        if self.dash_timer <= 0 and self.dash_cooldown <= 0:
            self.dash_timer = PLAYER_DASH_TIME

    def hit(self):
        if self.invuln <= 0:
            self.lives -= 1
            self.invuln = INVULNERABLE_TIME
            return True
        return False

    def draw(self, surf, mouse_pos):
        # Facing angle toward mouse for style
        dx = mouse_pos[0] - self.x
        dy = mouse_pos[1] - self.y
        self.angle = math.atan2(dy, dx)

        # Glow
        glow_surf = pygame.Surface((self.radius * 6, self.radius * 6), pygame.SRCALPHA)
        for i in range(5, 0, -1):
            alpha = int(40 * (i / 5))
            color = (*NEON_PINK[:3], alpha)
            pygame.draw.circle(glow_surf, color, (glow_surf.get_width() // 2, glow_surf.get_height() // 2),
                               int(self.radius * 1.3 * i))
        surf.blit(glow_surf, (self.x - glow_surf.get_width() // 2, self.y - glow_surf.get_height() // 2), special_flags=pygame.BLEND_ADD)

        # Body
        main_color = NEON_PINK if self.invuln <= 0 or (int(time.time() * 10) % 2 == 0) else NEON_CYAN
        pygame.draw.circle(surf, main_color, (int(self.x), int(self.y)), self.radius)
        # eye / visor
        ex = int(self.x + math.cos(self.angle) * (self.radius * 0.5))
        ey = int(self.y + math.sin(self.angle) * (self.radius * 0.5))
        pygame.draw.circle(surf, NEON_CYAN, (ex, ey), int(self.radius * 0.35))

        # ring
        pygame.draw.circle(surf, DARK, (int(self.x), int(self.y)), self.radius, 2)


class Orb:
    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.radius = 10
        self.color = NEON_CYAN
        self.tw = random.random() * math.tau

    def update(self, dt):
        self.tw += dt * 3.0

    def draw(self, surf):
        # pulsing orb and ring
        pulse = 1.0 + 0.08 * math.sin(self.tw)
        r = int(self.radius * pulse)
        glow = pygame.Surface((r * 6, r * 6), pygame.SRCALPHA)
        for i in range(4, 0, -1):
            a = int(40 * (i / 4))
            c = (*self.color[:3], a)
            pygame.draw.circle(glow, c, (glow.get_width() // 2, glow.get_height() // 2), r * i)
        surf.blit(glow, (self.x - glow.get_width() // 2, self.y - glow.get_height() // 2), special_flags=pygame.BLEND_ADD)
        pygame.draw.circle(surf, WHITE, (int(self.x), int(self.y)), r // 2)


class Enemy:
    def __init__(self, x, y, speed=ENEMY_BASE_SPEED):
        self.x = x
        self.y = y
        self.radius = ENEMY_RADIUS
        self.speed = speed
        self.dir = random.random() * math.tau
        self.change_timer = random.uniform(1.0, 2.5)
        self.state = "patrol"  # patrol or chase
        self.color = NEON_YELLOW

    def update(self, dt, player):
        # Determine distance to player
        dx = player.x - self.x
        dy = player.y - self.y
        dist = math.hypot(dx, dy)
        if dist < ENEMY_CHASE_RANGE:
            self.state = "chase"
        else:
            self.state = "patrol"

        if self.state == "chase":
            if dist > 1:
                nx = dx / dist
                ny = dy / dist
                self.x += nx * self.speed * dt
                self.y += ny * self.speed * dt
        else:
            # simple roam
            self.change_timer -= dt
            if self.change_timer <= 0:
                self.change_timer = random.uniform(0.8, 2.5)
                self.dir = random.random() * math.tau
            self.x += math.cos(self.dir) * self.speed * 0.55 * dt
            self.y += math.sin(self.dir) * self.speed * 0.55 * dt

        # keep on screen
        margin = 16
        self.x = clamp(self.x, margin + self.radius, WIDTH - margin - self.radius)
        self.y = clamp(self.y, margin + self.radius, HEIGHT - margin - self.radius)

    def draw(self, surf):
        # glowing triangle-like enemy
        pts = []
        for i in range(3):
            a = self.dir + i * (math.tau / 3)
            rx = self.x + math.cos(a) * self.radius
            ry = self.y + math.sin(a) * self.radius
            pts.append((rx, ry))
        glow = pygame.Surface((self.radius * 6, self.radius * 6), pygame.SRCALPHA)
        for i in range(4, 0, -1):
            a = int(30 * (i / 4))
            c = (*self.color[:3], a)
            pygame.draw.polygon(glow, c, [(p[0] - self.x + glow.get_width() // 2, p[1] - self.y + glow.get_height() // 2) for p in pts])
        surf.blit(glow, (self.x - glow.get_width() // 2, self.y - glow.get_height() // 2), special_flags=pygame.BLEND_ADD)
        pygame.draw.polygon(surf, self.color, pts)
        pygame.draw.polygon(surf, DARK, pts, 2)


class Portal:
    def __init__(self, x, y, required):
        self.x = x
        self.y = y
        self.radius = 28
        self.required = required
        self.open = False
        self.tw = 0.0

    def update(self, dt, collected):
        self.tw += dt * 2.0
        if collected >= self.required:
            self.open = True

    def draw(self, surf):
        # portal ring
        t = (math.sin(self.tw) + 1) / 2
        a = int(120 + 120 * t) if self.open else 90
        color = (NEON_PURPLE[0], NEON_PURPLE[1], NEON_PURPLE[2], a)
        ring = pygame.Surface((self.radius * 6, self.radius * 6), pygame.SRCALPHA)
        for i in range(6, 0, -1):
            alpha = int(a * (i / 6))
            c = (*NEON_PURPLE[:3], alpha)
            pygame.draw.circle(ring, c, (ring.get_width() // 2, ring.get_height() // 2), int(self.radius * (1.0 + i * 0.12)))
        surf.blit(ring, (self.x - ring.get_width() // 2, self.y - ring.get_height() // 2), special_flags=pygame.BLEND_ADD)
        # inner swirl / indicator
        inner = pygame.Surface((self.radius * 2, self.radius * 2), pygame.SRCALPHA)
        for i in range(6):
            angle = self.tw * 2 + i * (math.tau / 6)
            sx = self.radius + math.cos(angle) * (self.radius * 0.45)
            sy = self.radius + math.sin(angle) * (self.radius * 0.45)
            pygame.draw.circle(inner, NEON_CYAN if self.open else NEON_YELLOW, (int(sx), int(sy)), 4)
        surf.blit(inner, (self.x - inner.get_width() // 2, self.y - inner.get_height() // 2), special_flags=pygame.BLEND_ADD)


# --- Level management ---


def spawn_orbs(n, margin=100):
    arr = []
    for i in range(n):
        x = random.randint(margin, WIDTH - margin)
        y = random.randint(margin, HEIGHT - margin)
        arr.append(Orb(x, y))
    return arr


def spawn_enemies(n, level):
    arr = []
    for i in range(n):
        x = random.randint(80, WIDTH - 80)
        y = random.randint(80, HEIGHT - 80)
        speed = ENEMY_BASE_SPEED + level * 18 + random.uniform(-20, 40)
        arr.append(Enemy(x, y, speed=speed))
    return arr


class GameState:
    def __init__(self):
        self.level = 1
        self.required_orbs = ORBS_PER_LEVEL
        self.player = Player(WIDTH // 2, HEIGHT // 2)
        self.orbs = spawn_orbs(self.required_orbs)
        self.enemies = spawn_enemies(2 + self.level, self.level)
        self.portal = Portal(WIDTH - 140, HEIGHT // 2, self.required_orbs)
        self.collected = 0
        self.particles = ParticleSystem()
        self.last_orb_collect_sound = 0.0
        self.debug = False
        self.game_over = False
        self.level_transition = 0.0  # time left in transition animation

    def update(self, dt, keys, mouse):
        if self.game_over:
            return

        self.player.update(dt, keys)
        if keys[pygame.K_SPACE]:
            self.player.start_dash()

        for orb in self.orbs:
            orb.update(dt)

        for e in self.enemies:
            e.update(dt, self.player)

        self.portal.update(dt, self.collected)

        # Check orb collection
        for orb in list(self.orbs):
            if math.hypot(self.player.x - orb.x, self.player.y - orb.y) < (self.player.radius + orb.radius):
                self.orbs.remove(orb)
                self.collected += 1
                self.player.score += 250
                # spawn particles
                self.particles.spawn(orb.x, orb.y, count=18, speed=220, color=NEON_CYAN, size=3, life=0.8)
                self.last_orb_collect_sound = time.time()

        # Check enemy collisions
        for e in self.enemies:
            if math.hypot(self.player.x - e.x, self.player.y - e.y) < (self.player.radius + e.radius):
                # if player is invulnerable, ignore
                if self.player.invuln <= 0:
                    died = self.player.hit()
                    if died:
                        self.particles.spawn(self.player.x, self.player.y, count=40, speed=300, color=NEON_PINK, size=4, life=1.1)
                    if self.player.lives <= 0:
                        self.game_over = True

        # Portal entry
        if self.portal.open:
            if math.hypot(self.player.x - self.portal.x, self.player.y - self.portal.y) < (self.portal.radius + self.player.radius - 6):
                # advance to next level
                self.level += 1
                self.level_transition = 0.8
                self.player.score += 1000 * self.level
                self.player.x = WIDTH // 2
                self.player.y = HEIGHT // 2
                self.collected = 0
                self.required_orbs = ORBS_PER_LEVEL + (self.level - 1) * 2
                self.orbs = spawn_orbs(self.required_orbs)
                self.enemies = spawn_enemies(2 + self.level, self.level)
                self.portal = Portal(random.randint(120, WIDTH - 120), random.randint(120, HEIGHT - 120), self.required_orbs)

        # particle update
        self.particles.update(dt)

    def draw(self, surf, mouse_pos):
        # background grid / neon skyline
        surf.fill(BG)
        # subtle grid
        grid_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        step = 48
        for gx in range(0, WIDTH, step):
            alpha = int(8 + 12 * math.sin((gx + time.time() * 40) * 0.02))
            pygame.draw.line(grid_surf, (10, 10, 20, alpha), (gx, 0), (gx, HEIGHT))
        for gy in range(0, HEIGHT, step):
            alpha = int(8 + 12 * math.cos((gy + time.time() * 40) * 0.02))
            pygame.draw.line(grid_surf, (10, 10, 20, alpha), (0, gy), (WIDTH, gy))
        surf.blit(grid_surf, (0, 0))

        # draw portal (beneath)
        self.portal.draw(surf)

        # draw orbs
        for orb in self.orbs:
            orb.draw(surf)

        # draw enemies
        for e in self.enemies:
            e.draw(surf)

        # draw player
        self.player.draw(surf, mouse_pos)

        # draw particles on top
        self.particles.draw(surf)

        # HUD
        hud = FONT.render(f"Score: {self.player.score}   Lives: {self.player.lives}   Level: {self.level}   Orbs: {self.collected}/{self.required_orbs}", True, WHITE)
        surf.blit(hud, (14, 12))

        fps_text = FONT.render(f"FPS: {int(CLOCK.get_fps())}", True, WHITE)
        surf.blit(fps_text, (WIDTH - 96, 12))

        if self.portal.open:
            txt = FONT.render("Portal OPEN — ENTER TO ADVANCE", True, NEON_PURPLE)
            surf.blit(txt, (WIDTH // 2 - txt.get_width() // 2, 12))

        if self.debug:
            dbg = FONT.render(f"Player: ({int(self.player.x)},{int(self.player.y)})  Enemies: {len(self.enemies)}  Orbs: {len(self.orbs)}", True, NEON_YELLOW)
            surf.blit(dbg, (14, 34))

        if self.game_over:
            go = BIG_FONT.render("GAME OVER — Press R to Restart", True, NEON_PINK)
            surf.blit(go, (WIDTH // 2 - go.get_width() // 2, HEIGHT // 2 - go.get_height() // 2))

        # Level transition flash
        if self.level_transition > 0:
            a = int(255 * (self.level_transition / 0.8))
            overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            overlay.fill((NEON_PURPLE[0], NEON_PURPLE[1], NEON_PURPLE[2], a))
            surf.blit(overlay, (0, 0))
            self.level_transition = max(0, self.level_transition - (1.0 / FPS))


# --- Main loop ---


def main():
    gs = GameState()
    running = True
    last_time = pygame.time.get_ticks() / 1000.0

    while running:
        now = pygame.time.get_ticks() / 1000.0
        dt = now - last_time
        last_time = now
        if dt > 0.05:
            dt = 0.05  # clamp for big hiccups

        keys = pygame.key.get_pressed()
        mouse = pygame.mouse.get_pos()

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
                break
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                    break
                if event.key == pygame.K_r:
                    gs = GameState()
                if event.key == pygame.K_d:
                    gs.debug = not gs.debug
                if event.key == pygame.K_SPACE:
                    gs.player.start_dash()
                if event.key == pygame.K_p:
                    # cheat: spawn orb
                    gs.orbs.append(Orb(random.randint(120, WIDTH - 120), random.randint(120, HEIGHT - 120)))
            if event.type == pygame.MOUSEBUTTONDOWN:
                if event.button == 1:
                    # left-click: small burst
                    gs.particles.spawn(mouse[0], mouse[1], count=14, speed=240, color=NEON_PINK, size=2)

        if not gs.game_over:
            gs.update(dt, keys, mouse)

        # draw
        gs.draw(SCREEN, mouse)

        # small crosshair / cursor
        pygame.draw.circle(SCREEN, NEON_CYAN, mouse, 4, 1)

        pygame.display.flip()
        CLOCK.tick(FPS)

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
