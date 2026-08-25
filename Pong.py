#!/usr/bin/env python3
import pygame
import sys
import os
import random

SCREEN_WIDTH = 800
SCREEN_HEIGHT = 500
BALL_SIZE = 20
PADDLE_WIDTH = 12
PADDLE_HEIGHT = 90
PADDLE_SPEED = 8
INITIAL_BALL_SPEED_X = 5
INITIAL_BALL_SPEED_Y = 5

# الألوان (Modern Dark / Catppuccin Theme)
BACKGROUND_COLOR = (24, 24, 37)
WHITE = (205, 214, 244)
ACCENT_COLOR = (137, 180, 250)
ALERT_COLOR = (243, 139, 168)
SUCCESS_COLOR = (166, 227, 161)
BTN_COLOR = (88, 91, 112)
BTN_HOVER_COLOR = (147, 153, 178)

class Ball:
    def __init__(self):
        self.rect = pygame.Rect(SCREEN_WIDTH // 2 - BALL_SIZE // 2, SCREEN_HEIGHT // 2 - BALL_SIZE // 2, BALL_SIZE, BALL_SIZE)
        self.speed_x = INITIAL_BALL_SPEED_X
        self.speed_y = INITIAL_BALL_SPEED_Y
        self.hit_counter = 0  # عداد الضربات المتتالية لزيادة الحماس

    def move(self):
        self.rect.x += self.speed_x
        self.rect.y += self.speed_y

    def check_collision(self, player, opponent):
        # ارتداد من الحوائط العلوية والسفلي
        if self.rect.top <= 0 or self.rect.bottom >= SCREEN_HEIGHT:
            self.speed_y *= -1
        
        # ارتداد من البالات (المضربين)
        if self.rect.colliderect(player.rect) or self.rect.colliderect(opponent.rect):
            self.speed_x *= -1
            self.hit_counter += 1
            
            # اللمسة العبقريّة: زيادة السرعة تدريجياً مع كل ضربة (بحد أقصى للسرعة عشان اللعبة تظل قابلة للتحكم)
            max_limit = 11
            if abs(self.speed_x) < max_limit:
                increment = 0.35
                if self.speed_x > 0:
                    self.speed_x += increment
                else:
                    self.speed_x -= increment
                    
                if self.speed_y > 0:
                    self.speed_y += increment / 2
                else:
                    self.speed_y -= increment / 2

    def reset(self):
        self.rect.x = SCREEN_WIDTH // 2 - BALL_SIZE // 2
        self.rect.y = SCREEN_HEIGHT // 2 - BALL_SIZE // 2
        # إعادة تعيين السرعة للوضع الطبيعي وتغيير الاتجاه مع كل جون
        dir_x = 1 if random.randint(0, 1) == 0 else -1
        dir_y = 1 if random.randint(0, 1) == 0 else -1
        self.speed_x = INITIAL_BALL_SPEED_X * dir_x
        self.speed_y = INITIAL_BALL_SPEED_Y * dir_y
        self.hit_counter = 0  # تصفير عداد الرالي مع كل نقطة جديدة

class Paddle:
    def __init__(self, x, y):
        self.rect = pygame.Rect(x, y, PADDLE_WIDTH, PADDLE_HEIGHT)
        self.speed = 0

    def move(self):
        self.rect.y += self.speed
        if self.rect.top < 0:
            self.rect.top = 0
        if self.rect.bottom > SCREEN_HEIGHT:
            self.rect.bottom = SCREEN_HEIGHT

class PongGame:
    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        pygame.display.set_caption("Helwan Pong - Ultimate Edition")
        self.clock = pygame.time.Clock()
        
        # تفعيل الأيقونة بشكل دقيق ومضمون
        self.setup_icon()

        self.player = Paddle(SCREEN_WIDTH - 25, SCREEN_HEIGHT // 2 - PADDLE_HEIGHT // 2)
        self.opponent = Paddle(15, SCREEN_HEIGHT // 2 - PADDLE_HEIGHT // 2)
        self.ball = Ball()
        
        self.player_score = 0
        self.opponent_score = 0
        
        # أنماط اللعب
        self.game_mode = "POINTS"  # "POINTS" (بحد نقاط 5) أو "TIME" (ماتش بوقته 60 ثانية)
        self.max_points = 5
        self.max_time = 60
        self.time_left = 60
        self.start_ticks = 0
        self.paused_ticks = 0
        self.pause_start_time = 0

        self.state = "MENU"     # MENU, MODE_SELECT, PLAYING, PAUSED, GAMEOVER, ABOUT

        self.font = pygame.font.Font(None, 36)
        self.big_font = pygame.font.Font(None, 48)

    def setup_icon(self):
        try:
            icon_paths = [
                "hel-pong.png", 
                "/usr/share/pixmaps/hel-pong.png", 
                "/usr/share/icons/hicolor/scalable/apps/hel-pong.png",
                os.path.expanduser("~/.local/share/icons/hel-pong.png")
            ]
            for path in icon_paths:
                if os.path.exists(path):
                    icon_surface = pygame.image.load(path)
                    pygame.display.set_icon(icon_surface)
                    break
        except Exception as e:
            print(f"Icon load warning: {e}")

    def handle_events(self):
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            elif event.type == pygame.KEYDOWN:
                if self.state == "PLAYING":
                    if event.key == pygame.K_UP:
                        self.player.speed = -PADDLE_SPEED
                    elif event.key == pygame.K_DOWN:
                        self.player.speed = PADDLE_SPEED
                    elif event.key == pygame.K_p:
                        self.state = "PAUSED"
                        self.pause_start_time = pygame.time.get_ticks()
                elif event.key == pygame.K_RETURN and self.state == "GAMEOVER":
                    self.state = "MENU"
            elif event.type == pygame.KEYUP:
                if self.state == "PLAYING":
                    if event.key in (pygame.K_UP, pygame.K_DOWN):
                        self.player.speed = 0
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self.handle_click(pygame.mouse.get_pos())

    def handle_click(self, pos):
        x, y = pos
        if self.state == "MENU":
            if 300 <= x <= 500:
                if 180 <= y <= 235:
                    self.state = "MODE_SELECT"
                elif 250 <= y <= 305:
                    self.state = "ABOUT"
                elif 320 <= y <= 375:
                    pygame.quit()
                    sys.exit()

        elif self.state == "MODE_SELECT":
            if 300 <= x <= 500:
                if 180 <= y <= 235:
                    self.game_mode = "POINTS"
                    self.start_match()
                elif 250 <= y <= 305:
                    self.game_mode = "TIME"
                    self.start_match()
                elif 320 <= y <= 375:
                    self.state = "MENU"

        elif self.state == "ABOUT":
            if 300 <= x <= 500 and 380 <= y <= 435:
                self.state = "MENU"

        elif self.state == "PAUSED":
            if 300 <= x <= 500:
                if 200 <= y <= 255:  # Resume
                    self.state = "PLAYING"
                    self.paused_ticks += pygame.time.get_ticks() - self.pause_start_time
                elif 270 <= y <= 325:  # Main Menu
                    self.state = "MENU"

    def start_match(self):
        self.player_score = 0
        self.opponent_score = 0
        self.time_left = self.max_time
        self.start_ticks = pygame.time.get_ticks()
        self.paused_ticks = 0
        self.ball.reset()
        self.state = "PLAYING"

    def update(self):
        if self.state != "PLAYING":
            return

        if self.game_mode == "TIME":
            elapsed = (pygame.time.get_ticks() - self.start_ticks - self.paused_ticks) // 1000
            self.time_left = max(0, self.max_time - elapsed)
            if self.time_left == 0:
                self.state = "GAMEOVER"

        self.player.move()
        self.opponent_ai()
        self.ball.move()
        self.ball.check_collision(self.player, self.opponent)

        if self.ball.rect.left <= 0:
            self.player_score += 1
            self.ball.reset()
        if self.ball.rect.right >= SCREEN_WIDTH:
            self.opponent_score += 1
            self.ball.reset()

        if self.game_mode == "POINTS":
            if self.player_score >= self.max_points or self.opponent_score >= self.max_points:
                self.state = "GAMEOVER"

    def opponent_ai(self):
        # جعل الـ AI يتفاعل بديناميكية مع سرعة الكرة المتزايدة ليبقى التحدي قائماً
        if self.opponent.rect.centery < self.ball.rect.centery - 8:
            self.opponent.speed = PADDLE_SPEED
        elif self.opponent.rect.centery > self.ball.rect.centery + 8:
            self.opponent.speed = -PADDLE_SPEED
        else:
            self.opponent.speed = 0
        self.opponent.move()

    def draw(self):
        self.screen.fill(BACKGROUND_COLOR)

        if self.state == "MENU":
            title = self.big_font.render("HELWAN PONG", True, ACCENT_COLOR)
            self.screen.blit(title, title.get_rect(center=(SCREEN_WIDTH//2, 100)))
            
            self.draw_button("Play Game", 180)
            self.draw_button("About", 250)
            self.draw_button("Exit", 320)

        elif self.state == "MODE_SELECT":
            title = self.big_font.render("SELECT MODE", True, ACCENT_COLOR)
            self.screen.blit(title, title.get_rect(center=(SCREEN_WIDTH//2, 100)))
            
            self.draw_button("First to 5 Points", 180)
            self.draw_button("Timed (60s Match)", 250)
            self.draw_button("Back", 320)

        elif self.state == "ABOUT":
            title = self.big_font.render("ABOUT PONG", True, ACCENT_COLOR)
            self.screen.blit(title, title.get_rect(center=(SCREEN_WIDTH//2, 70)))
            
            d1 = self.font.render("Helwan Pong - Ultimate Edition", True, WHITE)
            d2 = self.font.render("Designed for Helwan Linux Environment", True, SUCCESS_COLOR)
            d3 = self.font.render("Classic arcade action with progressive ball speed.", True, (180, 190, 210))
            
            self.screen.blit(d1, d1.get_rect(center=(SCREEN_WIDTH//2, 180)))
            self.screen.blit(d2, d2.get_rect(center=(SCREEN_WIDTH//2, 230)))
            self.screen.blit(d3, d3.get_rect(center=(SCREEN_WIDTH//2, 280)))

            self.draw_button("Back", 380)

        elif self.state in ["PLAYING", "PAUSED"]:
            pygame.draw.rect(self.screen, WHITE, self.player.rect, border_radius=4)
            pygame.draw.rect(self.screen, WHITE, self.opponent.rect, border_radius=4)
            
            # تلوين الكرة بلون مميز لو الـ Rally سخن والسرعة علت!
            ball_col = ALERT_COLOR if self.ball.hit_counter > 4 else ACCENT_COLOR
            pygame.draw.ellipse(self.screen, ball_col, self.ball.rect)
            
            for i in range(0, SCREEN_HEIGHT, 25):
                pygame.draw.rect(self.screen, (60, 64, 100), (SCREEN_WIDTH // 2 - 1, i, 2, 12))

            p_text = self.font.render(str(self.player_score), True, WHITE)
            o_text = self.font.render(str(self.opponent_score), True, WHITE)
            self.screen.blit(p_text, (SCREEN_WIDTH // 2 + 30, 20))
            self.screen.blit(o_text, (SCREEN_WIDTH // 2 - 50, 20))

            if self.game_mode == "TIME":
                time_text = self.font.render(f"Time: {self.time_left}s", True, ALERT_COLOR if self.time_left < 15 else WHITE)
                self.screen.blit(time_text, (40, 20))
            else:
                mode_text = self.font.render("Target: 5 Pts", True, ACCENT_COLOR)
                self.screen.blit(mode_text, (40, 20))

            self.draw_small_button("Pause", SCREEN_WIDTH - 90, 15, 75, 30)

            if self.state == "PAUSED":
                overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
                overlay.fill((0, 0, 0, 180))
                self.screen.blit(overlay, (0, 0))
                
                pause_title = self.big_font.render("GAME PAUSED", True, ACCENT_COLOR)
                self.screen.blit(pause_title, pause_title.get_rect(center=(SCREEN_WIDTH//2, 120)))
                
                self.draw_button("Resume", 200)
                self.draw_button("Main Menu", 270)

        elif self.state == "GAMEOVER":
            is_win = (self.player_score > self.opponent_score) if self.game_mode == "POINTS" else (self.player_score >= self.opponent_score and self.player_score != self.opponent_score)
            msg = "VICTORY! 🔥" if is_win else "GAME OVER! 💀"
            col = SUCCESS_COLOR if is_win else ALERT_COLOR
            
            t = self.big_font.render(msg, True, col)
            s = self.font.render(f"Final Score -> You: {self.player_score} | AI: {self.opponent_score}", True, WHITE)
            r = self.font.render("Press ENTER to return to Menu", True, ACCENT_COLOR)
            
            self.screen.blit(t, t.get_rect(center=(SCREEN_WIDTH//2, 150)))
            self.screen.blit(s, s.get_rect(center=(SCREEN_WIDTH//2, 230)))
            self.screen.blit(r, r.get_rect(center=(SCREEN_WIDTH//2, 310)))

    def draw_button(self, text, y_pos):
        rect = pygame.Rect(300, y_pos, 200, 48)
        mouse_pos = pygame.mouse.get_pos()
        is_hover = rect.collidepoint(mouse_pos)
        
        pygame.draw.rect(self.screen, BTN_HOVER_COLOR if is_hover else BTN_COLOR, rect, border_radius=8)
        t = self.font.render(text, True, (255, 255, 255))
        self.screen.blit(t, t.get_rect(center=rect.center))

    def draw_small_button(self, text, x, y, w, h):
        rect = pygame.Rect(x, y, w, h)
        mouse_pos = pygame.mouse.get_pos()
        is_hover = rect.collidepoint(mouse_pos)
        
        pygame.draw.rect(self.screen, BTN_HOVER_COLOR if is_hover else BTN_COLOR, rect, border_radius=6)
        small_font = pygame.font.Font(None, 24)
        t = small_font.render(text, True, (255, 255, 255))
        self.screen.blit(t, t.get_rect(center=rect.center))

    def run(self):
        while True:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    pygame.quit()
                    sys.exit()
                elif event.type == pygame.KEYDOWN:
                    if self.state == "PLAYING":
                        if event.key == pygame.K_UP:
                            self.player.speed = -PADDLE_SPEED
                        elif event.key == pygame.K_DOWN:
                            self.player.speed = PADDLE_SPEED
                        elif event.key == pygame.K_p:
                            self.state = "PAUSED"
                            self.pause_start_time = pygame.time.get_ticks()
                    elif event.key == pygame.K_RETURN and self.state == "GAMEOVER":
                        self.state = "MENU"
                elif event.type == pygame.KEYUP:
                    if self.state == "PLAYING":
                        if event.key in (pygame.K_UP, pygame.K_DOWN):
                            self.player.speed = 0
                elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    pos = pygame.mouse.get_pos()
                    if self.state == "PLAYING" and SCREEN_WIDTH - 90 <= pos[0] <= SCREEN_WIDTH - 15 and 15 <= pos[1] <= 45:
                        self.state = "PAUSED"
                        self.pause_start_time = pygame.time.get_ticks()
                    else:
                        self.handle_click(pos)

            self.update()
            self.draw()
            pygame.display.flip()
            self.clock.tick(60)

if __name__ == "__main__":
    game = PongGame()
    game.run()
