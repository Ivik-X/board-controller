#!/usr/bin/env python3
"""
Шашки — умная доска + pygame.
Запуск:
    python checkers.py              # без физической доски
    python checkers.py COM3         # с физической доской
    python checkers.py COM3 --debug # сразу с отладкой
"""

import sys, math, time, threading, random
from typing import Optional

import pygame
import pygame.gfxdraw

try:
    from chess_board import SmartChessBoard
    BOARD_LIB_OK = True
except ImportError:
    BOARD_LIB_OK = False

# ═══════════════════════════════════════════════════════════════════════════════
#  ШРИФТЫ
# ═══════════════════════════════════════════════════════════════════════════════

def find_unicode_font(size, bold=False):
    for name in [
        "arial unicode ms", "helveticaneue", "helvetica", "arial",
        "segoeui", "arial", "dejavusans", "freesans", "liberationsans", "ubuntu", "notosans"
    ]:
        try:
            f = pygame.font.SysFont(name, size, bold=bold)
            if f.render("Тест", True, (255,255,255)).get_width() > 10:
                return f
        except Exception:
            continue
    return pygame.font.SysFont(None, size, bold=bold)

def find_mono_font(size, bold=False):
    for name in ["menlo", "monaco", "consolas", "couriernew", "dejavusansmono", "liberationmono", "ubuntumono", "courier"]:
        try:
            return pygame.font.SysFont(name, size, bold=bold)
        except Exception:
            continue
    return pygame.font.SysFont(None, size, bold=bold)

ICON = {
    "new":   ">> Новая игра",
    "undo":  "<- Отменить",
    "debug": "## Отладка",
    "reset": "!! Сброс",
    "quit":  "XX Выход",
    "play":  ">",
    "think": "...",
    "wait":  "~",
    "error": "!",
    "king":  "K",
    "online":  "ON",
    "offline": "OFF",
}

# ═══════════════════════════════════════════════════════════════════════════════
#  КОНСТАНТЫ
# ═══════════════════════════════════════════════════════════════════════════════

WIN_W, WIN_H = 1200, 780
FPS          = 60
TITLE        = "Шашки — Умная доска"
TITLE_BAR_H  = 34

BOARD_X  = 60
BOARD_Y  = 60
CELL     = 80
BOARD_PX = CELL * 8

PANEL_X  = BOARD_X + BOARD_PX + 40
PANEL_W  = WIN_W - PANEL_X - 20

PANEL_Y_LOG = 310
LOG_H       = WIN_H - PANEL_Y_LOG - 195

DBG_W     = 960
DBG_H     = 760
DBG_CELL  = 36
DBG_BOARD = DBG_CELL * 8

# Физическая доска: A1 (левый нижний угол) белая -> тёмные клетки имеют чётную сумму r+c.
PLAYABLE_CELL_PARITY = 0

C = {
    "bg":           (15,  17,  26),
    "panel":        (22,  27,  45),
    "panel_border": (40,  55,  90),
    "cell_dark":    (42,  80,  22),
    "cell_light":   (140, 188, 100),
    "border":       (20,  40,  10),
    "sel":          (245, 166,  35),
    "move":         (78,  204, 163),
    "capture":      (233,  69,  96),
    "ai_from":      (168,  85, 247),
    "ai_to":        (124,  58, 237),
    "error_flash":  (200,   0,   0),
    "w_fill":       (240, 237, 227),
    "w_border":     (180, 160, 130),
    "w_shine":      (255, 255, 255),
    "b_fill":       (45,   45,  55),
    "b_border":     (15,   15,  20),
    "b_shine":      (90,   90, 110),
    "king":         (255, 215,   0),
    "text":         (234, 234, 234),
    "text_dim":     (130, 130, 155),
    "accent":       (78,  204, 163),
    "warning":      (245, 166,  35),
    "ai_color":     (168,  85, 247),
    "error":        (233,  69,  96),
    "success":      (78,  204, 163),
    "btn_new":      (30,  100,  70),
    "btn_undo":     (50,   80, 140),
    "btn_quit":     (100,  30,  30),
    "btn_hover":    (60,  170, 120),
    "btn_debug":    (55,   55, 100),
    "btn_small":    (60,   75, 120),
    "dbg_bg":       (10,  12,  20),
    "dbg_panel":    (18,  22,  38),
    "dbg_border":   (35,  50,  80),
    "dbg_header":   (25,  33,  58),
    "dbg_tx":       (100, 200, 100),
    "dbg_rx":       (100, 150, 255),
    "dbg_sys":      (200, 200,  80),
    "dbg_err":      (255,  80,  80),
    "dbg_dbg":      (130, 130, 130),
    "dbg_raw":      (255, 180,  50),
    "dbg_stable":   (100, 220, 140),
    "dbg_diff":     (255,  80,  80),
    "dbg_piece_w":  (230, 225, 210),
    "dbg_piece_b":  (80,  80,  95),
}

LED = {
    "piece":   (0,   50, 200),
    "w_king":  (255, 170,  20),
    "b_king":  (220,  40, 220),
    "move":    (0,  180,  50),
    "capture": (200,  30,   0),
    "lifted":  (200, 120,   0),
    "ai":      (150,   0, 200),
    "error":   (255,   0,   0),
}

# ═══════════════════════════════════════════════════════════════════════════════
#  МАППИНГ КООРДИНАТ ФИЗИЧЕСКОЙ ДОСКИ
# ═══════════════════════════════════════════════════════════════════════════════

# НАСТРОЙКА: если доска физически повёрнута/отражена — меняй эти параметры.
# mirror_x=True  — зеркалить по горизонтали (столбцы справа налево)
# mirror_y=False — зеркалить по вертикали   (строки снизу вверх)
PHYS_MIRROR_X = True
PHYS_MIRROR_Y = False

def logical_to_phys_idx(row: int, col: int) -> int:
    """
    Переводит логические координаты (row, col) шашечной доски
    в индекс физической матрицы 8×8 (0..63).
    Учитывает зеркалирование.
    """
    r = row
    c = col
    if PHYS_MIRROR_X:
        c = 7 - c
    if PHYS_MIRROR_Y:
        r = 7 - r
    return r * 8 + c

def phys_idx_to_logical(idx: int):
    """
    Обратный маппинг: физический индекс → (row, col) логической доски.
    """
    r = idx // 8
    c = idx % 8
    if PHYS_MIRROR_X:
        c = 7 - c
    if PHYS_MIRROR_Y:
        r = 7 - r
    return r, c

def board_to_phys_matrix(board):
    """
    Логическая доска → физическая матрица 8×8 (с учётом маппинга).
    phys[r][c] = 1 если там есть фигура в физических координатах.
    """
    phys = [[0]*8 for _ in range(8)]
    for lr in range(8):
        for lc in range(8):
            if board[lr][lc] != EMPTY:
                idx = logical_to_phys_idx(lr, lc)
                pr, pc = idx // 8, idx % 8
                phys[pr][pc] = 1
    return phys

def phys_matrix_to_logical_presence(phys_matrix):
    """
    Физическая матрица → множество логических клеток где есть фигура.
    Возвращает set of (logical_row, logical_col).
    """
    present = set()
    for pr in range(8):
        for pc in range(8):
            if phys_matrix[pr][pc] == 1:
                lr, lc = phys_idx_to_logical(pr * 8 + pc)
                present.add((lr, lc))
    return present

def board_to_phys_str(board) -> str:
    """Логическая доска → 64-символьная строка физического состояния."""
    result = ['0'] * 64
    for lr in range(8):
        for lc in range(8):
            if board[lr][lc] != EMPTY:
                idx = logical_to_phys_idx(lr, lc)
                result[idx] = '1'
    return ''.join(result)

def is_playable_cell(row: int, col: int) -> bool:
    return (row + col) % 2 == PLAYABLE_CELL_PARITY

