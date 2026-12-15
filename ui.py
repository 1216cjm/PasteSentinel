# -*- coding: utf-8 -*-
"""粘贴哨兵 - 界面（Windows 风格 / 白底 / 单一主色）

对外提供：
- ResultDialog  扫描结果弹窗
- toast         角落小提示
- notice        屏幕中间的显眼提示卡（新手期用）
- FloatingBall  右下角悬浮球
- show_welcome  三步教程卡

踩过的坑，别改回去：
- Windows 上先 resizable(False, False) 再 geometry()，窗口会卡在 200x200。
  正确顺序：geometry() + update()，再锁尺寸。
- tk.Button 会被系统主题接管，背景色画不出来。按钮一律用 Frame+Label 自己画。
"""

import tkinter as tk
import os
import math

import theme
from theme import (BG, BG_SOFT, BG_HOVER, BORDER, BORDER_DARK,
                   TEXT, TEXT_DIM, TEXT_FAINT, TEXT_LINK,
                   ACCENT, ACCENT_DARK, ACCENT_FG,
                   BTN_BG, BTN_BG_HOVER, BTN_BORDER, BTN_BORDER_MAIN,
                   BALL_BG, BALL_BG_HOVER,
                   SEV_HIGH, SEV_MED, SEV_LOW,
                   FG, FG_DIM, FG_FAINT, GREEN, GREEN_FG, AMBER, RED, BLUE,
                   px)

# 兼容旧名字
OFFSCREEN = False
MUTE = False

# 应用图标路径，由 main.py 在启动时设置
APP_ICON = None


def apply_icon(win):
    if not APP_ICON:
        return
    try:
        win.iconbitmap(APP_ICON)
    except Exception:
        pass


def reveal(win):
    """显示窗口时不闪。

    直接 deiconify 会先出现一个空白框，等下一次重绘才有内容。
    这里先以全透明显示，等布局和绘制都完成，再恢复不透明。
    """
    try:
        win.attributes("-alpha", 0.0)
    except Exception:
        pass
    try:
        win.deiconify()
        win.update_idletasks()
        win.update()
    except Exception:
        pass
    try:
        win.attributes("-alpha", 1.0)
    except Exception:
        pass

SEV_COLOR = {"high": SEV_HIGH, "medium": SEV_MED, "low": SEV_LOW}


def _pick_font():
    return theme.cjk_ui()


def _fonts():
    return theme.fonts()


def _mix(color, other, ratio):
    def parts(c):
        c = c.lstrip("#")
        return [int(c[i:i + 2], 16) for i in (0, 2, 4)]
    a, b = parts(color), parts(other)
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * ratio) for i in range(3))


# ---------------------------------------------------------------- 按钮
class FlatButton(tk.Frame):
    """自绘按钮，Windows 风格：白底 + 1px 边框 + 深色字，不用彩色填充。

    kind: primary（边框更深、字更粗）/ secondary / text（纯文字）
    """

    def __init__(self, parent, text, command, kind="secondary",
                 font=None, padx_v=18, pady_v=8, fg=None):
        self.kind = kind
        if kind == "text":
            bg, border, hover = BG, BG, BG_HOVER
            fg_ = fg or TEXT
        else:
            bg = BTN_BG
            border = BTN_BORDER_MAIN if kind == "primary" else BTN_BORDER
            hover = BTN_BG_HOVER
            fg_ = fg or TEXT

        self._bg = bg
        self._hover = hover
        self._cmd = command
        super().__init__(parent, bg=border, cursor="hand2")
        self._label = tk.Label(self, text=text, bg=bg, fg=fg_,
                               font=font or _fonts()["ui"],
                               padx=px(padx_v), pady=px(pady_v), cursor="hand2")
        if kind == "text":
            self._label.pack()
        else:
            self._label.pack(padx=px(1), pady=px(1))
        for w in (self, self._label):
            w.bind("<Button-1>", self._click)
            w.bind("<Enter>", self._enter)
            w.bind("<Leave>", self._leave)

    def _click(self, _e):
        if self._cmd:
            self._cmd()

    def _enter(self, _e):
        self.configure(bg=self._hover)
        self._label.configure(bg=self._hover)

    def _leave(self, _e):
        self.configure(bg=self._bg)
        self._label.configure(bg=self._bg)


