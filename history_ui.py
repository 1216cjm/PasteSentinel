# -*- coding: utf-8 -*-
"""粘贴哨兵 - 检查历史窗口"""

import tkinter as tk
from tkinter import messagebox

import history
import theme
from theme import (BG, BG_SOFT, BORDER, BORDER_DARK, TEXT, TEXT_DIM, TEXT_FAINT,
                   px)
import ui

ACTION_LABEL = {
    "replace": "已替换",
    "copy": "仍然复制",
    "cancel": "取消",
    "skip": "这次跳过",
    "ignore": "不再提醒",
}

SOURCE_LABEL = {"user": "主动", "auto": "自动"}


class HistoryWindow:
    def __init__(self, root):
        self.root = root
        self.f = theme.fonts()
        self._build()

    def _build(self):
        width = px(700)
        height = min(px(600), 800)

        win = tk.Toplevel(self.root)
        win.withdraw()
        ui.apply_icon(win)
        win.title("粘贴哨兵 · 检查历史")
        win.configure(bg=BG)
        self.win = win

        outer = tk.Frame(win, bg=BG, padx=px(24), pady=px(18))
        outer.pack(fill="both", expand=True)

        tk.Label(outer, text="检查历史", bg=BG, fg=TEXT,
                 font=self.f["title"]).pack(anchor="w")
        tk.Label(outer, text="只记录命中的类型和处理方式，不保存原文内容。",
                 bg=BG, fg=TEXT_FAINT, font=self.f["small"]).pack(anchor="w", pady=(px(4), px(10)))

        self.summary = tk.Label(outer, text="", bg=BG, fg=TEXT_DIM,
                                font=self.f["small"], anchor="w")
        self.summary.pack(fill="x", pady=(0, px(8)))

        # 列表
        box = tk.Frame(outer, bg=BORDER_DARK)
        box.pack(fill="both", expand=True)
        wrap = tk.Frame(box, bg=BG)
        wrap.pack(fill="both", expand=True, padx=px(1), pady=px(1))
        canvas = tk.Canvas(wrap, bg=BG, highlightthickness=0,
                           width=px(10), height=px(300))
        vsb = tk.Scrollbar(wrap, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        inner = tk.Frame(canvas, bg=BG)
        canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>",
                   lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        self._canvas = canvas

        # 表头
        head = tk.Frame(inner, bg=BG)
        head.pack(fill="x", padx=px(12), pady=(px(8), px(4)))
        tk.Label(head, text="时间", bg=BG, fg=TEXT_FAINT,
                 font=self.f["small"], width=20, anchor="w").pack(side="left")
        tk.Label(head, text="处理", bg=BG, fg=TEXT_FAINT,
                 font=self.f["small"], width=8, anchor="w").pack(side="left")
        tk.Label(head, text="命中类型", bg=BG, fg=TEXT_FAINT,
                 font=self.f["small"], anchor="w").pack(side="left")

        self._list = inner
        self._build_rows()

        # 底部
        tk.Frame(outer, bg=BORDER, height=1).pack(fill="x", pady=(px(14), 0))
        foot = tk.Frame(outer, bg=BG)
        foot.pack(fill="x", pady=(px(12), 0))
        ui.FlatButton(foot, "清空历史", self._clear, "secondary",
                      self.f["ui"], 14, 7).pack(side="left")
        ui.FlatButton(foot, "关闭", self._close, "primary",
                      self.f["ui_b"], 18, 7).pack(side="right")

        win.update_idletasks()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        height = min(px(600), sh - px(80))
        win.geometry("%dx%d+%d+%d" % (width, height, (sw - width) // 2, (sh - height) // 2))
        self._geom = "%dx%d" % (width, height)
        win.bind("<Escape>", lambda e: self._close())
        win.protocol("WM_DELETE_WINDOW", self._close)

    def _build_rows(self):
        for w in self._list.winfo_children()[1:]:
            w.destroy()

        entries = list(reversed(history.load()))
        if not entries:
            tk.Label(self._list, text="还没有记录。复制一段含敏感信息的内容试试。",
                     bg=BG, fg=TEXT_FAINT, font=self.f["small"]).pack(
                anchor="w", padx=px(12), pady=px(24))
            self.summary.configure(text="共 0 条")
            return

        for e in entries:
            row = tk.Frame(self._list, bg=BG)
            row.pack(fill="x", padx=px(12), pady=px(3))
            tk.Label(row, text=e.get("ts", ""), bg=BG, fg=TEXT_FAINT,
                     font=self.f["small"], width=20, anchor="w").pack(side="left")
            tag = "%s·%s" % (SOURCE_LABEL.get(e.get("source", ""), ""),
                             ACTION_LABEL.get(e.get("action", ""), e.get("action", "")))
            tk.Label(row, text=tag, bg=BG, fg=TEXT_DIM,
                     font=self.f["small"], width=10, anchor="w").pack(side="left")
            names = "、".join(e.get("names") or [])
            tk.Label(row, text=names, bg=BG, fg=TEXT,
                     font=self.f["small"], anchor="w").pack(side="left")

        n = len(entries)
        replaced = sum(1 for e in entries if e.get("action") == "replace")
        self.summary.configure(text="共 %d 条记录，其中替换 %d 次" % (n, replaced))

    def _clear(self):
        if not messagebox.askyesno("清空历史", "确定要清空全部检查历史吗？", parent=self.win):
            return
        history.clear()
        self._build_rows()

    def _close(self):
        try:
            self.win.destroy()
        except Exception:
            pass

    def show(self):
        if not ui.OFFSCREEN:
            ui.reveal(self.win)
        else:
            self.win.deiconify()
            self.win.update()
        self.win.resizable(False, False)
        if not ui.OFFSCREEN:
            ui.drop_grab(self.root)
            ui.activate(self.win)
            self.win.focus_force()
        self.win.wait_window()