def update_debug_layout(screen_w: int):
    global DBG_W, DBG_CELL, DBG_BOARD
    max_dbg_w = max(260, screen_w - WIN_W - 40)
    DBG_W = min(960, max_dbg_w)
    DBG_CELL = max(18, min(36, (DBG_W - 20) // 24))
    DBG_BOARD = DBG_CELL * 8

# ═══════════════════════════════════════════════════════════════════════════════
#  ЛОГИКА ШАШЕК
# ═══════════════════════════════════════════════════════════════════════════════

EMPTY  = 0
W_MAN  = 1
W_KING = 2
B_MAN  = 3
B_KING = 4
PLAYER = 1
AI     = 2

def is_white(p): return p in (W_MAN, W_KING)
def is_black(p): return p in (B_MAN, B_KING)
def is_king(p):  return p in (W_KING, B_KING)

def make_board():
    b = [[EMPTY]*8 for _ in range(8)]
    for r in range(8):
        for c in range(8):
            if is_playable_cell(r, c):
                if r < 3:   b[r][c] = B_MAN
                elif r > 4: b[r][c] = W_MAN
    return b

def get_captures(board, row, col):
    piece = board[row][col]
    if piece == EMPTY: return []
    enemy = is_black if is_white(piece) else is_white
    res = []
    if is_king(piece):
        for dr, dc in ((-1,-1),(-1,1),(1,-1),(1,1)):
            r, c = row+dr, col+dc
            while 0 <= r < 8 and 0 <= c < 8:
                if enemy(board[r][c]):
                    er, ec = r, c
                    r2, c2 = er+dr, ec+dc
                    while 0 <= r2 < 8 and 0 <= c2 < 8:
                        if board[r2][c2] == EMPTY:
                            res.append((r2, c2, er, ec))
                        else: break
                        r2 += dr; c2 += dc
                    break
                elif board[r][c] != EMPTY: break
                r += dr; c += dc
    else:
        for dr, dc in ((-1,-1),(-1,1),(1,-1),(1,1)):
            mr, mc = row+dr,   col+dc
            tr, tc = row+2*dr, col+2*dc
            if 0<=mr<8 and 0<=mc<8 and 0<=tr<8 and 0<=tc<8:
                if enemy(board[mr][mc]) and board[tr][tc] == EMPTY:
                    res.append((tr, tc, mr, mc))
    return res

def get_moves(board, row, col):
    piece = board[row][col]
    if piece == EMPTY: return []
    res = []
    if is_king(piece):
        for dr, dc in ((-1,-1),(-1,1),(1,-1),(1,1)):
            r, c = row+dr, col+dc
            while 0 <= r < 8 and 0 <= c < 8:
                if board[r][c] == EMPTY: res.append((r, c))
                else: break
                r += dr; c += dc
    else:
        dirs = [(-1,-1),(-1,1)] if piece == W_MAN else [(1,-1),(1,1)]
        for dr, dc in dirs:
            r, c = row+dr, col+dc
            if 0<=r<8 and 0<=c<8 and board[r][c] == EMPTY:
                res.append((r, c))
    return res

def all_captures(board, player):
    chk = is_white if player == PLAYER else is_black
    out = []
    for r in range(8):
        for c in range(8):
            if chk(board[r][c]):
                for cap in get_captures(board, r, c):
                    out.append((r, c, cap))
    return out

def all_moves(board, player):
    chk = is_white if player == PLAYER else is_black
    out = []
    for r in range(8):
        for c in range(8):
            if chk(board[r][c]):
                for mv in get_moves(board, r, c):
                    out.append((r, c, mv))
    return out

def apply_move(board, fr, fc, tr, tc, cap=None):
    b = [row[:] for row in board]
    b[tr][tc] = b[fr][fc]; b[fr][fc] = EMPTY
    if cap: b[cap[0]][cap[1]] = EMPTY
    if b[tr][tc] == W_MAN and tr == 0:   b[tr][tc] = W_KING
    elif b[tr][tc] == B_MAN and tr == 7: b[tr][tc] = B_KING
    return b

def collect_chains(board, row, col, visited=None):
    if visited is None: visited = set()
    caps = [(tr,tc,cr,cc) for tr,tc,cr,cc in get_captures(board,row,col)
            if (cr,cc) not in visited]
    if not caps: return [[]]
    result = []
    for tr,tc,cr,cc in caps:
        nb = apply_move(board, row, col, tr, tc, (cr,cc))
        for chain in collect_chains(nb, tr, tc, visited | {(cr,cc)}):
            result.append([(tr,tc,cr,cc)] + chain)
    return result

def legal_moves(board, player):
    caps = all_captures(board, player)
    if caps:
        seen, res = set(), []
        for fr,fc,_ in caps:
            for chain in collect_chains(board, fr, fc):
                if chain:
                    key = (fr, fc, tuple((s[0],s[1]) for s in chain))
                    if key not in seen:
                        seen.add(key)
                        res.append((fr, fc, chain))
        return res
    res = []
    for fr,fc,(tr,tc) in all_moves(board, player):
        res.append((fr, fc, [(tr,tc,None,None)]))
    return res

def apply_sequence(board, fr, fc, seq):
    b, r, c = board, fr, fc
    for step in seq:
        tr, tc = step[0], step[1]
        cap = (step[2], step[3]) if step[2] is not None else None
        b = apply_move(b, r, c, tr, tc, cap); r, c = tr, tc
    return b

def evaluate(board):
    score = 0
    for r in range(8):
        for c in range(8):
            p  = board[r][c]
            cd = int(3.5-abs(r-3.5)) + int(3.5-abs(c-3.5))
            if   p == B_MAN:  score += 10 + r + cd
            elif p == B_KING: score += 22 + cd
            elif p == W_MAN:  score -= 10 + (7-r) + cd
            elif p == W_KING: score -= 22 + cd
    return score

def minimax(board, depth, alpha, beta, maxi):
    player = AI if maxi else PLAYER
    moves  = legal_moves(board, player)
    if depth == 0 or not moves:
        return evaluate(board), None
    best_move = None
    if maxi:
        val = float("-inf")
        for fr,fc,seq in moves:
            nb = apply_sequence(board, fr, fc, seq)
            v, _ = minimax(nb, depth-1, alpha, beta, False)
            if v > val: val, best_move = v, (fr,fc,seq)
            alpha = max(alpha, val)
            if beta <= alpha: break
    else:
        val = float("inf")
        for fr,fc,seq in moves:
            nb = apply_sequence(board, fr, fc, seq)
            v, _ = minimax(nb, depth-1, alpha, beta, True)
            if v < val: val, best_move = v, (fr,fc,seq)
            beta = min(beta, val)
            if beta <= alpha: break
    return val, best_move

def _cn(row, col):
    return f"{'ABCDEFGH'[col]}{8-row}"

def _parse_phys_state(s: str):
    """64-символьная строка → матрица 8×8 физических координат."""
    return [[int(s[r*8+c]) for c in range(8)] for r in range(8)]

# ═══════════════════════════════════════════════════════════════════════════════
#  ВСПОМОГАТЕЛЬНЫЕ КЛАССЫ
# ═══════════════════════════════════════════════════════════════════════════════

class Particle:
    __slots__ = ("x","y","vx","vy","life","max_life","color","r")
    def __init__(self, x, y, color):
        import random as _r
        angle = _r.uniform(0, math.tau); speed = _r.uniform(2, 7)
        self.x=x; self.y=y; self.vx=math.cos(angle)*speed; self.vy=math.sin(angle)*speed
        self.life=self.max_life=_r.randint(20,45); self.color=color; self.r=_r.randint(3,8)
    def update(self):
        self.x+=self.vx; self.y+=self.vy; self.vy+=0.25; self.vx*=0.96; self.life-=1
    def draw(self, surf):
        a=int(255*self.life/self.max_life); r=max(1,int(self.r*self.life/self.max_life))
        s=pygame.Surface((r*2,r*2),pygame.SRCALPHA)
        pygame.draw.circle(s,(*self.color[:3],a),(r,r),r); surf.blit(s,(int(self.x)-r,int(self.y)-r))


class Button:
    def __init__(self, rect, text, color, hover_color):
        self.rect=pygame.Rect(rect); self.text=text
        self.color=color; self.hover_color=hover_color
        self._hovered=False; self._press=0.0
    def handle_event(self, event):
        if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
            if self.rect.collidepoint(event.pos): self._press=1.0; return True
        return False
    def update(self, mp):
        self._hovered=self.rect.collidepoint(mp); self._press=max(0,self._press-0.12)
    def draw(self, surf, font):
        sq=int(self._press*4); r=self.rect.inflate(-sq*2,-sq*2)
        col=self.hover_color if self._hovered else self.color
        sh=pygame.Surface(r.size,pygame.SRCALPHA)
        pygame.draw.rect(sh,(0,0,0,80),sh.get_rect(),border_radius=8); surf.blit(sh,r.move(3,3).topleft)
        pygame.draw.rect(surf,col,r,border_radius=8)
        pygame.draw.rect(surf,tuple(min(255,x+35) for x in col),pygame.Rect(r.x,r.y,r.w,3),border_radius=8)
        surf.blit(font.render(self.text,True,C["text"]),font.render(self.text,True,C["text"]).get_rect(center=r.center))


class ScrollableLog:
    def __init__(self, rect, line_h=20, max_lines=500):
        self.rect=pygame.Rect(rect); self.line_h=line_h
        self.max_lines=max_lines; self.lines=[]; self._scroll=0; self._auto=True
    def add(self, text, color):
        self.lines.append((text,color))
        if len(self.lines)>self.max_lines: self.lines.pop(0)
        if self._auto:
            mv=self.rect.h//self.line_h; self._scroll=max(0,len(self.lines)-mv)
    def clear(self): self.lines.clear(); self._scroll=0
    def handle_event(self, event):
        if not self.rect.collidepoint(pygame.mouse.get_pos()): return
        if event.type==pygame.MOUSEWHEEL:
            mv=self.rect.h//self.line_h
            self._scroll=max(0,min(max(0,len(self.lines)-mv),self._scroll-event.y*2))
            self._auto=(self._scroll>=max(0,len(self.lines)-mv)-1)
    def draw(self, surf, font, bg=None, border=True):
        if bg: pygame.draw.rect(surf,bg,self.rect,border_radius=6)
        if border: pygame.draw.rect(surf,C["dbg_border"],self.rect,1,border_radius=6)
        clip=surf.get_clip(); surf.set_clip(self.rect.inflate(-2,-2))
        mv=self.rect.h//self.line_h
        for i,(text,color) in enumerate(self.lines[self._scroll:self._scroll+mv+1]):
            y=self.rect.y+i*self.line_h+3
            if y+self.line_h>self.rect.bottom: break
            surf.blit(font.render(text,True,color),(self.rect.x+4,y))
        surf.set_clip(clip)
        total=len(self.lines)
        if total>mv:
            bh=max(20,int(self.rect.h*mv/total))
            by=self.rect.y+int(self._scroll/max(1,total)*self.rect.h)
            pygame.draw.rect(surf,C["dbg_border"],(self.rect.right-5,by,3,bh),border_radius=2)

# ═══════════════════════════════════════════════════════════════════════════════
#  ОКНО ОТЛАДКИ
# ═══════════════════════════════════════════════════════════════════════════════

class DebugWindow:
    def __init__(self, game_ref):
        self.game=game_ref; self.active=False; self.tab=0
        self._frame=0; self._tab_rects=[]; self._stats={}
        self._comm_log=None; self._last_comm_n=0; self._fonts_ready=False

    def _ensure_fonts(self):
        if self._fonts_ready: return
        self.fm=find_mono_font(12); self.fm2=find_mono_font(11); self.fs=find_mono_font(10)
        self.fl=find_unicode_font(13,bold=True); self.ft=find_unicode_font(15,bold=True)
        self.ftab=find_unicode_font(13,bold=True)
        self._comm_log=ScrollableLog((10,110,DBG_W-20,DBG_H-200),line_h=17,max_lines=800)
        self._fonts_ready=True

    def open(self):
        self._ensure_fonts(); self.active=True
        pygame.display.set_mode((WIN_W+DBG_W+6,max(WIN_H,DBG_H)),pygame.NOFRAME)

    def close(self):
        self.active=False
        pygame.display.set_mode((WIN_W,WIN_H),pygame.NOFRAME)

    def toggle(self):
        if self.active: self.close()
        else: self.open()

    def handle_event(self, event, ox):
        if not self.active: return
        if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
            for i,r in enumerate(self._tab_rects):
                if pygame.Rect(ox+r.x,r.y,r.w,r.h).collidepoint(event.pos):
                    self.tab=i; return
            # Кнопка очистки лога
            if pygame.Rect(ox+DBG_W-82,78,74,22).collidepoint(event.pos) and self.tab==1:
                if self._comm_log: self._comm_log.clear()
                if self.game.phys:
                    with self.game.phys.comm_log_lock: self.game.phys.comm_log.clear()
                    self._last_comm_n=0
        if event.type==pygame.MOUSEWHEEL and self.tab==1 and self._comm_log:
            self._comm_log.handle_event(event)

    def update(self):
        if not self.active: return
        self._ensure_fonts(); self._frame+=1
        phys=self.game.phys
        if phys and self._comm_log:
            log=phys.get_comm_log()
            if len(log)>self._last_comm_n:
                col_map={"TX":C["dbg_tx"],"RX":C["dbg_rx"],"SYS":C["dbg_sys"],
                         "ERR":C["dbg_err"],"DBG":C["dbg_dbg"]}
                for ts,direction,msg in log[self._last_comm_n:]:
                    self._comm_log.add(f"[{ts}] {direction:<3} {msg}",col_map.get(direction,C["text_dim"]))
                self._last_comm_n=len(log)
        if self._frame%6==0: self._refresh_stats()

    def _refresh_stats(self):
        g = self.game; phys = g.phys; s = self._stats
        s.update({
            "player":   "ВЫ" if g.current_player == PLAYER else "ИИ",
            "w":        sum(1 for r in g.board for c in r if is_white(c)),
            "b":        sum(1 for r in g.board for c in r if is_black(c)),
            "wk":       sum(1 for r in g.board for c in r if c == W_KING),
            "bk":       sum(1 for r in g.board for c in r if c == B_KING),
            "sel":      _cn(*g.selected) if g.selected else "---",
            "moves":    len(g.valid_moves),
            "caps":     len(g.valid_caps),
            "chain":    g.chain_active,
            "ai_th":    g.ai_thinking,
            "ai_depth": g.ai_depth,
            "gameover": g.game_over,
            "history":  len(g.history),
            "particles":len(g.particles),
            "await":    g.awaiting_phys,
            "mirror_x": PHYS_MIRROR_X,
            "mirror_y": PHYS_MIRROR_Y,
            "phys_lifted": g._dbg_lifted,
            "phys_placed": g._dbg_placed,
            "phys_detail": g._dbg_detail,
        })
        if phys:
            raw             = phys.get_raw_state()
            stable          = phys.get_latest_state()
            pending, p_cnt  = phys.get_pending_state()
            exp             = board_to_phys_str(g.board)
            s.update({
                "connected":   bool(phys.ser and phys.ser.is_open),
                "raw_n":       raw.count('1'),
                "stable_n":    stable.count('1'),
                "pending_n":   pending.count('1'),
                "pending_cnt": p_cnt,
                "debounce_f":  phys.DEBOUNCE_FRAMES,
                "exp_n":       exp.count('1'),
                "rv_s":        sum(1 for a, b in zip(raw, stable)   if a != b),
                "pv_s":        sum(1 for a, b in zip(pending, stable) if a != b),
                "sv_e":        sum(1 for a, b in zip(stable, exp)   if a != b),
                "total_raw":   phys.stats["total_raw"],
                "state_ch":    phys.stats["state_changes"],
                "last_ago":    (f"{time.time()-phys.stats['last_raw_time']:.1f}с"
                                if phys.stats["last_raw_time"] else "---"),
            })
        else:
            s["connected"] = False

    # ─── Отрисовка ────────────────────────────────────────────────────────────

    def draw(self, surf, ox):
        if not self.active: return
        self._ensure_fonts()
        pygame.draw.rect(surf,C["dbg_bg"],(ox,0,DBG_W,max(WIN_H,DBG_H)))
        pygame.draw.line(surf,C["dbg_border"],(ox,0),(ox,max(WIN_H,DBG_H)),2)
        self._draw_header(surf,ox)
        self._draw_tabs(surf,ox)
        if   self.tab==0: self._draw_board_tab(surf,ox)
        elif self.tab==1: self._draw_comm_tab(surf,ox)
        elif self.tab==2: self._draw_status_tab(surf,ox)

    def _draw_header(self, surf, ox):
        pygame.draw.rect(surf,C["dbg_header"],(ox,0,DBG_W,42))
        surf.blit(self.ft.render("[ DEBUG / OTLADKA ]",True,C["accent"]),(ox+12,11))
        connected=self._stats.get("connected",False)
        dot=C["success"] if connected else C["error"]
        pygame.draw.circle(surf,dot,(ox+DBG_W-70,21),6)
        surf.blit(self.fs.render(ICON["online"] if connected else ICON["offline"],True,dot),(ox+DBG_W-58,14))

    def _draw_tabs(self, surf, ox):
        labels=["[D] Доска","[C] Связь","[S] Статус"]
        self._tab_rects=[]
        tw=DBG_W//3
        for i,name in enumerate(labels):
            r=pygame.Rect(ox+i*tw,42,tw,28)
            self._tab_rects.append(pygame.Rect(i*tw,42,tw,28))
            active=(i==self.tab)
            pygame.draw.rect(surf,C["dbg_panel"] if active else C["dbg_bg"],r)
            ts=self.ftab.render(name,True,C["accent"] if active else C["text_dim"])
            surf.blit(ts,ts.get_rect(center=r.center))
            if active: pygame.draw.line(surf,C["accent"],(r.x,r.bottom-1),(r.right,r.bottom-1),2)
        pygame.draw.line(surf,C["dbg_border"],(ox,70),(ox+DBG_W,70),1)

    # ── Вкладка Доска ─────────────────────────────────────────────────────────

    def _draw_board_tab(self, surf, ox):
        if not self.game.phys:
            surf.blit(self.fl.render("Физическая доска не подключена.",True,C["text_dim"]),(ox+20,90))
            return

        phys=self.game.phys
        raw=phys.get_raw_state(); stable=phys.get_latest_state()
        exp=board_to_phys_str(self.game.board)
        ctrs=phys.get_counters()

        y0=78; pad=8
        total_bw=3*DBG_BOARD+2*pad
        sx=ox+(DBG_W-total_bw)//2

        titles=[("Сырые (физ.коорд.)",raw,C["dbg_raw"]),
                ("Стабильное (физ.коорд.)",stable,C["dbg_stable"]),
                ("Ожидаемое (физ.коорд.)",exp,C["accent"])]

        for idx,(title,data,tcol) in enumerate(titles):
            bx=sx+idx*(DBG_BOARD+pad)
            by=y0+22
            t=self.fl.render(title,True,tcol)
            surf.blit(t,t.get_rect(centerx=bx+DBG_BOARD//2,y=y0+4))
            self._draw_mini_board(surf,bx,by,data,raw,stable,exp,idx)
            # Для стабильного — показываем счётчики
            if idx==1:
                self._draw_counters(surf,bx,by+DBG_BOARD+10,ctrs)

        # Зеркалирование инфо
        mx_s=self.fs.render(
            f"Маппинг: mirror_x={PHYS_MIRROR_X}  mirror_y={PHYS_MIRROR_Y}  "
            f"(менять в коде: PHYS_MIRROR_X/Y)",True,C["warning"])
        surf.blit(mx_s,(ox+10,y0+22+DBG_BOARD+10+DBG_CELL*4+30))

        # Что видит _detect_phys
        dl_y=y0+22+DBG_BOARD+10+DBG_CELL*4+52
        self._draw_detect_info(surf,ox,dl_y)

        # Статистика
        stat_y=dl_y+100
        s=self._stats
        rv_s=s.get("rv_s",0); sv_e=s.get("sv_e",0)
        for text,col in [
            (f"Сырые <> Стабильное: {rv_s} кл.",C["warning"] if rv_s>0 else C["success"]),
            (f"Стабильное <> Ожидаемое: {sv_e} кл.",C["error"] if sv_e>2 else C["warning"] if sv_e>0 else C["success"]),
            (f"Фигур: сырые={s.get('raw_n','?')}  стаб={s.get('stable_n','?')}  ожид={s.get('exp_n','?')}",C["text"]),
            (f"Изм.стаб={s.get('state_ch','?')}  Фризов={s.get('freeze_ign','?')}  Посл.кадр={s.get('last_ago','?')}",C["text_dim"]),
        ]:
            surf.blit(self.fm.render(text,True,col),(ox+10,stat_y)); stat_y+=18

    def _draw_detect_info(self, surf, ox, y):
        """Показывает что именно видела последняя итерация _detect_phys."""
        s=self._stats
        lifted=s.get("phys_lifted",[])
        placed=s.get("phys_placed",[])
        detail=s.get("phys_detail","")

        header=self.fl.render("Последний вызов _detect_phys:",True,C["dbg_sys"])
        surf.blit(header,(ox+10,y)); y+=18

        lc=C["warning"] if lifted else C["success"]
        pc=C["warning"] if placed else C["success"]
        lt=self.fm.render(
            f"  Поднято (лог.): {[_cn(r,c) for r,c in lifted]}  "
            f"Поставлено (лог.): {[_cn(r,c) for r,c in placed]}",True,C["text"])
        surf.blit(lt,(ox+10,y)); y+=16

        if detail:
            for line in detail.split('\n')[:4]:
                dt=self.fs.render(f"  {line}",True,C["dbg_dbg"])
                surf.blit(dt,(ox+10,y)); y+=14

    def _draw_mini_board(self, surf, bx, by, data, raw, stable, exp, board_idx):
        """
        Рисует мини-доску в ФИЗИЧЕСКИХ координатах.
        Все три доски — в одной системе координат (физической).
        """
        for pr in range(8):
            for pc in range(8):
                x=bx+pc*DBG_CELL; y=by+pr*DBG_CELL
                idx=pr*8+pc
                val=int(data[idx]) if idx<len(data) else 0

                base=(45,65,45) if (pr+pc)%2==0 else (28,42,28)
                cell_col=base

                if board_idx==0 and idx<len(stable):
                    if data[idx]!=stable[idx]: cell_col=(90,50,0)
                elif board_idx==1 and idx<len(exp):
                    if data[idx]!=exp[idx]: cell_col=(90,0,0)

                pygame.draw.rect(surf,cell_col,(x,y,DBG_CELL-1,DBG_CELL-1))

                if val==1:
                    cx2=x+DBG_CELL//2; cy2=y+DBG_CELL//2; r2=DBG_CELL//2-4
                    if board_idx==2:
                        lr,lc=phys_idx_to_logical(idx)
                        piece=self.game.board[lr][lc] if 0<=lr<8 and 0<=lc<8 else EMPTY
                        col=(C["dbg_piece_w"] if is_white(piece)
                             else C["dbg_piece_b"] if is_black(piece) else C["warning"])
                    elif board_idx==1:
                        col=C["dbg_diff"] if (idx<len(exp) and data[idx]!=exp[idx]) else C["dbg_stable"]
                    else:
                        col=C["warning"] if (idx<len(stable) and data[idx]!=stable[idx]) else C["dbg_raw"]
                    pygame.gfxdraw.filled_circle(surf,cx2,cy2,r2,col)
                    pygame.gfxdraw.aacircle(surf,cx2,cy2,r2,(0,0,0))
                    if board_idx==2:
                        lr,lc=phys_idx_to_logical(idx)
                        if 0<=lr<8 and 0<=lc<8 and is_king(self.game.board[lr][lc]):
                            ks=self.fs.render("K",True,C["king"])
                            surf.blit(ks,ks.get_rect(center=(cx2,cy2)))

        for pr in range(8):
            ns=self.fs.render(str(pr),True,C["text_dim"]); surf.blit(ns,(bx-14,by+pr*DBG_CELL+DBG_CELL//2-5))
        for pc in range(8):
            ls=self.fs.render(str(pc),True,C["text_dim"])
            surf.blit(ls,ls.get_rect(centerx=bx+pc*DBG_CELL+DBG_CELL//2,y=by+DBG_BOARD+2))
        pygame.draw.rect(surf,C["dbg_border"],(bx,by,DBG_BOARD,DBG_BOARD),1)

    def _draw_counters(self, surf, bx, by, ctrs):
        """
        Вместо счётчиков стабильности показываем прогресс дебаунса:
        - Зелёный = клетка в pending совпадает со stable (нет изменений)
        - Жёлтый = клетка в pending отличается от stable, копится счётчик
        - Числа = текущий счётчик / порог
        """
        phys = self.game.phys
        if not phys:
            return

        stable          = phys.get_latest_state()
        pending, p_cnt  = phys.get_pending_state()
        threshold       = phys.DEBOUNCE_FRAMES

        tl = self.fs.render(
            f"Прогресс дебаунса (порог={threshold}):", True, C["text_dim"])
        surf.blit(tl, (bx, by))

        # Прогресс-бар общего счётчика
        bar_w = DBG_BOARD
        bar_h = 12
        by2   = by + 14
        pygame.draw.rect(surf, (30, 40, 30), (bx, by2, bar_w, bar_h), border_radius=4)
        fill_w = int(bar_w * min(p_cnt, threshold) / threshold)
        fill_col = (C["success"] if p_cnt >= threshold
                    else C["warning"] if p_cnt > threshold // 2
                    else C["error"])
        if fill_w > 0:
            pygame.draw.rect(surf, fill_col, (bx, by2, fill_w, bar_h), border_radius=4)
        cnt_s = self.fs.render(
            f"{p_cnt}/{threshold} кадров", True, C["text"])
        surf.blit(cnt_s, cnt_s.get_rect(center=(bx + bar_w//2, by2 + bar_h//2)))

        # Сетка клеток: показываем где pending отличается от stable
        ch  = DBG_CELL // 2
        by3 = by2 + bar_h + 4

        for pr in range(8):
            for pc in range(8):
                i = pr * 8 + pc
                s_bit = stable[i]  if i < len(stable)  else '0'
                p_bit = pending[i] if i < len(pending)  else '0'

                x = bx + pc * DBG_CELL
                y = by3 + pr * ch
                w = DBG_CELL - 1
                h = ch - 1

                if p_bit == s_bit:
                    # Стабильно — тёмно-зелёный
                    col = (20, 45, 20)
                else:
                    # Меняется — жёлтый, яркость зависит от прогресса
                    intensity = int(100 + 155 * min(p_cnt, threshold) / threshold)
                    col = (intensity, intensity, 0)

                pygame.draw.rect(surf, col, (x, y, w, h))

                # Значение бита
                bit_s = self.fs.render(p_bit, True,
                                        C["success"] if p_bit == '1' else C["text_dim"])
                surf.blit(bit_s, bit_s.get_rect(center=(x + w//2, y + h//2)))


    # ── Вкладка Связь ─────────────────────────────────────────────────────────

    def _draw_comm_tab(self, surf, ox):
        y0=76
        clr=pygame.Rect(ox+DBG_W-82,y0,74,22)
        pygame.draw.rect(surf,C["btn_quit"],clr,border_radius=5)
        surf.blit(self.fs.render("Очистить",True,C["text"]),
                  self.fs.render("Очистить",True,C["text"]).get_rect(center=clr.center))
        legend=[("TX",C["dbg_tx"],"Отправлено"),("RX",C["dbg_rx"],"Получено"),
                ("SYS",C["dbg_sys"],"Система"),("ERR",C["dbg_err"],"Ошибка"),
                ("DBG",C["dbg_dbg"],"Дебаунс")]
        lx=ox+10
        for tag,col,desc in legend:
            surf.blit(self.fm2.render(f"[{tag}]",True,col),(lx,y0))
            surf.blit(self.fm2.render(f" {desc}",True,C["text_dim"]),(lx+38,y0))
            lx+=148
            if lx>ox+DBG_W-148: lx=ox+10; y0+=16
        y0+=18
        log_r=pygame.Rect(ox+4,y0,DBG_W-8,DBG_H-y0-50)
        if self._comm_log:
            self._comm_log.rect=log_r
            self._comm_log.draw(surf,self.fm2,C["dbg_panel"])
        if not self.game.phys:
            nm=self.fl.render("Физическая доска не подключена",True,C["text_dim"])
            surf.blit(nm,nm.get_rect(center=(ox+DBG_W//2,y0+40)))
        ns=self.fs.render(f"Сообщений: {len(self._comm_log.lines) if self._comm_log else 0}",True,C["text_dim"])
        surf.blit(ns,(ox+10,DBG_H-35))

    # ── Вкладка Статус ────────────────────────────────────────────────────────

    def _draw_status_tab(self, surf, ox):
        s=self._stats; y=82; x0=ox+10; cw=(DBG_W-20)//3
        sections=[
            ("ИГРА",[
                ("Ход",s.get("player","---")),("Белых",str(s.get("w","?"))),
                ("Черных",str(s.get("b","?"))),("Белых дамок",str(s.get("wk","?"))),
                ("Черных дамок",str(s.get("bk","?"))),("Выбрана",s.get("sel","---")),
                ("Ходов",str(s.get("moves",0))),("Рубок",str(s.get("caps",0))),
                ("Цепочка",str(s.get("chain",False))),("ИИ думает",str(s.get("ai_th",False))),
                ("Глубина ИИ",str(s.get("ai_depth","?"))),("Конец",str(s.get("gameover",False))),
                ("История",str(s.get("history",0))),
            ]),
            ("ДОСКА", [
                ("Подключена",    str(s.get("connected", False))),
                ("Ждёт ИИ",       str(s.get("await", False))),
                ("mirror_x",      str(s.get("mirror_x", PHYS_MIRROR_X))),
                ("mirror_y",      str(s.get("mirror_y", PHYS_MIRROR_Y))),
                ("", ""),
                ("Порог кадров",  str(s.get("debounce_f", "---"))),
                ("Счётчик",       str(s.get("pending_cnt", "---"))),
                ("Прогресс",      f"{s.get('pending_cnt',0)}/{s.get('debounce_f',15)}"),
                ("", ""),
                ("Сырых фигур",   str(s.get("raw_n",     "---"))),
                ("Стаб.фигур",    str(s.get("stable_n",  "---"))),
                ("Pending фигур", str(s.get("pending_n", "---"))),
                ("Ожид.фигур",    str(s.get("exp_n",     "---"))),
                ("Сырые<>Стаб",   str(s.get("rv_s",      "---"))),
                ("Pending<>Стаб", str(s.get("pv_s",      "---"))),
                ("Стаб<>Ожид",    str(s.get("sv_e",      "---"))),
                ("Всего кадров",  str(s.get("total_raw", "---"))),
                ("Изм.стаб.",     str(s.get("state_ch",  "---"))),
                ("Посл.кадр",     s.get("last_ago",       "---")),
            ]),
            ("ДЕБАУНС",[
                ("Порог убрать",str(s.get("deb_abs","---"))),
                ("Порог добавить",str(s.get("deb_pres","---"))),
                ("Порог фриза",str(s.get("freeze_thr","---"))),
                ("",""),
                ("Убрать за",f"~{s.get('deb_abs',0)*80}мс"),
                ("Добавить за",f"~{s.get('deb_pres',0)*80}мс"),
                ("",""),
                ("Поднято",str(s.get("phys_lifted",[]))),
                ("Поставлено",str(s.get("phys_placed",[]))),
                ("",""),
                ("F1","Отладка"),("Ctrl+Z","Отмена"),("N","Новая"),
            ]),
        ]
        for si,(sec_t,rows) in enumerate(sections):
            cx2=x0+si*cw; sy=y
            pygame.draw.rect(surf,C["dbg_header"],(cx2,sy,cw-6,22),border_radius=4)
            surf.blit(self.fl.render(sec_t,True,C["accent"]),(cx2+6,sy+3)); sy+=28
            for key,val in rows:
                if not key:
                    pygame.draw.line(surf,(30,38,58),(cx2+4,sy+4),(cx2+cw-10,sy+4),1); sy+=10; continue
                surf.blit(self.fm2.render(f"{key}:",True,C["text_dim"]),(cx2+4,sy))
                vc=(C["success"] if val=="True" else
                    C["error"] if val in ("False",) and key in ("Подключена",) else
                    C["text"])
                if key in ("Сырые<>Стаб","Стаб<>Ожид"):
                    try: n=int(val); vc=C["error"] if n>2 else C["warning"] if n>0 else C["success"]
                    except: pass
                vt=self.fm2.render(str(val),True,vc)
                surf.blit(vt,(cx2+cw-8-vt.get_width(),sy))
                pygame.draw.line(surf,(28,35,55),(cx2+4,sy+16),(cx2+cw-8,sy+16),1); sy+=18
        surf.blit(self.fs.render(f"Кадр: {self._frame}   {time.strftime('%H:%M:%S')}",True,C["text_dim"]),(ox+10,DBG_H-28))

# ═══════════════════════════════════════════════════════════════════════════════
#  ИГРОВОЙ ЭКРАН
# ═══════════════════════════════════════════════════════════════════════════════

def cell_center(row, col):
    return (BOARD_X+col*CELL+CELL//2, BOARD_Y+row*CELL+CELL//2)

def draw_piece(surf, row, col, piece, selected=False, lift=0.0, king_font=None):
    cx,cy=cell_center(row,col); cy-=int(lift*CELL*0.4); R=CELL//2-7
    white=is_white(piece)
    fill=C["w_fill"] if white else C["b_fill"]
    brd=C["w_border"] if white else C["b_border"]
    shine=C["w_shine"] if white else C["b_shine"]
    sh_off=4+int(lift*12)
    pygame.gfxdraw.filled_ellipse(surf,cx+sh_off,cy+sh_off+5,R,R//3,(0,0,0,60))
    pygame.gfxdraw.filled_circle(surf,cx,cy,R,fill)
    for i in range(4):
        ri=int(R*(1-i/4*0.35))
        pygame.gfxdraw.aacircle(surf,cx,cy,ri,tuple(min(255,x+int(30*(1-i/4))) for x in fill))
    pygame.gfxdraw.aacircle(surf,cx,cy,R,brd); pygame.gfxdraw.aacircle(surf,cx,cy,R-1,brd)
    br=R//4; bx2=cx-R//3; by2=cy-R//3
    s=pygame.Surface((br*2,br*2),pygame.SRCALPHA)
    pygame.gfxdraw.filled_circle(s,br,br,br,(*shine,90)); surf.blit(s,(bx2-br,by2-br))
    if selected:
        for t in range(3): pygame.gfxdraw.aacircle(surf,cx,cy,R+3+t,(*C["sel"],200-t*60))
    if is_king(piece) and king_font:
        ks=king_font.render("*K*",True,C["king"]); surf.blit(ks,ks.get_rect(center=(cx,cy)))


class GameScreen:
    def __init__(self, surf, physical_board, ai_depth=5):
        self.surf=surf; self.phys=physical_board; self.ai_depth=ai_depth
        self.board=make_board(); self.current_player=PLAYER
        self.selected=None; self.valid_moves=[]; self.valid_caps=[]
        self.game_over=False; self.winner=None
        self.chain_active=False; self.chain_piece=None; self.chain_visited=set()
        self.ai_thinking=False; self.ai_move=None; self.awaiting_phys=False
        self.history=[]
        self.particles=[]; self.lift_piece=None; self.lift_anim=0.0
        self.move_anim=None; self.error_flash_t=0; self.error_msg=""
        self.hint_alpha=60; self.hint_dir=1
        self._pending_callback=None; self._pending_cb_args=None; self._ai_remaining=None
        # Отладочные переменные — что видит _detect_phys
        self._dbg_lifted=[]
        self._dbg_placed=[]
        self._dbg_detail=""
        self.awaiting_setup = bool(self.phys)
        self._setup_missing = set()
        self._setup_extra = set()
        self._setup_prev_signature = None
        self._phys_settle_counter = 0
        self._init_fonts(); self._init_ui(); self._build_board_surf()
        self.game_log=ScrollableLog((PANEL_X,PANEL_Y_LOG,PANEL_W,LOG_H),line_h=21,max_lines=300)
        self._log("Игра началась. Ваш ход.",C["accent"])
        self._log("Белые -- вы.  Черные -- ИИ.",C["text_dim"])
        if self.phys:
            threading.Thread(target=self._phys_monitor,daemon=True).start()
            self._log("Перед стартом расставьте фигуры на стартовые клетки.", C["warning"])
            self._led_setup_guidance()

    def _init_fonts(self):
        self.fonts={
            "title": find_unicode_font(26,bold=True),
            "sub":   find_unicode_font(15),
            "king":  find_unicode_font(20,bold=True),
            "coord": find_unicode_font(13),
            "status":find_unicode_font(14,bold=True),
            "log":   find_mono_font(13),
            "btn":   find_unicode_font(13,bold=True),
            "score": find_unicode_font(34,bold=True),
            "label": find_unicode_font(11),
            "big":   find_unicode_font(44,bold=True),
            "small": find_unicode_font(11),
        }

    def _init_ui(self):
        bx=PANEL_X; bw=PANEL_W-10; bh=40
        self.btn_new  =Button((bx,WIN_H-242,bw,bh),ICON["new"],  C["btn_new"],  C["btn_hover"])
        self.btn_undo =Button((bx,WIN_H-195,bw,bh),ICON["undo"], C["btn_undo"], (80,110,190))
        self.btn_reset=Button((bx,WIN_H-148,bw,bh),ICON["reset"],C["warning"],  (255,190,80))
        self.btn_debug=Button((bx,WIN_H-101,bw,bh),ICON["debug"],C["btn_debug"],(90,90,160))
        self.btn_quit =Button((bx,WIN_H-54, bw,bh),ICON["quit"], C["btn_quit"], (160,50,50))
        self.btn_db_minus = Button((bx, 302, 44, 28), "-", C["btn_small"], (90, 110, 170))
        self.btn_db_plus  = Button((bx+PANEL_W-54, 302, 44, 28), "+", C["btn_small"], (90, 110, 170))

    def _build_board_surf(self):
        sz=BOARD_PX+BOARD_Y*2
        self._board_surf=pygame.Surface((sz,sz),pygame.SRCALPHA)
        self._board_surf.fill((0,0,0,0))
        pygame.draw.rect(self._board_surf,C["border"],
                         pygame.Rect(BOARD_X-6,BOARD_Y-6,BOARD_PX+12,BOARD_PX+12),border_radius=6)
        for r in range(8):
            for c in range(8):
                col=C["cell_dark"] if is_playable_cell(r, c) else C["cell_light"]
                pygame.draw.rect(self._board_surf,col,(BOARD_X+c*CELL,BOARD_Y+r*CELL,CELL,CELL))
            n=self.fonts["coord"].render(str(8-r),True,C["text_dim"])
            self._board_surf.blit(n,(BOARD_X-20,BOARD_Y+r*CELL+CELL//2-8))
        for c in range(8):
            lbl=self.fonts["coord"].render("ABCDEFGH"[c],True,C["text_dim"])
            self._board_surf.blit(lbl,(BOARD_X+c*CELL+CELL//2-6,BOARD_Y+BOARD_PX+6))

    # ── API ───────────────────────────────────────────────────────────────────

    def handle_event(self, event):
        if self.btn_new.handle_event(event):   self._new_game(); return False
        if self.btn_undo.handle_event(event):  self._undo();     return False
        if self.btn_reset.handle_event(event): self._reset_sync(); return False
        if self.btn_db_minus.handle_event(event): self._change_debounce(-1); return False
        if self.btn_db_plus.handle_event(event): self._change_debounce(1); return False
        if self.btn_debug.handle_event(event): return True
        if self.btn_quit.handle_event(event):
            pygame.event.post(pygame.event.Event(pygame.QUIT)); return False
        self.game_log.handle_event(event)
        if event.type==pygame.MOUSEBUTTONDOWN and event.button==1 and not self.phys:
            self._on_click(event.pos)
        return False

    def update(self):
        mp=pygame.mouse.get_pos()
        for b in (self.btn_new,self.btn_undo,self.btn_reset,self.btn_debug,self.btn_quit,self.btn_db_minus,self.btn_db_plus): b.update(mp)
        self.hint_alpha+=4*self.hint_dir
        if self.hint_alpha>=180: self.hint_dir=-1
        elif self.hint_alpha<=60: self.hint_dir=1
        if self.lift_piece or (self.selected and not self.phys):
            self.lift_anim=min(1.0,self.lift_anim+0.12)
        else:
            self.lift_anim=max(0.0,self.lift_anim-0.12)
        if self.move_anim:
            self.move_anim["t"]=min(1.0,self.move_anim["t"]+0.08)
            if self.move_anim["t"]>=1.0:
                self.board=self.move_anim["board"]; self.move_anim=None; self._post_cb()
        self.particles=[p for p in self.particles if p.life>0]
        for p in self.particles: p.update()
        if self.error_flash_t>0: self.error_flash_t-=1

    def draw(self):
        self.surf.fill(C["bg"])
        self.surf.blit(self._board_surf,(0,0))
        self._draw_highlights(); self._draw_pieces()
        if self.move_anim: self._draw_move_anim()
        for p in self.particles: p.draw(self.surf)
        if self.error_flash_t>0: self._draw_error_overlay()
        self._draw_panel()
        if self.game_over: self._draw_gameover()

    # ── Отрисовка ─────────────────────────────────────────────────────────────

    def _draw_highlights(self):
        err=self.error_flash_t>0
        for r in range(8):
            for c in range(8):
                if not is_playable_cell(r, c): continue
                x=BOARD_X+c*CELL; y=BOARD_Y+r*CELL
                if err:
                    a=80+int(60*math.sin(time.time()*10))
                    s=pygame.Surface((CELL,CELL),pygame.SRCALPHA)
                    s.fill((*C["error_flash"],a)); self.surf.blit(s,(x,y)); continue
                if self.selected==(r,c):
                    s=pygame.Surface((CELL,CELL),pygame.SRCALPHA)
                    s.fill((*C["sel"],160)); self.surf.blit(s,(x,y)); continue
                if self.awaiting_phys and self.ai_move:
                    fr,fc,seq=self.ai_move; tr,tc=seq[-1][0],seq[-1][1]
                    if (r,c)==(fr,fc):
                        s=pygame.Surface((CELL,CELL),pygame.SRCALPHA)
                        s.fill((*C["ai_from"],180)); self.surf.blit(s,(x,y)); continue
                    if (r,c)==(tr,tc):
                        s=pygame.Surface((CELL,CELL),pygame.SRCALPHA)
                        s.fill((*C["ai_to"],180)); self.surf.blit(s,(x,y)); continue
                if any(tr==r and tc==c for tr,tc,_,__ in self.valid_caps):
                    s=pygame.Surface((CELL,CELL),pygame.SRCALPHA)
                    s.fill((*C["capture"],self.hint_alpha)); self.surf.blit(s,(x,y))
                    pygame.draw.line(self.surf,C["capture"],(x+10,y+10),(x+CELL-10,y+CELL-10),2)
                    pygame.draw.line(self.surf,C["capture"],(x+CELL-10,y+10),(x+10,y+CELL-10),2); continue
                if (r,c) in self.valid_moves:
                    s=pygame.Surface((CELL,CELL),pygame.SRCALPHA)
                    s.fill((*C["move"],self.hint_alpha)); self.surf.blit(s,(x,y))
                    pygame.gfxdraw.aacircle(self.surf,x+CELL//2,y+CELL//2,10,(*C["move"],self.hint_alpha))

    def _draw_pieces(self):
        skip=set()
        if self.move_anim: skip.add((self.move_anim["fr"][0],self.move_anim["fr"][1]))
        for r in range(8):
            for c in range(8):
                if (r,c) in skip: continue
                p=self.board[r][c]
                if p==EMPTY: continue
                is_sel=(self.selected==(r,c))
                lifted=(self.lift_piece==(r,c)) if self.lift_piece else is_sel
                draw_piece(self.surf,r,c,p,selected=is_sel,
                           lift=self.lift_anim if lifted else 0.0,king_font=self.fonts["king"])

    def _draw_move_anim(self):
        a=self.move_anim; t=a["t"]; et=t*t*(3-2*t)
        fr_r,fr_c=a["fr"]; to_r,to_c=a["to"]; piece=a["piece"]
        fx,fy=cell_center(fr_r,fr_c); tx,ty=cell_center(to_r,to_c)
        cx2=fx+(tx-fx)*et; cy2=fy+(ty-fy)*et; arc=-math.sin(math.pi*t)*CELL*0.5
        R=CELL//2-7
        col=C["w_fill"] if is_white(piece) else C["b_fill"]
        brd=C["w_border"] if is_white(piece) else C["b_border"]
        pygame.gfxdraw.filled_ellipse(self.surf,int(cx2)+4,int(cy2)+6,R,R//3,(0,0,0,50))
        pygame.gfxdraw.filled_circle(self.surf,int(cx2),int(cy2)+int(arc),R,col)
        pygame.gfxdraw.aacircle(self.surf,int(cx2),int(cy2)+int(arc),R,brd)
        if is_king(piece):
            ks=self.fonts["king"].render("*K*",True,C["king"])
            self.surf.blit(ks,ks.get_rect(center=(int(cx2),int(cy2)+int(arc))))

    def _draw_error_overlay(self):
        a=int(30+40*abs(math.sin(time.time()*8)))
        s=pygame.Surface((BOARD_PX,BOARD_PX),pygame.SRCALPHA)
        s.fill((*C["error_flash"],a)); self.surf.blit(s,(BOARD_X,BOARD_Y))
        if self.error_msg:
            words=self.error_msg.split(); lines,cur=[],""
            for w in words:
                test=cur+(" " if cur else "")+w
                if self.fonts["status"].size(test)[0]<=BOARD_PX-20: cur=test
                else:
                    if cur: lines.append(cur); cur=w
            if cur: lines.append(cur)
            th=len(lines)*22+20
            br=pygame.Rect(BOARD_X+10,BOARD_Y+BOARD_PX//2-th//2,BOARD_PX-20,th)
            bs=pygame.Surface(br.size,pygame.SRCALPHA); bs.fill((30,0,0,200))
            self.surf.blit(bs,br.topleft)
            pygame.draw.rect(self.surf,C["error"],br,2,border_radius=8)
            for i,line in enumerate(lines):
                ts=self.fonts["status"].render(line,True,C["error"])
                self.surf.blit(ts,ts.get_rect(centerx=br.centerx,y=br.y+10+i*22))

    def _draw_panel(self):
        px=PANEL_X
        self.surf.blit(self.fonts["title"].render("ШАШКИ",True,C["text"]),(px,16))
        conn="Доска подключена" if self.phys else "Режим мышью"
        self.surf.blit(self.fonts["sub"].render(conn,True,C["success"] if self.phys else C["text_dim"]),(px,52))
        pygame.draw.line(self.surf,C["panel_border"],(px,74),(px+PANEL_W-10,74),1)
        wc=sum(1 for r in self.board for c in r if is_white(c))
        bc=sum(1 for r in self.board for c in r if is_black(c))
        self._draw_score(px,84,wc,bc)
        self._draw_status(px,200)
        self.surf.blit(self.fonts["label"].render("ИСТОРИЯ ХОДОВ",True,C["text_dim"]),(px,PANEL_Y_LOG-18))
        self.game_log.draw(self.surf,self.fonts["log"],C["panel"])
        for b in (self.btn_new,self.btn_undo,self.btn_reset,self.btn_debug,self.btn_quit):
            b.draw(self.surf,self.fonts["btn"])
        self._draw_debounce_controls(px)

    def _draw_debounce_controls(self, px):
        val = self.phys.DEBOUNCE_FRAMES if self.phys else 0
        self.surf.blit(self.fonts["label"].render("DEBOUNCE (N КАДРОВ)", True, C["text_dim"]), (px, 280))
        self.btn_db_minus.draw(self.surf, self.fonts["btn"])
        self.btn_db_plus.draw(self.surf, self.fonts["btn"])
        txt = self.fonts["status"].render(str(val), True, C["accent"] if self.phys else C["text_dim"])
        self.surf.blit(txt, txt.get_rect(center=(px + (PANEL_W-10)//2, 316)))

    def _draw_score(self,px,py,wc,bc):
        bw=(PANEL_W-10)//2-4
        for i,(cnt,lbl,fg,active) in enumerate([
            (wc,"ВЫ (БЕЛЫЕ)",C["w_fill"],self.current_player==PLAYER),
            (bc,"ИИ (ЧЕРНЫЕ)",C["b_shine"],self.current_player==AI),
        ]):
            rx=px+i*(bw+8); r2=pygame.Rect(rx,py,bw,100)
            bg=(25,60,40) if (active and i==0) else (40,20,60) if (active and i==1) else C["panel"]
            bd=(C["success"] if i==0 else C["ai_color"]) if active else C["panel_border"]
            pygame.draw.rect(self.surf,bg,r2,border_radius=8)
            pygame.draw.rect(self.surf,bd,r2,2,border_radius=8)
            ls=self.fonts["label"].render(lbl,True,C["text_dim"])
            self.surf.blit(ls,ls.get_rect(centerx=r2.centerx,y=r2.y+8))
            sc=self.fonts["score"].render(str(cnt),True,fg)
            self.surf.blit(sc,sc.get_rect(center=r2.center))

    def _draw_status(self,px,py):
        rect=pygame.Rect(px,py,PANEL_W-10,95)
        if self.error_flash_t>0:
            bg,bd,icon,msg,tc=(60,0,0),C["error"],ICON["error"],self.error_msg or "Ошибка",C["error"]
        elif self.awaiting_phys and self.ai_move:
            fr,fc,seq=self.ai_move; tr,tc2=seq[-1][0],seq[-1][1]
            bg,bd,icon,tc=(40,20,60),C["ai_color"],ICON["wait"],C["ai_color"]
            msg=f"ИИ: {_cn(fr,fc)} -> {_cn(tr,tc2)}\nПереставьте фигуру."
        elif self.ai_thinking:
            bg,bd,icon,msg,tc=(20,20,40),C["text_dim"],ICON["think"],"ИИ думает...",C["text_dim"]
        elif self.current_player==PLAYER:
            bg,bd,icon,tc=(20,45,30),C["success"],ICON["play"],C["success"]
            if self.chain_active:
                r,c=self.chain_piece; msg=f"Продолжайте рубку! ({_cn(r,c)})"
            elif all_captures(self.board,PLAYER): msg="Рубка обязательна!"
            else: msg="Ваш ход. Выберите шашку."
        else:
            bg,bd,icon,msg,tc=C["panel"],C["panel_border"],"","",C["text"]
        pygame.draw.rect(self.surf,bg,rect,border_radius=8)
        pygame.draw.rect(self.surf,bd,rect,2,border_radius=8)
        if icon:
            surf_ic=self.fonts["sub"].render(icon,True,tc)
            self.surf.blit(surf_ic,(rect.x+10,rect.y+12))
        for i,line in enumerate(msg.split("\n")):
            self.surf.blit(self.fonts["status"].render(line,True,tc),(rect.x+38,rect.y+12+i*24))

    def _draw_gameover(self):
        ov=pygame.Surface((BOARD_PX,BOARD_PX),pygame.SRCALPHA)
        ov.fill((0,0,0,170)); self.surf.blit(ov,(BOARD_X,BOARD_Y))
        if self.winner==PLAYER: mt,st,col="Вы победили!","Отличная игра!",C["success"]
        else: mt,st,col="ИИ победил","Не сдавайтесь!",C["error"]
        cx=BOARD_X+BOARD_PX//2; cy=BOARD_Y+BOARD_PX//2
        self.surf.blit(self.fonts["big"].render(mt,True,col),
                       self.fonts["big"].render(mt,True,col).get_rect(center=(cx,cy-30)))
        self.surf.blit(self.fonts["sub"].render(st,True,C["text_dim"]),
                       self.fonts["sub"].render(st,True,C["text_dim"]).get_rect(center=(cx,cy+22)))
        self.surf.blit(self.fonts["sub"].render(">> Новая игра",True,C["text_dim"]),
                       self.fonts["sub"].render(">> Новая игра",True,C["text_dim"]).get_rect(center=(cx,cy+55)))

    # ── Ходы (мышь) ───────────────────────────────────────────────────────────

    def _on_click(self,pos):
        if self.game_over or self.ai_thinking or self.move_anim: return
        if self.current_player!=PLAYER: return
        c=(pos[0]-BOARD_X)//CELL; r=(pos[1]-BOARD_Y)//CELL
        if not(0<=r<8 and 0<=c<8): return
        if not is_playable_cell(r, c): return
        self._handle_click(r,c)

    def _handle_click(self,row,col):
        if self.chain_active: self._chain_click(row,col); return
        p=self.board[row][col]
        if self.selected:
            sr,sc=self.selected
            for tr,tc,cr,cc in self.valid_caps:
                if (row,col)==(tr,tc): self._do_cap(sr,sc,tr,tc,cr,cc); return
            if (row,col) in self.valid_moves: self._do_move(sr,sc,row,col); return
            if is_white(p): self._select(row,col); return
            self._deselect()
        else:
            if is_white(p): self._select(row,col)

    def _select(self,row,col):
        ca=all_captures(self.board,PLAYER)
        if ca:
            pc=get_captures(self.board,row,col)
            if not pc: self._set_error("Обязательная рубка!",90); return
            self.selected=(row,col); self.valid_caps=pc; self.valid_moves=[]
        else:
            self.selected=(row,col); self.valid_caps=[]
            self.valid_moves=get_moves(self.board,row,col)
        if not self.valid_moves and not self.valid_caps:
            self._set_error("Эта шашка не может ходить.",60); self.selected=None
        self.lift_anim=0.0

    def _deselect(self):
        self.selected=None; self.valid_moves=[]; self.valid_caps=[]; self.lift_piece=None

    def _do_move(self,fr,fc,tr,tc):
        self.history.append(([row[:] for row in self.board],self.current_player))
        nb=apply_move(self.board,fr,fc,tr,tc)
        self._log(f"Вы: {_cn(fr,fc)} -> {_cn(tr,tc)}",C["accent"])
        self._anim(fr,fc,tr,tc,self.board[fr][fc],nb,"finish_player")

    def _do_cap(self,fr,fc,tr,tc,cr,cc):
        self.history.append(([row[:] for row in self.board],self.current_player))
        nb=apply_move(self.board,fr,fc,tr,tc,(cr,cc))
        self._spawn(*cell_center(cr,cc),C["w_fill"] if is_black(self.board[cr][cc]) else C["b_fill"])
        self._log(f"Вы: {_cn(fr,fc)} -> {_cn(tr,tc)} x{_cn(cr,cc)}",C["accent"])
        self._anim(fr,fc,tr,tc,self.board[fr][fc],nb,"check_chain",(tr,tc,{(cr,cc)}))

    def _chain_click(self,row,col):
        for tr,tc,cr,cc in self.valid_caps:
            if (row,col)==(tr,tc):
                pr,pc=self.chain_piece
                nb=apply_move(self.board,pr,pc,tr,tc,(cr,cc))
                nv=self.chain_visited|{(cr,cc)}
                self._spawn(*cell_center(cr,cc),C["w_fill"] if is_black(self.board[cr][cc]) else C["b_fill"])
                self._log(f"   -> {_cn(pr,pc)} -> {_cn(tr,tc)} x{_cn(cr,cc)}",C["accent"])
                self._anim(pr,pc,tr,tc,self.board[pr][pc],nb,"check_chain",(tr,tc,nv))
                return
        self._set_error("Нужно продолжить рубку!",60)

    def _post_cb(self):
        cb=self._pending_callback; self._pending_callback=None
        if cb=="finish_player": self._finish_player()
        elif cb=="check_chain":
            a=self._pending_cb_args; self._pending_cb_args=None; self._check_chain(*a)
        elif cb=="finish_ai": self._finish_ai()

    def _anim(self,fr,fc,tr,tc,piece,nb,cb,args=None):
        self.selected=None; self.valid_moves=[]; self.valid_caps=[]; self.lift_piece=None
        self.move_anim={"fr":(fr,fc),"to":(tr,tc),"piece":piece,"board":nb,"t":0.0}
        self._pending_callback=cb; self._pending_cb_args=args

    def _check_chain(self,tr,tc,visited):
        nc=[(a,b,c,d) for a,b,c,d in get_captures(self.board,tr,tc) if (c,d) not in visited]
        if nc:
            self.chain_active=True; self.chain_piece=(tr,tc)
            self.chain_visited=visited; self.selected=(tr,tc)
            self.valid_caps=nc; self.valid_moves=[]
            if self.phys: self._led_cap_hints(tr,tc,nc)
        else:
            self.chain_active=False; self.chain_piece=None; self.chain_visited=set()
            self._finish_player()

    def _finish_player(self):
        self._deselect()
        if self._check_gameover(): return
        self.current_player=AI; self.ai_thinking=True
        threading.Thread(target=self._ai_think,daemon=True).start()

    # ── ИИ ────────────────────────────────────────────────────────────────────

    def _ai_think(self):
        time.sleep(0.3)
        _,move=minimax(self.board,self.ai_depth,float("-inf"),float("inf"),True)
        self.ai_thinking=False
        ev={"action":"player_wins"} if move is None else {"action":"ai_move","move":move}
        pygame.event.post(pygame.event.Event(pygame.USEREVENT,ev))

    def ai_move_ready(self,move):
        self.ai_move=move
        fr,fc,seq=move; tr,tc=seq[-1][0],seq[-1][1]
        caps=[s for s in seq if s[2] is not None]
        msg=f"ИИ: {_cn(fr,fc)} -> {_cn(tr,tc)}"
        if caps: msg+=f" x{','.join(_cn(s[2],s[3]) for s in caps)}"
        self._log(msg,C["ai_color"])
        if self.phys: self.awaiting_phys=True; self._led_ai_move(fr,fc,tr,tc)
        else: self._play_ai(move)

    def _play_ai(self,move):
        fr,fc,seq=move; step=seq[0]; tr,tc=step[0],step[1]
        cap=(step[2],step[3]) if step[2] is not None else None
        nb=apply_move(self.board,fr,fc,tr,tc,cap)
        if cap: self._spawn(*cell_center(cap[0],cap[1]),C["b_fill"])
        self._anim(fr,fc,tr,tc,self.board[fr][fc],nb,"finish_ai")
        self._ai_remaining=(tr,tc,seq[1:])

    def _finish_ai(self):
        if self._ai_remaining:
            tr,tc,rest=self._ai_remaining
            if rest:
                b=self.board; r2,c2=tr,tc
                for step in rest:
                    t2,tc2=step[0],step[1]
                    cap=(step[2],step[3]) if step[2] is not None else None
                    if cap: self._spawn(*cell_center(cap[0],cap[1]),C["b_fill"])
                    b=apply_move(b,r2,c2,t2,tc2,cap); r2,c2=t2,tc2
                self.board=b
            self._ai_remaining=None
        self.ai_move=None; self.current_player=PLAYER
        if not self._check_gameover():
            self._log("Ваш ход.",C["text_dim"])
            if self.phys: self._sync_led_state()

    # ── Конец игры ────────────────────────────────────────────────────────────

    def _check_gameover(self):
        w=sum(1 for r in self.board for c in r if is_white(c))
        b=sum(1 for r in self.board for c in r if is_black(c))
        if w==0: self._end(AI); return True
        if b==0: self._end(PLAYER); return True
        if not legal_moves(self.board,self.current_player):
            self._end(AI if self.current_player==PLAYER else PLAYER); return True
        return False

    def _end(self,winner):
        self.game_over=True; self.winner=winner
        msg="Вы победили!" if winner==PLAYER else "ИИ победил."
        self._log(f"=== {msg} ===",C["success"] if winner==PLAYER else C["error"])
        if self.phys:
            col=(0,200,50) if winner==PLAYER else (200,0,50)
            threading.Thread(target=self.phys.flash_all,args=col,kwargs={"times":5},daemon=True).start()

    # ── Утилиты ───────────────────────────────────────────────────────────────

    def _new_game(self):
        self.board=make_board(); self.current_player=PLAYER
        self.selected=None; self.valid_moves=[]; self.valid_caps=[]
        self.game_over=False; self.winner=None; self.ai_thinking=False
        self.ai_move=None; self.awaiting_phys=False
        self.chain_active=False; self.chain_piece=None; self.chain_visited=set()
        self.move_anim=None; self.particles=[]; self.error_flash_t=0
        self.error_msg=""; self.history=[]; self.lift_piece=None; self._ai_remaining=None
        self._dbg_lifted=[]; self._dbg_placed=[]; self._dbg_detail=""
        self.awaiting_setup = bool(self.phys)
        self._setup_missing = set()
        self._setup_extra = set()
        self._setup_prev_signature = None
        self._phys_settle_counter = 0
        self._log("--- Новая игра ---",C["text_dim"])
        if self.phys: self._sync_led_state()

    def _undo(self):
        if not self.history or self.ai_thinking or self.move_anim: return
        if self.current_player==AI: return
        steps=min(2,len(self.history)); snap,pl=self.history[0]
        for _ in range(steps): snap,pl=self.history.pop()
        self.board=snap; self.current_player=pl
        self._deselect(); self.chain_active=False; self.chain_piece=None; self.chain_visited=set()
        self._log("<- Ход отменён",C["text_dim"])
        if self.phys: self._sync_led_state()

    def _set_error(self,msg,frames=120):
        self.error_msg=msg; self.error_flash_t=frames
        self._log(f"! {msg}",C["error"])
        if self.phys:
            self.phys.set_all(*LED["error"])
            def rst():
                time.sleep(1.5)
                if self.phys: self._sync_led_state()
            threading.Thread(target=rst,daemon=True).start()

    def _log(self,text,color):
        self.game_log.add(f"[{time.strftime('%H:%M')}] {text}",color)

    def _spawn(self,x,y,color):
        for _ in range(18): self.particles.append(Particle(x,y,color))

    def _change_debounce(self, delta):
        if not self.phys:
            self._log("Дебаунс доступен только с физической доской.", C["text_dim"])
            return
        new_val = max(3, min(60, self.phys.DEBOUNCE_FRAMES + delta))
        self.phys.set_debounce_frames(new_val)
        self._log(f"DEBOUNCE_FRAMES = {new_val}", C["warning"])

    def _sync_led_state(self):
        if not self.phys:
            return
        if self.awaiting_setup:
            self._led_setup_guidance()
            return
        if self.awaiting_phys and self.ai_move:
            fr, fc, seq = self.ai_move
            tr, tc = seq[-1][0], seq[-1][1]
            self._led_ai_move(fr, fc, tr, tc)
        elif self.chain_active and self.chain_piece:
            self._led_cap_hints(self.chain_piece[0], self.chain_piece[1], self.valid_caps)
        elif self.selected:
            self._led_move_hints(self.selected[0], self.selected[1])
        else:
            self._led_all_pieces()

    def _reset_sync(self):
        self._deselect()
        self.lift_piece = None
        self.error_flash_t = 0
        self.error_msg = ""
        self._dbg_detail = "Ручной сброс/ресинхронизация"
        self._sync_led_state()
        if not self.phys:
            self._log("Ресинхронизация выполнена (режим мышью).", C["success"])
            return
        state = self.phys.force_read_state(timeout=0.7)
        if state:
            self.handle_board_state(state)
            self._log("Ресинхронизация с доской выполнена.", C["success"])
        else:
            self._log("Сброс выполнен, но свежий STATE не получен.", C["warning"])

    def _expected_start_cells(self):
        return {(r, c) for r in range(8) for c in range(8) if self.board[r][c] != EMPTY}

    def _led_setup_guidance(self):
        if not self.phys:
            return
        self.phys.clear_leds()
        for r, c in self._setup_missing:
            self.phys.set_pixel_index(logical_to_phys_idx(r, c), 255, 210, 0)
        for r, c in self._setup_extra:
            self.phys.set_pixel_index(logical_to_phys_idx(r, c), *LED["error"])

    # ── LED ───────────────────────────────────────────────────────────────────

    def _led_all_pieces(self):
        if not self.phys: return
        self.phys.clear_leds()
        for r in range(8):
            for c in range(8):
                p = self.board[r][c]
                if p == EMPTY:
                    continue
                if p == W_KING:
                    col = LED["w_king"]
                elif p == B_KING:
                    col = LED["b_king"]
                else:
                    col = LED["piece"]
                self.phys.set_pixel_index(logical_to_phys_idx(r,c), *col)

    def _led_cap_hints(self,fr,fc,caps):
        if not self.phys: return
        self.phys.clear_leds()
        self.phys.set_pixel_index(logical_to_phys_idx(fr,fc),*LED["lifted"])
        for tr,tc,_,__ in caps:
            self.phys.set_pixel_index(logical_to_phys_idx(tr,tc),*LED["capture"])

    def _led_move_hints(self,fr,fc):
        if not self.phys: return
        self.phys.clear_leds()
        self.phys.set_pixel_index(logical_to_phys_idx(fr,fc),*LED["lifted"])
        for tr,tc in self.valid_moves:
            self.phys.set_pixel_index(logical_to_phys_idx(tr,tc),*LED["move"])
        for tr,tc,_,__ in self.valid_caps:
            self.phys.set_pixel_index(logical_to_phys_idx(tr,tc),*LED["capture"])

    def _led_ai_move(self,fr,fc,tr,tc):
        if not self.phys: return
        self.phys.clear_leds()
        self.phys.set_pixel_index(logical_to_phys_idx(fr,fc),*LED["ai"])
        self.phys.set_pixel_index(logical_to_phys_idx(tr,tc),*LED["ai"])

    # ── Мониторинг физической доски ───────────────────────────────────────────

    def _phys_monitor(self):
        while True:
            ev=self.phys.wait_for_change(timeout=1.0)
            if ev is None: continue
            pygame.event.post(pygame.event.Event(pygame.USEREVENT,{"action":"board_state","state":ev}))

    def handle_board_state(self, raw_state: str):
        if self.game_over or self.move_anim: return
        # Переводим физическую строку в матрицу физических координат
        phys_matrix = _parse_phys_state(raw_state)
        if self.awaiting_setup:
            self._check_start_setup(phys_matrix)
            return
        if self.awaiting_phys and self.ai_move:
            self._check_phys_ai(phys_matrix); return
        if self.current_player==PLAYER and not self.ai_thinking:
            self._detect_phys(phys_matrix)

    def _check_start_setup(self, phys_matrix):
        expected = {(r, c) for r, c in self._expected_start_cells() if is_playable_cell(r, c)}
        actual = {rc for rc in phys_matrix_to_logical_presence(phys_matrix) if is_playable_cell(rc[0], rc[1])}
        missing = expected - actual
        extra = actual - expected
        self._setup_missing = missing
        self._setup_extra = extra

        sig = (tuple(sorted(missing)), tuple(sorted(extra)))
        if sig != self._setup_prev_signature:
            self._setup_prev_signature = sig
            if not missing and not extra:
                self.awaiting_setup = False
                self._log("Расстановка корректна. Игра началась.", C["success"])
                self._sync_led_state()
            else:
                self._led_setup_guidance()
                self._log(
                    f"Расстановка: добавить {len(missing)} / убрать {len(extra)}.",
                    C["warning"],
                )

    def _detect_phys(self, phys_matrix):
        """
        Сравниваем ожидаемое состояние с физическим,
        всё в ЛОГИЧЕСКИХ координатах через маппинг.
        """
        # Строим ожидаемое присутствие в логических координатах
        expected_logical = set()
        for r in range(8):
            for c in range(8):
                if self.board[r][c] != EMPTY:
                    expected_logical.add((r, c))

        # Строим реальное присутствие в логических координатах
        actual_logical = phys_matrix_to_logical_presence(phys_matrix)

        # Только тёмные клетки (шашки стоят только на тёмных)
        expected_logical = {(r,c) for r,c in expected_logical if is_playable_cell(r, c)}
        actual_logical   = {(r,c) for r,c in actual_logical   if is_playable_cell(r, c)}

        lifted = sorted(expected_logical - actual_logical)   # Были, исчезли
        placed = sorted(actual_logical - expected_logical)   # Не было, появились

        # Сохраняем для отладки
        self._dbg_lifted = lifted
        self._dbg_placed = placed

        detail_lines = []

        # ── Одна поднятая, ничего не поставлено — показываем подсказки ──────
        if len(lifted) == 1 and len(placed) == 0:
            fr, fc = lifted[0]
            detail_lines.append(f"Поднята фигура: {_cn(fr,fc)} board[{fr}][{fc}]={self.board[fr][fc]}")

            if not is_white(self.board[fr][fc]):
                self._dbg_detail = '\n'.join(detail_lines)
                self._set_error(f"Фигура {_cn(fr,fc)} принадлежит ИИ!", 120)
                return

            ca = all_captures(self.board, PLAYER)
            if ca and not get_captures(self.board, fr, fc):
                self._dbg_detail = '\n'.join(detail_lines)
                self._set_error("Обязательная рубка! Поднята не та шашка.", 120)
                return

            self.lift_piece = (fr, fc); self.selected = (fr, fc)
            if ca:
                self.valid_caps  = get_captures(self.board, fr, fc)
                self.valid_moves = []
                detail_lines.append(f"Рубок: {len(self.valid_caps)}")
            else:
                self.valid_caps  = []
                self.valid_moves = get_moves(self.board, fr, fc)
                detail_lines.append(f"Ходов: {len(self.valid_moves)}")

            self._dbg_detail = '\n'.join(detail_lines)
            self.error_flash_t = 0
            self._led_move_hints(fr, fc)
            return

        # ── Фигура поставлена (тихий ход) ────────────────────────────────────
        if len(lifted) == 1 and len(placed) == 1:
            fr, fc = lifted[0]
            tr, tc = placed[0]
            detail_lines.append(f"Ход: {_cn(fr,fc)} -> {_cn(tr,tc)}")
            self._dbg_detail = '\n'.join(detail_lines)
            self._phys_settle_counter = 0
            self._phys_move(fr, fc, tr, tc)
            return

        # ── Рубка: убрана своя + срубленная (lifted=2, placed=1) ─────────────
        if len(lifted) == 2 and len(placed) == 1:
            tr, tc = placed[0]
            detail_lines.append(f"Возможная рубка: поставлена на {_cn(tr,tc)}")
            detail_lines.append(f"Поднято: {[_cn(r,c) for r,c in lifted]}")

            for fr, fc in lifted:
                if not is_white(self.board[fr][fc]):
                    continue
                for ctr, ctc, ccr, ccc in get_captures(self.board, fr, fc):
                    if ctr == tr and ctc == tc:
                        # Проверяем что вторая поднятая — это срубленная
                        other = [(r,c) for r,c in lifted if (r,c) != (fr,fc)]
                        detail_lines.append(f"Ожидаемая срубленная: {_cn(ccr,ccc)}, фактически убрана: {[_cn(r,c) for r,c in other]}")
                        if other and other[0] == (ccr, ccc):
                            self._dbg_detail = '\n'.join(detail_lines)
                            self._phys_settle_counter = 0
                            self._phys_cap(fr, fc, tr, tc, ccr, ccc)
                            return

            # Рубка не распознана — пробуем с одной поднятой (срубленную ещё не убрали)
            # Т.е. ситуация: своя фигура улетела, но вражескую ещё не убрали
            detail_lines.append("Рубка не распознана полностью, жду уборки срубленной")
            self._dbg_detail = '\n'.join(detail_lines)
            return

        # ── Только своя поднята и срубленная ещё на месте ──────────────────
        # lifted=1, placed=1 — может быть первый шаг рубки
        # (своя исчезла откуда-то, появилась на новом месте, но враг ещё стоит)
        # Этот случай уже обрабатывается выше как "тихий ход",
        # НО нам нужно проверить — может это рубка без снятия вражеской?
        # Проверим дополнительно:
        if len(lifted) == 1 and len(placed) == 1:
            # Уже обработано выше
            pass

        # ── Всё на месте — сброс ошибки ──────────────────────────────────────
        if len(lifted) == 0 and len(placed) == 0:
            if self.error_flash_t > 0:
                self.error_flash_t = 0; self.error_msg = ""
            if self.lift_piece:
                self.lift_piece = None; self._sync_led_state()
            self._phys_settle_counter = 0
            self._dbg_detail = "Всё на месте"
            return

        # ── Слишком много изменений ───────────────────────────────────────────
        if len(lifted) > 2 or len(placed) > 1:
            # После рубки физическая матрица иногда приходит промежуточным кадром.
            # Даем нескольким кадрам стабилизироваться, прежде чем показывать ошибку.
            self._phys_settle_counter += 1
            if self._phys_settle_counter < 3:
                detail_lines.append(
                    f"Промежуточный кадр ({self._phys_settle_counter}/2), жду стабилизации"
                )
                self._dbg_detail = '\n'.join(detail_lines)
                return
            self._phys_settle_counter = 0
            detail_lines.append(f"Много изменений: поднято={len(lifted)}, поставлено={len(placed)}")
            self._dbg_detail = '\n'.join(detail_lines)
            self._set_error(
                f"Несоответствие: убрано {len(lifted)}, добавлено {len(placed)}. Верните фигуры.",150)

    def _phys_move(self, fr, fc, tr, tc):
        if not is_white(self.board[fr][fc]):
            self._set_error(f"На {_cn(fr,fc)} нет вашей фигуры!", 120); return
        if all_captures(self.board, PLAYER):
            self._set_error("Обязательная рубка!", 120); return
        if (tr, tc) not in get_moves(self.board, fr, fc):
            self._set_error(f"Ход {_cn(fr,fc)}->{_cn(tr,tc)} недопустим!", 150); return
        self.error_flash_t = 0; self.lift_piece = None
        self._do_move(fr, fc, tr, tc)

    def _phys_cap(self, fr, fc, tr, tc, cr, cc):
        if not is_white(self.board[fr][fc]):
            self._set_error(f"На {_cn(fr,fc)} нет вашей фигуры!", 120); return
        ok = any(t==tr and tc_==tc and c==cr and cc_==cc
                 for t,tc_,c,cc_ in get_captures(self.board, fr, fc))
        if not ok:
            self._set_error(f"Рубка недопустима!", 150); return
        self.error_flash_t = 0; self.lift_piece = None
        self._do_cap(fr, fc, tr, tc, cr, cc)

    def _check_phys_ai(self, phys_matrix):
        fr, fc, seq = self.ai_move
        after = apply_sequence(self.board, fr, fc, seq)
        # Ожидаемое физическое состояние после хода ИИ
        expected_logical = {(r,c) for r in range(8) for c in range(8) if after[r][c]!=EMPTY}
        actual_logical   = phys_matrix_to_logical_presence(phys_matrix)
        expected_logical = {(r,c) for r,c in expected_logical if is_playable_cell(r, c)}
        actual_logical   = {(r,c) for r,c in actual_logical   if is_playable_cell(r, c)}
        diffs = len(expected_logical.symmetric_difference(actual_logical))

        if diffs == 0:
            self.error_flash_t = 0; self.board = after
            tr, tc = seq[-1][0], seq[-1][1]
            self._log(f"Ход ИИ {_cn(fr,fc)}->{_cn(tr,tc)} подтверждён", C["text_dim"])
            self.ai_move = None; self.awaiting_phys = False; self.current_player = PLAYER
            if not self._check_gameover(): self._sync_led_state()
        elif diffs <= 2:
            pass  # Почти готово, ждём
        else:
            tr, tc = seq[-1][0], seq[-1][1]
            self._set_error(f"Неверно! ИИ: {_cn(fr,fc)}->{_cn(tr,tc)}, несоответствий: {diffs}", 120)
            self._led_ai_move(fr, fc, tr, tc)


# ═══════════════════════════════════════════════════════════════════════════════
#  МЕНЮ
# ═══════════════════════════════════════════════════════════════════════════════

class MenuScreen:
    def __init__(self, surf):
        self.surf=surf; self.ai_depth=5; self.done=False; self.port=None
        self.ft=find_unicode_font(48,bold=True); self.fs2=find_unicode_font(16)
        self.fl=find_unicode_font(14,bold=True); self.fb=find_unicode_font(14,bold=True)
        self.fsm=find_unicode_font(12)
        cx=WIN_W//2
        self.btn_start=Button((cx-120,440,240,50),">> Начать игру",C["btn_new"],C["btn_hover"])
        self.btn_quit =Button((cx-120,508,240,50),"XX Выход",C["btn_quit"],(160,50,50))
        self.sx=cx-150; self.sy=368; self.sw=300; self.drag=False
        self.ports=self._detect(); self.pidx=0
        self.bg=[{"r":random.uniform(0,WIN_H),"c":random.uniform(0,WIN_W),
                   "v":random.uniform(0.3,1.2),
                   "p":random.choice([W_MAN,B_MAN,W_KING,B_KING]),
                   "a":random.randint(15,40)} for _ in range(14)]

    def _detect(self):
        try:
            import serial.tools.list_ports
            return [p.device for p in serial.tools.list_ports.comports()]+["Без доски"]
        except: return ["Без доски"]

    def handle_event(self,event):
        if self.btn_start.handle_event(event):
            self.port=self.ports[self.pidx] if self.ports[self.pidx]!="Без доски" else None
            self.done=True
        if self.btn_quit.handle_event(event):
            pygame.event.post(pygame.event.Event(pygame.QUIT))
        if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
            if self.sx<=event.pos[0]<=self.sx+self.sw and self.sy-10<=event.pos[1]<=self.sy+20:
                self.drag=True; self._upd(event.pos[0])
            cx=WIN_W//2-120
            if pygame.Rect(cx+220,235,30,26).collidepoint(event.pos): self.pidx=(self.pidx+1)%len(self.ports)
            if pygame.Rect(cx-30,235,30,26).collidepoint(event.pos):  self.pidx=(self.pidx-1)%len(self.ports)
        if event.type==pygame.MOUSEBUTTONUP: self.drag=False
        if event.type==pygame.MOUSEMOTION and self.drag: self._upd(event.pos[0])

    def _upd(self,x):
        t=max(0.0,min(1.0,(x-self.sx)/self.sw)); self.ai_depth=max(1,min(9,round(t*8)+1))

    def update(self,mp):
        self.btn_start.update(mp); self.btn_quit.update(mp)
        for bp in self.bg:
            bp["r"]+=bp["v"]
            if bp["r"]>WIN_H+50: bp["r"]=-50

    def draw(self):
        self.surf.fill(C["bg"])
        for bp in self.bg:
            s=pygame.Surface((CELL,CELL),pygame.SRCALPHA)
            col=(*(C["w_fill"] if is_white(bp["p"]) else C["b_fill"]),bp["a"])
            pygame.gfxdraw.filled_circle(s,CELL//2,CELL//2,CELL//2-5,col); self.surf.blit(s,(int(bp["c"])-CELL//2,int(bp["r"])-CELL//2))
        cx=WIN_W//2
        def blit_center(f,txt,col,y):
            s=f.render(txt,True,col); self.surf.blit(s,s.get_rect(center=(cx,y)))
        blit_center(self.ft,"ШАШКИ",C["text"],128)
        blit_center(self.fs2,"Умная доска + pygame",C["text_dim"],182)
        pygame.draw.line(self.surf,C["panel_border"],(cx-200,206),(cx+200,206),1)
        blit_center(self.fl,"ФИЗИЧЕСКАЯ ДОСКА:",C["text_dim"],224)
        pt=self.ports[self.pidx] if self.ports else "Нет портов"
        px2=cx-120; py2=240
        box=pygame.Rect(px2,py2-4,240,28)
        pygame.draw.rect(self.surf,C["panel"],box,border_radius=6)
        pygame.draw.rect(self.surf,C["panel_border"],box,1,border_radius=6)
        ps=self.fl.render(pt,True,C["accent"]); self.surf.blit(ps,ps.get_rect(center=box.center))
        for txt,rx in [("<",px2-28),(">",px2+243)]:
            ar=pygame.Rect(rx,py2-3,24,24); pygame.draw.rect(self.surf,C["btn_undo"],ar,border_radius=5)
            self.surf.blit(self.fsm.render(txt,True,C["text"]),self.fsm.render(txt,True,C["text"]).get_rect(center=ar.center))
        blit_center(self.fl,"СЛОЖНОСТЬ ИИ:",C["text_dim"],322)
        levels={1:"Новичок",3:"Легкий",5:"Средний",7:"Сложный",9:"Эксперт"}
        lv_col={1:C["success"],3:C["accent"],5:C["warning"],7:C["error"],9:(220,50,50)}
        cl=min(levels,key=lambda k:abs(k-self.ai_depth))
        blit_center(self.fb,levels[cl],lv_col.get(cl,C["text"]),340)
        sy=self.sy; tt=(self.ai_depth-1)/8; hx=self.sx+int(tt*self.sw); fc2=lv_col.get(cl,C["accent"])
        pygame.draw.rect(self.surf,C["panel_border"],(self.sx,sy,self.sw,6),border_radius=3)
        pygame.draw.rect(self.surf,fc2,(self.sx,sy,hx-self.sx,6),border_radius=3)
        pygame.gfxdraw.filled_circle(self.surf,hx,sy+3,10,fc2); pygame.gfxdraw.aacircle(self.surf,hx,sy+3,10,fc2)
        for v in range(1,10):
            tx=self.sx+int((v-1)/8*self.sw)
            pygame.draw.line(self.surf,C["text_dim"],(tx,sy+8),(tx,sy+14),1)
            self.surf.blit(self.fsm.render(str(v),True,C["text_dim"]),self.fsm.render(str(v),True,C["text_dim"]).get_rect(centerx=tx,y=sy+16))
        self.btn_start.draw(self.surf,self.fb); self.btn_quit.draw(self.surf,self.fb)
        for i,tip in enumerate(["Мышь / физическая доска","Поднять шашку -> подсветка ходов","F1 -> отладка  Ctrl+Z -> отмена"]):
            self.surf.blit(self.fsm.render(tip,True,C["text_dim"]),self.fsm.render(tip,True,C["text_dim"]).get_rect(center=(cx,WIN_H-72+i*18)))

def draw_title_bar(surf, title_font, small_font, connected, debug_active):
    pygame.draw.rect(surf, (18, 22, 34), (0, 0, surf.get_width(), TITLE_BAR_H))
    pygame.draw.line(surf, C["panel_border"], (0, TITLE_BAR_H - 1), (surf.get_width(), TITLE_BAR_H - 1), 1)
    dot = C["success"] if connected else C["text_dim"]
    pygame.draw.circle(surf, dot, (14, TITLE_BAR_H // 2), 5)
    mode = "DEBUG ON" if debug_active else "DEBUG OFF"
    tx = title_font.render(TITLE, True, C["text"])
    sx = small_font.render(f"{mode}  |  перетаскивайте окно за верхнюю панель", True, C["text_dim"])
    surf.blit(tx, (28, 6))
    surf.blit(sx, (tx.get_width() + 42, 10))


# ═══════════════════════════════════════════════════════════════════════════════
#  ГЛАВНЫЙ ЦИКЛ
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    port_arg   = next((a for a in sys.argv[1:] if not a.startswith("--")), None)
    open_debug = "--debug" in sys.argv
    pygame.init()
    update_debug_layout(pygame.display.Info().current_w)
    pygame.display.set_caption(TITLE)
    icon=pygame.Surface((32,32)); icon.fill((30,30,50))
    pygame.draw.circle(icon,C["w_fill"],(16,16),12); pygame.display.set_icon(icon)
    screen=pygame.display.set_mode((WIN_W,WIN_H),pygame.NOFRAME)
    clock=pygame.time.Clock()

    if port_arg is None:
        menu=MenuScreen(screen)
        while not menu.done:
            for event in pygame.event.get():
                if event.type==pygame.QUIT: pygame.quit(); sys.exit()
                if event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE: pygame.quit(); sys.exit()
                menu.handle_event(event)
            menu.update(pygame.mouse.get_pos()); menu.draw()
            pygame.display.flip(); clock.tick(FPS)
        port=menu.port; ai_depth=menu.ai_depth
    else:
        port=port_arg; ai_depth=5

    phys=None
    if port and BOARD_LIB_OK:
        try: phys=SmartChessBoard(port); time.sleep(1)
        except Exception as e: print(f"[Main] Ошибка доски: {e}")

    game=GameScreen(screen,phys,ai_depth=ai_depth)
    debug=DebugWindow(game)
    title_font = find_unicode_font(17, bold=True)
    title_small = find_unicode_font(12)
    if open_debug: debug.open()
    pygame.display.set_caption(TITLE+(f" [{port}]" if port else " [мышь]"))

    running=True
    dragging_window = False
    drag_start_mouse = (0, 0)
    drag_start_win = (0, 0)
    while running:
        surf=pygame.display.get_surface(); game.surf=surf; ox=WIN_W+4
        for event in pygame.event.get():
            if event.type==pygame.QUIT: running=False
            elif event.type==pygame.KEYDOWN:
                if   event.key==pygame.K_ESCAPE: running=False
                elif event.key==pygame.K_F11:    pygame.display.toggle_fullscreen()
                elif event.key==pygame.K_F1:
                    debug.toggle(); surf=pygame.display.get_surface(); game.surf=surf
                elif event.key==pygame.K_n:      game._new_game()
                elif event.key==pygame.K_z and pygame.key.get_mods()&pygame.KMOD_CTRL: game._undo()
            elif event.type==pygame.USEREVENT:
                action=event.__dict__.get("action")
                if   action=="ai_move":     game.ai_move_ready(event.__dict__["move"])
                elif action=="player_wins": game._end(PLAYER)
                elif action=="board_state": game.handle_board_state(event.__dict__["state"])
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if pygame.Rect(0, 0, surf.get_width(), TITLE_BAR_H).collidepoint(event.pos):
                    if hasattr(pygame.display, "get_window_position") and hasattr(pygame.display, "set_window_position"):
                        dragging_window = True
                        drag_start_mouse = event.pos
                        drag_start_win = pygame.display.get_window_position()
                        continue
                result=game.handle_event(event)
                if result: debug.toggle(); surf=pygame.display.get_surface(); game.surf=surf
                if debug.active: debug.handle_event(event,ox)
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                dragging_window = False
                result=game.handle_event(event)
                if result: debug.toggle(); surf=pygame.display.get_surface(); game.surf=surf
                if debug.active: debug.handle_event(event,ox)
            elif event.type == pygame.MOUSEMOTION and dragging_window:
                mx, my = event.pos
                dx, dy = mx - drag_start_mouse[0], my - drag_start_mouse[1]
                pygame.display.set_window_position(drag_start_win[0] + dx, drag_start_win[1] + dy)
            else:
                result=game.handle_event(event)
                if result: debug.toggle(); surf=pygame.display.get_surface(); game.surf=surf
                if debug.active: debug.handle_event(event,ox)

        game.update(); debug.update(); game.draw()
        if debug.active:
            pygame.draw.rect(surf,(8,10,16),(WIN_W,0,6,max(WIN_H,DBG_H)))
            debug.draw(surf,ox)
        draw_title_bar(surf, title_font, title_small, bool(phys), debug.active)
        pygame.display.flip(); clock.tick(FPS)

    if phys: phys.clear_leds(); phys.close()
    pygame.quit(); sys.exit()


if __name__=="__main__":
    main()