def activate(win):
    """把新窗口真正推到前台。

    Windows 默认禁止后台程序抢前台，只调用 SetForegroundWindow 常常无效，
    表现就是"要点一下窗口外面，才能点窗口里的按钮"。
    这里用 AttachThreadInput 挂到当前前台线程上，再抢，成功率最高。
    """
    try:
        win.update_idletasks()
        win.deiconify()
        win.lift()
        hwnd = int(win.wm_frame(), 16)
        from ctypes import windll
        user32 = windll.user32
        kernel32 = windll.kernel32
        try:
            user32.AllowSetForegroundWindow(-1)  # ASFW_ANY
        except Exception:
            pass

        cur_tid = kernel32.GetCurrentThreadId()
        fg = user32.GetForegroundWindow()
        fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        attached = False
        if fg_tid and fg_tid != cur_tid:
            try:
                attached = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
            except Exception:
                attached = False
        try:
            user32.SetForegroundWindow(hwnd)
            user32.BringWindowToTop(hwnd)
            try:
                user32.SetFocus(hwnd)
            except Exception:
                pass
        finally:
            if attached:
                try:
                    user32.AttachThreadInput(cur_tid, fg_tid, False)
                except Exception:
                    pass
    except Exception:
        pass


def drop_grab(win):
    """清掉可能残留的 grab。

    右键菜单关掉后，Tk 有时还留着鼠标 grab，导致新窗口"点不动"，
    必须先去别处点一下。这里主动释放一次。
    """
    try:
        win.grab_release()
    except Exception:
        pass


def _hairline(parent, pady=(0, 0)):
    return tk.Frame(parent, bg=BORDER, height=1)


# ---------------------------------------------------------------- 结果弹窗
class ResultDialog:
    """扫描结果。show() 返回：replace / copy / cancel / ignore"""

    def __init__(self, root, findings, text, engine_mod, on_ignore=None):
        self.root = root
        self.findings = findings
        self.text = text
        self.engine = engine_mod
        self.on_ignore = on_ignore
        self.choice = "cancel"
        self.f = _fonts()
        self._build()

    def _build(self):
        n = len(self.findings)
        width = px(660)

        win = tk.Toplevel(self.root)
        win.withdraw()          # 先藏起来，摆好位置尺寸再显示，避免"闪一下"
        apply_icon(win)
        self.win = win
        win.title("粘贴哨兵")
        win.configure(bg=BG)
        # 不再置顶：置顶的弹窗会盖住别的程序（用户反馈过）

        outer = tk.Frame(win, bg=BG, padx=px(24), pady=px(20))
        outer.pack(fill="both", expand=True)

        # 标题
        tk.Label(outer, text="发现 %d 处需要留意的内容" % n, bg=BG, fg=TEXT,
                 font=self.f["title"]).pack(anchor="w")

        counts = {}
        for x in self.findings:
            counts[x.severity] = counts.get(x.severity, 0) + 1
        bits = []
        for sev, label in (("high", "高危"), ("medium", "注意"), ("low", "提示")):
            if counts.get(sev):
                bits.append("%s %d" % (label, counts[sev]))
        sub = tk.Frame(outer, bg=BG)
        sub.pack(fill="x", pady=(px(6), px(14)))
        tk.Label(sub, text="    ".join(bits), bg=BG, fg=TEXT_DIM,
                 font=self.f["small"]).pack(side="left")
        tk.Label(sub, text="仅在本机检查，内容不会上传", bg=BG, fg=TEXT_FAINT,
                 font=self.f["small"]).pack(side="right")

        # 列表：细边框 + 浅灰底 + 网格对齐（列宽固定，否则长短不一会错位）
        box = tk.Frame(outer, bg=BORDER_DARK)
        box.pack(fill="both", expand=True)
        inner = tk.Frame(box, bg=BG_SOFT, padx=px(14), pady=px(10))
        inner.pack(fill="both", expand=True, padx=px(1), pady=px(1))

        grid = tk.Frame(inner, bg=BG_SOFT)
        grid.pack(fill="x")
        # 列宽按实际文字宽度算；内容列吃掉剩余宽度，行号靠右
        from tkinter import font as tkfont
        name_font = tkfont.Font(font=self.f["body_b"])
        small_font = tkfont.Font(font=self.f["small"])
        name_w = max([name_font.measure(x.name) for x in self.findings[:10]] or [0]) + px(20)
        line_w = small_font.measure("第 10 行") + px(8)
        grid.grid_columnconfigure(0, minsize=px(9))    # 左侧色条
        grid.grid_columnconfigure(1, minsize=name_w)   # 类型
        grid.grid_columnconfigure(2, minsize=px(0))    # 打码后的内容（自然宽度）
        grid.grid_columnconfigure(3, minsize=line_w)   # 行号
        grid.grid_columnconfigure(4, weight=1)         # 空白垫片，把前面几列压紧

        for idx, x in enumerate(self.findings[:10]):
            line_no = self.engine.line_of(self.text, x.start)
            tk.Frame(grid, bg=SEV_COLOR.get(x.severity, TEXT_FAINT),
                     width=px(3)).grid(row=idx, column=0, sticky="ns",
                                       padx=(0, px(6)), pady=px(2))
            tk.Label(grid, text=x.name, bg=BG_SOFT, fg=TEXT,
                     font=self.f["body_b"]).grid(row=idx, column=1, sticky="w",
                                                 padx=(px(6), px(14)), pady=px(5))
            tk.Label(grid, text=x.preview, bg=BG_SOFT, fg=TEXT_DIM,
                     font=self.f["body"]).grid(row=idx, column=2, sticky="w",
                                               padx=(0, px(16)), pady=px(5))
            tk.Label(grid, text="第 %d 行" % line_no, bg=BG_SOFT, fg=TEXT_DIM,
                     font=self.f["small"]).grid(row=idx, column=3, sticky="w",
                                                pady=px(5))

        if n > 10:
            tk.Label(inner, text="……另有 %d 处未列出" % (n - 10), bg=BG_SOFT,
                     fg=TEXT_FAINT, font=self.f["small"]).pack(anchor="w", pady=(px(6), 0))

        # "以后不再提醒"：名字太长就只写条数，避免被窗口边缘截断
        link_text = None
        if self.on_ignore:
            names = sorted({x.name for x in self.findings})
            if len(names) == 1:
                link_text = "不再提醒「%s」" % names[0]
            else:
                link_text = "不再提醒这 %d 类" % len(names)

        _hairline(outer).pack(fill="x", pady=(px(14), 0))

        # 按钮行：左边"这次跳过 / 不再提醒"，右边按钮组
        foot = tk.Frame(outer, bg=BG)
        foot.pack(fill="x", pady=(px(14), 0))
        link_font = (self.f["small"][0], self.f["small"][1], "underline")
        left = tk.Frame(foot, bg=BG)
        left.pack(side="left")

        skip = tk.Label(left, text="这次跳过", bg=BG, fg=TEXT_LINK,
                        font=link_font, cursor="hand2")
        skip.pack(side="left", pady=px(6))
        skip.bind("<Button-1>", lambda e: self._on_skip())

        if link_text:
            tk.Label(left, text="   ·   ", bg=BG, fg=TEXT_FAINT,
                     font=self.f["small"]).pack(side="left")
            link = tk.Label(left, text=link_text, bg=BG, fg=TEXT_LINK,
                            font=link_font, cursor="hand2")
            link.pack(side="left", pady=px(6))
            link.bind("<Button-1>", lambda e: self._on_ignore())
        FlatButton(foot, "取消", self._on_cancel, "text",
                   self.f["ui"], 12, 9).pack(side="right")
        FlatButton(foot, "仍然复制原文", self._on_copy, "secondary",
                   self.f["ui"], 16, 9).pack(side="right", padx=(px(10), 0))
        FlatButton(foot, "全部替换后再复制", self._on_replace, "primary",
                   self.f["ui_b"], 20, 9).pack(side="right", padx=(px(10), 0))

        win.bind("<Return>", lambda e: self._on_replace())
        win.bind("<Escape>", lambda e: self._on_cancel())
        win.protocol("WM_DELETE_WINDOW", self._on_cancel)

        # 尺寸与位置：宽度跟着内容走，不要固定成一整块空白的 660
        win.update_idletasks()
        h = win.winfo_reqheight()
        width = min(max(win.winfo_reqwidth(), px(460)), px(780))
        if OFFSCREEN:
            x, y = -4000, -4000
        else:
            sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
            h = min(h, sh - px(80))
            # 用户要求：弹窗一律出现在屏幕正中间
            x = (sw - width) // 2
            y = (sh - h) // 2
        self._geom = "%dx%d+%d+%d" % (width, h, x, y)
        win.geometry(self._geom)

    # ---- 按钮 ----
    def _on_replace(self):
        self.choice = "replace"
        self.win.destroy()

    def _on_copy(self):
        self.choice = "copy"
        self.win.destroy()

    def _on_cancel(self):
        self.choice = "cancel"
        self.win.destroy()

    def _on_ignore(self):
        self.choice = "ignore"
        self.win.destroy()

    def _on_skip(self):
        self.choice = "skip"
        self.win.destroy()

    # ---- 显示 ----
    def show(self):
        self.win.geometry(self._geom)
        if not OFFSCREEN:
            reveal(self.win)
        else:
            self.win.deiconify()
            self.win.update()
        self.win.resizable(False, False)
        if not OFFSCREEN:
            drop_grab(self.root)
            activate(self.win)
            self.win.focus_force()
            self.win.grab_set()
        self.win.wait_window()
        return self.choice


# ---------------------------------------------------------------- 小球菜单面板
_panel_holder = {"win": None}


class BallPanel:
    """右键小球弹出来的白色面板。

    不用 tk.Menu：它在 Windows 上行为不稳（有时点了没反应），
    而且样式也跟其他窗口不一致。自己画一个，颜色、间距、点击全可控。
    """

    def __init__(self, root, items, x, y):
        # 同一时间只允许一个面板：先把旧的关掉
        prev = _panel_holder.get("win")
        if prev is not None:
            prev.close()
        _panel_holder["win"] = self

        self.f = _fonts()
        self._armed = False
        self._closed = False

        win = tk.Toplevel(root)
        win.withdraw()
        self.win = win
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=BORDER_DARK)

        outer = tk.Frame(win, bg=BG, padx=px(5), pady=px(5))
        outer.pack(padx=px(1), pady=px(1))

        for it in items:
            if it.get("separator"):
                tk.Frame(outer, bg=BORDER, height=1).pack(fill="x", pady=px(4))
            else:
                self._row(outer, it)

        win.update_idletasks()
        w, h = win.winfo_width(), win.winfo_height()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        # 标准右键菜单习惯：从鼠标位置往右下方展开，碰边就收回来
        x = min(max(x + px(2), 8), max(sw - w - 8, 8))
        y = min(max(y + px(2), 8), max(sh - h - 8, 8))
        win.geometry("%dx%d+%d+%d" % (w, h, x, y))
        win.deiconify()
        win.update()

        win.bind("<Escape>", lambda e: self.close())
        win.bind("<FocusOut>", self._maybe_close)
        win.after(250, self._arm)
        win.after(10000, self.close)   # 兜底：万一没收到失焦事件，10 秒后自动关

        if os.environ.get("PASTE_DEBUG"):
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       "_panel_rows.txt"), "w", encoding="utf-8") as fh:
                    base = outer.winfo_rooty()
                    for w in outer.winfo_children():
                        fh.write("%s\t%d\t%d\n" % (w.winfo_class(), w.winfo_rooty() - base,
                                                   w.winfo_height()))
            except Exception:
                pass

        try:
            activate(win)
        except Exception:
            pass

    def _arm(self):
        self._armed = True

    def _maybe_close(self, _e=None):
        if self._armed:
            self.close()

    def _row(self, parent, item):
        row = tk.Frame(parent, bg=BG, cursor="hand2")
        row.pack(fill="x")
        text = item.get("label", "")
        if item.get("checked") is not None:
            text = ("✔   " if item["checked"] else "      ") + text
        lab = tk.Label(row, text=text, bg=BG, fg=TEXT, font=self.f["body"],
                       anchor="w", padx=px(12), pady=px(7), cursor="hand2")
        lab.pack(fill="x")

        def enter(_e):
            row.configure(bg=BG_HOVER)
            lab.configure(bg=BG_HOVER)

        def leave(_e):
            row.configure(bg=BG)
            lab.configure(bg=BG)

        def click(_e):
            if os.environ.get("PASTE_DEBUG"):
                try:
                    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                           "_panel_click.txt"), "a", encoding="utf-8") as fh:
                        fh.write("%s\n" % item.get("label", ""))
                except Exception:
                    pass
            self.close()
            cb = item.get("command")
            if cb:
                cb()

        for w in (row, lab):
            w.bind("<Enter>", enter)
            w.bind("<Leave>", leave)
            w.bind("<Button-1>", click)

    def close(self):
        if self._closed:
            return
        self._closed = True
        if _panel_holder.get("win") is self:
            _panel_holder["win"] = None
        try:
            self.win.destroy()
        except Exception:
            pass


# ---------------------------------------------------------------- 小提示（角落）
_toast_holder = {"win": None}


def toast(root, text, kind="ok", ms=1800):
    if MUTE:
        return
    old = _toast_holder.get("win")
    if old is not None:
        try:
            old.destroy()
        except Exception:
            pass

    color = {"ok": TEXT_DIM, "warn": SEV_MED, "info": TEXT_DIM}.get(kind, TEXT_DIM)
    f = _fonts()
    win = tk.Toplevel(root)
    _toast_holder["win"] = win
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.configure(bg=BORDER_DARK)

    frame = tk.Frame(win, bg=BG, padx=px(14), pady=px(9))
    frame.pack(padx=px(1), pady=px(1))
    tk.Label(frame, text="●", bg=BG, fg=color, font=f["small"]).pack(side="left")
    tk.Label(frame, text="  " + text, bg=BG, fg=TEXT,
             font=f["body"]).pack(side="left")

    win.update_idletasks()
    w, h = win.winfo_width(), win.winfo_height()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    win.geometry("+%d+%d" % (sw - w - px(24), sh - h - px(60)))
    win.after(ms, win.destroy)


# ---------------------------------------------------------------- 提示卡（居中）
_notice_holder = {"win": None}


def notice(root, title, body="", kind="ok", ms=6000):
    """比 toast 显眼的提示卡，新手期用来确认"它真的在工作"。"""
    if MUTE:
        return None

    old = _notice_holder.get("win")
    if old is not None:
        try:
            old.destroy()
        except Exception:
            pass

    color = {"ok": TEXT_DIM, "warn": SEV_MED, "info": TEXT_DIM, "bad": SEV_HIGH}.get(kind, TEXT_DIM)
    f = _fonts()

    win = tk.Toplevel(root)
    _notice_holder["win"] = win
    win.overrideredirect(True)
    win.attributes("-topmost", True)
    win.configure(bg=BORDER_DARK)

    inner = tk.Frame(win, bg=BG, padx=px(22), pady=px(18))
    inner.pack(padx=px(1), pady=px(1))

    head = tk.Frame(inner, bg=BG)
    head.pack(anchor="w")
    tk.Label(head, text="●", bg=BG, fg=color, font=f["small"]).pack(side="left")
    tk.Label(head, text="  " + title, bg=BG, fg=TEXT,
             font=f["title"]).pack(side="left")
    if body:
        tk.Label(inner, text=body, bg=BG, fg=TEXT_DIM, font=f["body"],
                 justify="left", wraplength=px(380)).pack(anchor="w", pady=(px(8), 0))
    tk.Label(inner, text="点一下关掉", bg=BG, fg=TEXT_FAINT,
             font=f["small"]).pack(anchor="w", pady=(px(12), 0))

    def close(_e=None):
        try:
            win.destroy()
        except Exception:
            pass

    def bind_click(w):
        w.bind("<Button-1>", close)
        for c in w.winfo_children():
            bind_click(c)

    win.update_idletasks()
    w, h = win.winfo_width(), win.winfo_height()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    if OFFSCREEN:
        win.geometry("%dx%d+%d+%d" % (w, h, -4000, -4000))
        return win
    x = (sw - w) // 2
    y = min(max(int(sh * 0.62) - h // 2, 8), sh - h - 8)
    win.geometry("+%d+%d" % (x, y))

    bind_click(inner)
    win.after(ms, close)
    return win


# ---------------------------------------------------------------- 画圆角矩形
def _round_rect(cv, x1, y1, x2, y2, r, **kw):
    """在 Canvas 上画一个圆角矩形，返回 item id。"""
    pts = []
    steps = 6
    corners = [
        (x2 - r, y1 + r, -90),   # 右上
        (x2 - r, y2 - r, 0),     # 右下
        (x1 + r, y2 - r, 90),    # 左下
        (x1 + r, y1 + r, 180),   # 左上
    ]
    for cx, cy, start in corners:
        for i in range(steps + 1):
            a = math.radians(start + 90.0 * i / steps)
            pts.extend([cx + r * math.cos(a), cy + r * math.sin(a)])
    return cv.create_polygon(pts, **kw)


# ---------------------------------------------------------------- 悬浮球
class FloatingBall:
    """右下角小圆球：看得见、点一下就检查。"""

    KEY = "#010203"

    def __init__(self, root, on_check, on_menu, on_move, pos=None):
        self.root = root
        self._on_check = on_check
        self._on_menu = on_menu
        self._on_move = on_move
        self._drag = None
        self._moved = False
        self._size = px(56)
        f = _fonts()

        win = tk.Toplevel(root)
        self.win = win
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        try:
            win.configure(bg=self.KEY)
            win.attributes("-transparentcolor", self.KEY)
            bg = self.KEY
        except Exception:
            win.configure(bg=BG)
            bg = BG

        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        s = self._size
        if pos:
            x, y = int(pos[0]), int(pos[1])
        else:
            x, y = sw - s - px(12), sh - s - px(150)
        x = min(max(x, 0), sw - s)
        y = min(max(y, 0), sh - s)
        self._pos = (x, y)
        win.geometry("%dx%d+%d+%d" % (s, s, x, y))

        cv = tk.Canvas(win, width=s, height=s, bg=bg,
                       highlightthickness=0, cursor="hand2")
        cv.pack(fill="both", expand=True)
        self.canvas = cv

        # 优先用 PIL 生成"超采样"图标：Tk 画布的线条没有抗锯齿，会发毛。
        self._photo = self._make_photo(s, hover=False)
        self._photo_hover = self._make_photo(s, hover=True)

        if self._photo is not None:
            self._img_id = cv.create_image(s // 2, s // 2, image=self._photo)
            self._tile = None
        else:
            # 没有 PIL 时的退路：用画布画（边缘会有点锯齿）
            pad = px(2)
            _round_rect(cv, pad, pad, s - pad, s - pad, s * 0.28,
                        fill="#FFFFFF", outline="#C4CCD4", width=px(1))
            inset = px(5)
            self._tile = _round_rect(cv, inset, inset, s - inset, s - inset,
                                     s * 0.23, fill=BALL_BG, outline="")
            cx, cy = s / 2.0, s / 2.0
            hw = s * 0.185
            top = cy - s * 0.215
            bottom = cy + s * 0.235
            shoulder = top + s * 0.085
            cv.create_polygon(
                cx, top,
                cx + hw, shoulder,
                cx + hw, cy + s * 0.02,
                cx, bottom,
                cx - hw, cy + s * 0.02,
                cx - hw, shoulder,
                fill="#FFFFFF", outline="", smooth=True, splinesteps=24)
            cv.create_line(cx - s * 0.09, cy + s * 0.015,
                           cx - s * 0.02, cy + s * 0.08,
                           cx + s * 0.105, cy - s * 0.07,
                           fill=BALL_BG, width=max(px(2), 2),
                           capstyle="round", joinstyle="round")

        cv.bind("<Button-1>", self._press)
        cv.bind("<B1-Motion>", self._drag_move)
        cv.bind("<ButtonRelease-1>", self._release)
        cv.bind("<Button-3>", self._menu)
        cv.bind("<Enter>", self._on_enter)
        cv.bind("<Leave>", self._on_leave)

    def _make_photo(self, size, hover=False):
        """用 PIL 画 4 倍大的图，再缩小，边缘平滑。"""
        try:
            from PIL import Image, ImageDraw, ImageTk
        except Exception:
            return None
        S = size * 4
        img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)

        # 白色圆角底
        pad = int(S * 0.03)
        d.rounded_rectangle([pad, pad, S - pad, S - pad],
                            radius=int(S * 0.27),
                            fill=(255, 255, 255, 255),
                            outline=(196, 204, 212, 255),
                            width=max(1, int(S * 0.012)))
        # 深色圆角块
        inset = int(S * 0.095)
        tile = (91, 100, 110) if hover else (71, 79, 88)
        d.rounded_rectangle([inset, inset, S - inset, S - inset],
                            radius=int(S * 0.22), fill=tile + (255,))

        # 白色盾牌
        cx, cy = S / 2.0, S / 2.0
        hw = S * 0.185
        top = cy - S * 0.215
        bottom = cy + S * 0.235
        shoulder = top + S * 0.085
        pts = [
            (cx, top), (cx + hw, shoulder), (cx + hw, cy + S * 0.02),
            (cx, bottom), (cx - hw, cy + S * 0.02), (cx - hw, shoulder),
        ]
        d.polygon(pts, fill=(255, 255, 255, 255))
        # 对勾
        d.line([(cx - S * 0.09, cy + S * 0.015),
                (cx - S * 0.02, cy + S * 0.08),
                (cx + S * 0.105, cy - S * 0.07)],
               fill=tile + (255,), width=max(2, int(S * 0.038)),
               joint="curve")

        img = img.resize((size, size), Image.LANCZOS)
        return ImageTk.PhotoImage(img)

    def _on_enter(self, _e):
        if self._tile is None and self._photo_hover is not None:
            self.canvas.itemconfigure(self._img_id, image=self._photo_hover)
        elif self._tile is not None:
            self.canvas.itemconfigure(self._tile, fill=BALL_BG_HOVER)

    def _on_leave(self, _e):
        if self._tile is None and self._photo is not None:
            self.canvas.itemconfigure(self._img_id, image=self._photo)
        elif self._tile is not None:
            self.canvas.itemconfigure(self._tile, fill=BALL_BG)

    def _press(self, e):
        self._drag = (e.x_root - self._pos[0], e.y_root - self._pos[1])
        self._moved = False

    def _drag_move(self, e):
        if not self._drag:
            return
        s = self._size
        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        x = min(max(e.x_root - self._drag[0], 0), sw - s)
        y = min(max(e.y_root - self._drag[1], 0), sh - s)
        if abs(x - self._pos[0]) + abs(y - self._pos[1]) > px(3):
            self._moved = True
        self._pos = (x, y)
        self.win.geometry("+%d+%d" % (x, y))

    def _release(self, e):
        self._drag = None
        if self._moved:
            if self._on_move:
                self._on_move(*self._pos)
        else:
            if self._on_check:
                self._on_check()

    def _menu(self, e):
        if self._on_menu:
            self._on_menu(e.x_root, e.y_root)

    def hide(self):
        try:
            self.win.destroy()
        except Exception:
            pass

    def show_again(self):
        """把小球重新亮出来：被隐藏、被拖到屏幕外都能救回来。"""
        try:
            sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
            s = self._size
            x, y = self._pos
            if x + s < 0 or y + s < 0 or x > sw or y > sh:
                x, y = sw - s - px(12), sh - s - px(150)
                self._pos = (x, y)
                self.win.geometry("+%d+%d" % (x, y))
            self.win.deiconify()
            self.win.lift()
            activate(self.win)
            self.win.update()
        except Exception:
            pass


# ---------------------------------------------------------------- 教程卡
def show_welcome(root, on_try, on_done, hotkey_text):
    f = _fonts()
    width = px(520)

    win = tk.Toplevel(root)
    win.withdraw()
    apply_icon(win)
    win.title("粘贴哨兵 · 使用教程")
    win.configure(bg=BG)

    outer = tk.Frame(win, bg=BG, padx=px(26), pady=px(22))
    outer.pack(fill="both", expand=True)

    tk.Label(outer, text="三步就能用", bg=BG, fg=TEXT,
             font=f["title"]).pack(anchor="w")
    tk.Label(outer, text="它不会拦你，只会在你粘贴之前提醒你一句。",
             bg=BG, fg=TEXT_DIM, font=f["small"]).pack(anchor="w", pady=(px(6), px(18)))

    steps = [
        ("1", "复制一段文字", "像平时一样按 Ctrl+C，什么内容都可以"),
        ("2", "按 %s" % hotkey_text, "或者点屏幕右下角的蓝色小球"),
        ("3", "在弹窗里选一个", "全部替换后再复制 / 仍然复制原文 / 取消"),
    ]
    for num, title, desc in steps:
        row = tk.Frame(outer, bg=BG)
        row.pack(fill="x", pady=px(9))
        tk.Label(row, text=num, bg=BALL_BG, fg="#FFFFFF", width=2,
                 font=f["ui_b"]).pack(side="left", anchor="n")
        box = tk.Frame(row, bg=BG)
        box.pack(side="left", padx=(px(12), 0))
        tk.Label(box, text=title, bg=BG, fg=TEXT, font=f["body_b"]).pack(anchor="w")
        tk.Label(box, text=desc, bg=BG, fg=TEXT_FAINT, font=f["small"]).pack(anchor="w")

    _hairline(outer).pack(fill="x", pady=(px(16), 0))

    foot = tk.Frame(outer, bg=BG)
    foot.pack(fill="x", pady=(px(16), 0))

    def close_and(cb=None):
        win.destroy()
        if cb:
            cb()
        if on_done:
            on_done()

    FlatButton(foot, "现在试一次", lambda: close_and(on_try), "primary",
               f["ui_b"], 20, 9).pack(side="left")
    FlatButton(foot, "知道了", lambda: close_and(None), "text",
               f["ui"], 12, 9).pack(side="right")

    win.update_idletasks()
    h = win.winfo_reqheight()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    if OFFSCREEN:
        win.geometry("%dx%d+%d+%d" % (width, h, -4000, -4000))
    else:
        win.geometry("%dx%d+%d+%d" % (width, h, (sw - width) // 2, (sh - h) // 2))

    if not OFFSCREEN:
        reveal(win)
        drop_grab(root)
        activate(win)
        win.focus_force()
    else:
        win.deiconify()
        win.update()
    return win
