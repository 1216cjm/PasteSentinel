# -*- coding: utf-8 -*-
"""粘贴哨兵 - 设置窗口（Windows 风格 / 白底）

把以前"得用记事本改 json"的事情，变成点鼠标：
- 自动检查开/关
- 开机自启开/关
- 快捷键
- 31 条规则逐条开关
"""

import json
import os
import sys
import time
import tkinter as tk
from tkinter import messagebox

import theme
from theme import (BG, BG_SOFT, BG_HOVER, BORDER, BORDER_DARK,
                   TEXT, TEXT_DIM, TEXT_FAINT, ACCENT, ACCENT_FG,
                   SEV_MED, px)
import ui

try:
    import winreg
except ImportError:
    winreg = None

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_NAME = "PasteSentinel"


# ---------------------------------------------------------------- 开机自启
def autostart_target():
    main_py = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")
    return '"%s" "%s"' % (sys.executable, main_py)


def is_autostart_on():
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            value, _ = winreg.QueryValueEx(k, RUN_NAME)
            return bool(value)
    except OSError:
        return False


def set_autostart(on):
    if winreg is None:
        return False, "当前系统不支持开机自启设置"
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, RUN_NAME, 0, winreg.REG_SZ, autostart_target())
            else:
                try:
                    winreg.DeleteValue(k, RUN_NAME)
                except OSError:
                    pass
        return True, ""
    except Exception as exc:
        return False, str(exc)


# ---------------------------------------------------------------- 设置窗口
class SettingsWindow:
    def __init__(self, root, engine, config_path, config, on_saved, on_whitelist=None):
        self.root = root
        self.engine = engine
        self.config_path = config_path
        self.config = dict(config)
        self.on_saved = on_saved
        self.on_whitelist = on_whitelist
        self.f = theme.fonts()
        self.rule_vars = {}
        self.saved = False
        self._build()

    # ---------------- 界面 ----------------
    def _build(self):
        width = px(760)
        f = self.f

        win = tk.Toplevel(self.root)
        win.withdraw()
        ui.apply_icon(win)
        self.win = win
        win.title("粘贴哨兵 · 设置")
        win.configure(bg=BG)

        outer = tk.Frame(win, bg=BG, padx=px(26), pady=px(20))
        outer.pack(fill="both", expand=True)

        tk.Label(outer, text="设置", bg=BG, fg=TEXT,
                 font=f["title"]).pack(anchor="w")
        tk.Label(outer, text="改完点「保存并关闭」，不用重启程序。", bg=BG, fg=TEXT_FAINT,
                 font=f["small"]).pack(anchor="w", pady=(px(4), px(18)))

        # ---- 使用方式 ----
        tk.Label(outer, text="使用方式", bg=BG, fg=TEXT_DIM,
                 font=f["heading"]).pack(anchor="w")

        self.auto_var = tk.BooleanVar(value=bool(self.config.get("auto", False)))
        self._check(outer, "复制内容后自动检查（不用按快捷键）", self.auto_var)

        self.start_var = tk.BooleanVar(value=is_autostart_on())
        self._check(outer, "开机时自动启动", self.start_var)

        row = tk.Frame(outer, bg=BG)
        row.pack(fill="x", pady=(px(8), px(4)))
        tk.Label(row, text="快捷键", bg=BG, fg=TEXT,
                 font=f["body"]).pack(side="left", padx=(px(26), px(12)))
        self.hotkey_var = tk.StringVar(value=self.config.get("hotkey", "ctrl+alt+q"))
        ent = tk.Entry(row, textvariable=self.hotkey_var, width=16,
                       bg=BG, fg=TEXT, insertbackground=TEXT, bd=0,
                       font=f["body"], highlightthickness=px(1),
                       highlightbackground=BORDER_DARK, highlightcolor=ACCENT)
        ent.pack(side="left", ipady=px(4), padx=px(4))
        tk.Label(row, text="例如 ctrl+alt+q、ctrl+alt+w", bg=BG, fg=TEXT_FAINT,
                 font=f["small"]).pack(side="left", padx=px(10))

        # ---- 场景规则包 ----
        pack_row = tk.Frame(outer, bg=BG)
        pack_row.pack(fill="x", pady=(px(8), px(2)))
        tk.Label(pack_row, text="场景规则包", bg=BG, fg=TEXT,
                 font=f["body"]).pack(side="left", padx=(px(18), px(12)))
        self.pack_vars = {}
        for pid, label in (("dev", "开发"), ("academic", "学术"), ("office", "职场")):
            var = tk.BooleanVar(value=self._pack_enabled(pid))
            self.pack_vars[pid] = var
            cb = tk.Checkbutton(pack_row, text=label, variable=var, bg=BG, fg=TEXT,
                                activebackground=BG, activeforeground=TEXT,
                                selectcolor=BG, bd=0, highlightthickness=0,
                                font=f["body"], cursor="hand2",
                                command=lambda p=pid: self._toggle_pack(p))
            cb.pack(side="left", padx=(0, px(10)))

        tk.Frame(outer, bg=BORDER, height=1).pack(fill="x", pady=px(16))

        # ---- 规则 ----
        head = tk.Frame(outer, bg=BG)
        head.pack(fill="x", pady=(0, px(8)))
        self.count_label = tk.Label(head, text="", bg=BG, fg=TEXT_DIM,
                                    font=f["heading"])
        self.count_label.pack(side="left")
        tk.Button(head, text="全不选", command=lambda: self._toggle_all(False),
                  bg=BG, fg=TEXT_DIM, relief="flat", bd=0, cursor="hand2",
                  font=f["ui_small"], activebackground=BG, activeforeground=TEXT
                  ).pack(side="right")
        tk.Button(head, text="全选", command=lambda: self._toggle_all(True),
                  bg=BG, fg=TEXT_DIM, relief="flat", bd=0, cursor="hand2",
                  font=f["ui_small"], activebackground=BG, activeforeground=TEXT
                  ).pack(side="right", padx=(0, px(10)))
        ui.FlatButton(head, "＋ 添加自定义规则", self._add_custom, "secondary",
                      f["ui"], 10, 5).pack(side="right", padx=(0, px(16)))

        # ---- 搜索 + 导入导出 ----
        search_row = tk.Frame(outer, bg=BG)
        search_row.pack(fill="x", pady=(0, px(8)))
        self.search_var = tk.StringVar()
        self.search_entry = tk.Entry(search_row, textvariable=self.search_var,
                                     bg=BG, fg=TEXT, insertbackground=TEXT, bd=0,
                                     font=f["body"], highlightthickness=px(1),
                                     highlightbackground=BORDER_DARK, highlightcolor=TEXT)
        self.search_entry.pack(side="left", fill="x", expand=True, ipady=px(4))
        tk.Label(search_row, text="搜规则", bg=BG, fg=TEXT_FAINT,
                 font=f["small"]).pack(side="left", padx=(px(8), 0))
        ui.FlatButton(search_row, "导出", self._export_rules, "secondary",
                      f["ui"], 10, 5).pack(side="left", padx=(px(12), 0))
        ui.FlatButton(search_row, "导入", self._import_rules, "secondary",
                      f["ui"], 10, 5).pack(side="left", padx=(px(6), 0))
        self.search_var.trace_add("write", lambda *a: self._refresh_rules())

        box = tk.Frame(outer, bg=BORDER_DARK)
        box.pack(fill="both", expand=True, pady=(0, px(14)))
        wrap = tk.Frame(box, bg=BG)
        wrap.pack(fill="both", expand=True, padx=px(1), pady=px(1))
        # 画布必须给固定高度，否则窗口尺寸会算不准，底部按钮可能被挤出窗口
        canvas = tk.Canvas(wrap, bg=BG, highlightthickness=0,
                           width=px(10), height=px(260))
        vsb = tk.Scrollbar(wrap, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        inner = tk.Frame(canvas, bg=BG)
        canvas.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>",
                   lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        # 滚轮：全局绑定，但关窗时一定要解绑，否则滚一下就会报
        # "invalid command name ...canvas"
        self._rules_canvas = canvas
        canvas.bind_all("<MouseWheel>", self._on_wheel, add="+")
        self._rules_inner = inner
        self._build_rules(inner)

        # ---- 白名单 ----
        tk.Label(outer, text="白名单（内容里出现这些词就整段跳过）", bg=BG, fg=TEXT_DIM,
                 font=f["heading"]).pack(anchor="w", pady=(px(14), px(6)))
        wl_row = tk.Frame(outer, bg=BG)
        wl_row.pack(fill="x")
        self.wl_entry = tk.Entry(wl_row, bg=BG, fg=TEXT, insertbackground=TEXT, bd=0,
                                 font=f["body"], highlightthickness=px(1),
                                 highlightbackground=BORDER_DARK, highlightcolor=TEXT)
        self.wl_entry.pack(side="left", fill="x", expand=True, ipady=px(5))
        self.wl_entry.bind("<Return>", lambda e: self._add_whitelist())
        ui.FlatButton(wl_row, "添加", self._add_whitelist, "secondary",
                      f["ui"], 10, 5).pack(side="left", padx=(px(8), 0))
        self.wl_box = tk.Frame(outer, bg=BG)
        self.wl_box.pack(fill="x", pady=(px(8), 0))
        self._render_whitelist()

        # ---- 底部 ----
        tk.Frame(outer, bg=BORDER, height=1).pack(fill="x", pady=(px(16), 0))
        foot = tk.Frame(outer, bg=BG)
        foot.pack(fill="x", pady=(px(14), 0))

        ui.FlatButton(foot, "保存并关闭", self._save, "primary",
                      f["ui_b"], 20, 9).pack(side="left")
        ui.FlatButton(foot, "取消", self._close, "text",
                      f["ui"], 12, 9).pack(side="right")
        tk.Label(foot, text="规则改动会立即生效", bg=BG, fg=TEXT_FAINT,
                 font=f["small"]).pack(side="right", padx=(0, px(14)))

        self._update_count()

        win.update_idletasks()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        width = px(760)
        # 高度用"设计值"而不是 reqheight：reqheight 在布局稳定前不准，会把底部按钮挤出窗口
        height = min(px(820), sh - px(80))
        if ui.OFFSCREEN:
            win.geometry("%dx%d+%d+%d" % (width, height, -4000, -4000))
        else:
            win.geometry("%dx%d+%d+%d" % (width, height,
                                          (sw - width) // 2, (sh - height) // 2))
        self._geom = "%dx%d" % (width, height)
        win.protocol("WM_DELETE_WINDOW", self._close)

    def _check(self, parent, text, var):
        cb = tk.Checkbutton(parent, text=text, variable=var, bg=BG, fg=TEXT,
                            activebackground=BG, activeforeground=TEXT,
                            selectcolor=BG, bd=0, highlightthickness=0,
                            font=self.f["body"], anchor="w", cursor="hand2",
                            padx=0, pady=px(3))
        cb.pack(fill="x", padx=(px(18), 0))
        return cb

    def _build_rules(self, parent):
        # 先清空（添加/删除/搜索后都会重建）
        for w in parent.winfo_children():
            w.destroy()
        self.rule_vars = {}

        raw = self.engine.load_raw()
        q = ""
        try:
            q = self.search_var.get().strip().lower()
        except Exception:
            pass

        groups = {}
        total_all = 0
        for rule in raw.get("rules", []):
            total_all += 1
            if q:
                hay = "%s %s %s" % (rule.get("name", ""), rule.get("note", ""),
                                    rule.get("pattern", ""))
                if q not in hay.lower():
                    continue
            groups.setdefault(rule.get("category", "其他"), []).append(rule)

        matched = sum(len(v) for v in groups.values())
        if q and matched == 0:
            tk.Label(parent, text="没有匹配「%s」的规则" % q, bg=BG, fg=TEXT_FAINT,
                     font=self.f["small"]).pack(anchor="w", padx=px(16), pady=px(18))
            self._update_count(total_all=total_all)
            return

        for category in ("凭证", "身份", "商业", "自定义"):
            rules = groups.get(category, [])
            if not rules:
                continue
            tk.Label(parent, text=category, bg=BG, fg=TEXT_FAINT,
                     font=self.f["ui_small"], anchor="w").pack(
                fill="x", padx=px(16), pady=(px(12), px(2)))
            for rule in rules:
                row = tk.Frame(parent, bg=BG)
                row.pack(fill="x", padx=px(10))
                var = tk.BooleanVar(value=bool(rule.get("enabled", True)))
                self.rule_vars[rule["id"]] = var
                cb = tk.Checkbutton(row, text="", variable=var, bg=BG,
                                    activebackground=BG, selectcolor=BG,
                                    bd=0, highlightthickness=0, cursor="hand2",
                                    command=self._update_count)
                cb.pack(side="left")
                tk.Label(row, text=rule.get("name", rule["id"]), bg=BG, fg=TEXT,
                         font=self.f["body"], anchor="w").pack(side="left")
                note = rule.get("note", "")
                if note:
                    tk.Label(row, text="   " + note, bg=BG, fg=TEXT_FAINT,
                             font=self.f["small"], anchor="w").pack(side="left")
                # 自定义规则可以删除
                if rule.get("category") == "自定义":
                    link = tk.Label(row, text="删除", bg=BG, fg=TEXT_FAINT,
                                    font=self.f["ui_small"], cursor="hand2")
                    link.pack(side="right", padx=px(12))
                    link.bind("<Button-1>",
                              lambda e, rid=rule["id"]: self._delete_rule(rid))
        self._update_count(total_all=total_all)

    # ---------- 搜索 / 导入导出 ----------
    def _refresh_rules(self):
        inner = getattr(self, "_rules_inner", None)
        if inner is None:
            return
        try:
            self._build_rules(inner)
        except Exception:
            pass

    def _export_rules(self):
        from tkinter import filedialog
        try:
            path = filedialog.asksaveasfilename(
                parent=self.win, title="导出规则", defaultextension=".json",
                initialfile="粘贴哨兵规则.json",
                filetypes=[("规则文件", "*.json"), ("所有文件", "*.*")])
        except Exception:
            return
        if not path:
            return
        try:
            data = self.engine.load_raw()
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
            messagebox.showinfo("导出完成",
                                "规则已导出到：\n%s" % path, parent=self.win)
        except Exception as exc:
            messagebox.showerror("导出失败", str(exc), parent=self.win)

    def _import_rules(self):
        from tkinter import filedialog
        try:
            path = filedialog.askopenfilename(
                parent=self.win, title="导入规则",
                filetypes=[("规则文件", "*.json"), ("所有文件", "*.*")])
        except Exception:
            return
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        except Exception as exc:
            messagebox.showerror("导入失败", "读不了这个文件：\n%s" % exc, parent=self.win)
            return

        incoming = data.get("rules") if isinstance(data, dict) else None
        if not isinstance(incoming, list):
            messagebox.showwarning("导入失败", "这个文件里没有规则列表。", parent=self.win)
            return

        cur = self.engine.load_raw()
        rules = cur.setdefault("rules", [])
        existing_ids = {r.get("id") for r in rules}
        existing_keys = {(r.get("kind", "regex"), r.get("pattern")) for r in rules}

        added = 0
        skipped = 0
        for r in incoming:
            if not isinstance(r, dict) or "pattern" not in r:
                continue
            key = (r.get("kind", "regex"), r.get("pattern"))
            if key in existing_keys:
                skipped += 1
                continue
            rid = r.get("id") or ("imp_%d" % int(time.time() * 1000))
            while rid in existing_ids:
                rid = rid + "_x"
            rule = dict(r)
            rule["id"] = rid
            rules.append(rule)
            existing_ids.add(rid)
            existing_keys.add(key)
            added += 1

        self.engine.save_raw(cur)
        self.engine.load()
        self._build_rules(self._rules_inner)
        messagebox.showinfo("导入完成",
                            "新增 %d 条规则，跳过重复 %d 条。" % (added, skipped),
                            parent=self.win)

    # ---------- 场景规则包 ----------
    def _pack_rules(self, pack):
        return [r for r in self.engine.load_raw().get("rules", [])
                if r.get("pack") == pack]

    def _pack_enabled(self, pack):
        rules = self._pack_rules(pack)
        return any(r.get("enabled", True) for r in rules) if rules else False

    def _toggle_pack(self, pack):
        on = bool(self.pack_vars[pack].get())
        ids = [r["id"] for r in self._pack_rules(pack)]
        if not ids:
            return
        self.engine.set_enabled_map({rid: on for rid in ids})
        self._build_rules(self._rules_inner)

    # ---------- 自定义规则 ----------
    def _add_custom(self):
        dlg = CustomRuleDialog(self.win, self.f)
        result = dlg.show()
        if not result:
            return
        ok, msg = self._append_custom_rule(result[0], result[1])
        if not ok:
            messagebox.showwarning("添加失败", msg, parent=self.win)

    def _append_custom_rule(self, name, keyword):
        name = (name or "").strip()
        keyword = (keyword or "").strip()
        if not name or not keyword:
            return False, "名称和关键词都要填写。"
        if len(keyword) < 2:
            return False, "关键词至少 2 个字，太短会天天误报。"

        data = self.engine.load_raw()
        rules = data.setdefault("rules", [])
        for r in rules:
            if r.get("kind") == "keyword" and str(r.get("pattern")) == keyword:
                return False, "「%s」已经有一条规则了。" % keyword

        import time
        rules.append({
            "id": "custom_%d" % int(time.time() * 1000),
            "name": name,
            "category": "自定义",
            "kind": "keyword",
            "pattern": keyword,
            "severity": "medium",
            "replacement": "[已隐藏:%s]" % name,
            "enabled": True,
            "note": "自定义",
        })
        self.engine.save_raw(data)
        self.engine.load()
        self._build_rules(self._rules_inner)
        return True, ""

    def _delete_rule(self, rule_id):
        data = self.engine.load_raw()
        rules = data.get("rules", [])
        kept = [r for r in rules if r.get("id") != rule_id]
        if len(kept) == len(rules):
            return
        data["rules"] = kept
        self.engine.save_raw(data)
        self.engine.load()
        self._build_rules(self._rules_inner)

    # ---------- 白名单 ----------
    def _render_whitelist(self):
        for w in self.wl_box.winfo_children():
            w.destroy()
        words = self.config.get("whitelist") or []
        if not words:
            tk.Label(self.wl_box,
                     text="还没有。比如加上「测试数据」，含这个词的内容就不再提醒。",
                     bg=BG, fg=TEXT_FAINT, font=self.f["small"]).pack(anchor="w")
            return
        row = tk.Frame(self.wl_box, bg=BG)
        row.pack(fill="x")
        for word in words:
            chip = tk.Frame(row, bg=BG_SOFT, padx=px(8), pady=px(3))
            chip.pack(side="left", padx=(0, px(6)))
            tk.Label(chip, text=word, bg=BG_SOFT, fg=TEXT,
                     font=self.f["small"]).pack(side="left")
            x = tk.Label(chip, text="  ×", bg=BG_SOFT, fg=TEXT_FAINT,
                         font=self.f["small"], cursor="hand2")
            x.pack(side="left")
            x.bind("<Button-1>", lambda e, w=word: self._remove_whitelist(w))

    def _add_whitelist(self):
        word = self.wl_entry.get().strip()
        if not word:
            return
        if len(word) < 2:
            messagebox.showwarning("太短了", "白名单词至少 2 个字，否则等于把检查全关了。",
                                   parent=self.win)
            return
        words = list(self.config.get("whitelist") or [])
        if word in words:
            return
        words.append(word)
        self.config["whitelist"] = words
        try:
            self.wl_entry.delete(0, "end")
        except Exception:
            pass
        self._render_whitelist()
        if self.on_whitelist:
            self.on_whitelist(words)

    def _remove_whitelist(self, word):
        words = [w for w in (self.config.get("whitelist") or []) if w != word]
        self.config["whitelist"] = words
        self._render_whitelist()
        if self.on_whitelist:
            self.on_whitelist(words)

    def _toggle_all(self, value):
        for var in self.rule_vars.values():
            var.set(value)
        self._update_count()

    def _update_count(self, total_all=None):
        total = len(self.rule_vars)
        on = sum(1 for v in self.rule_vars.values() if v.get())
        try:
            if total_all is not None and total != total_all:
                self.count_label.configure(
                    text="规则（匹配 %d / 共 %d 条，已启用 %d）" % (total, total_all, on))
            else:
                self.count_label.configure(
                    text="规则（已启用 %d / 共 %d 条）" % (on, total))
        except Exception:
            pass

    # ---------------- 保存 ----------------
    def _save(self):
        try:
            self.engine.set_enabled_map({rid: v.get() for rid, v in self.rule_vars.items()})
        except Exception as exc:
            print("[设置] 规则保存失败：%s" % exc)

        hotkey = self.hotkey_var.get().strip().lower() or "ctrl+alt+q"
        self.config["hotkey"] = hotkey
        self.config["auto"] = bool(self.auto_var.get())
        try:
            with open(self.config_path, "w", encoding="utf-8") as fh:
                json.dump(self.config, fh, ensure_ascii=False, indent=2)
        except Exception as exc:
            print("[设置] 配置保存失败：%s" % exc)

        want = bool(self.start_var.get())
        if want != is_autostart_on():
            ok, err = set_autostart(want)
            if not ok:
                print("[设置] 开机自启设置失败：%s" % err)

        self.saved = True
        if self.on_saved:
            self.on_saved(self.config)
        self._close()

    def _close(self):
        try:
            self.win.unbind_all("<MouseWheel>")
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass

    def _on_wheel(self, event):
        """列表区滚动。窗口关掉之后这个回调可能还会被触发，所以要判存在。"""
        try:
            canvas = getattr(self, "_rules_canvas", None)
            if canvas is None or not canvas.winfo_exists():
                return
            canvas.yview_scroll(int(-event.delta / 120), "units")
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
            self.win.grab_set()
        self.win.wait_window()
        return self.saved


# ---------------------------------------------------------------- 添加自定义规则
class CustomRuleDialog:
    """一个小对话框：让用户填"显示名称"和"关键词"。"""

    def __init__(self, parent, f):
        self.f = f
        self.result = None

        win = tk.Toplevel(parent)
        win.withdraw()
        ui.apply_icon(win)
        win.title("添加自定义规则")
        win.configure(bg=BG)
        self.win = win

        outer = tk.Frame(win, bg=BG, padx=px(24), pady=px(20))
        outer.pack(fill="both", expand=True)

        tk.Label(outer, text="添加自定义规则", bg=BG, fg=TEXT,
                 font=f["title"]).pack(anchor="w")
        tk.Label(outer, text="以后复制的内容里出现这个词，就会提醒你。",
                 bg=BG, fg=TEXT_DIM, font=f["small"]).pack(anchor="w", pady=(px(4), px(16)))

        self.name_var = tk.StringVar()
        self.word_var = tk.StringVar()

        def field(label, var, hint):
            tk.Label(outer, text=label, bg=BG, fg=TEXT,
                     font=f["body"]).pack(anchor="w", pady=(px(8), px(4)))
            ent = tk.Entry(outer, textvariable=var, bg=BG, fg=TEXT,
                           insertbackground=TEXT, bd=0, font=f["body"],
                           highlightthickness=px(1), highlightbackground=BORDER_DARK,
                           highlightcolor=TEXT)
            ent.pack(fill="x", ipady=px(6))
            tk.Label(outer, text=hint, bg=BG, fg=TEXT_FAINT,
                     font=f["small"]).pack(anchor="w", pady=(px(2), 0))
            return ent

        e1 = field("显示名称", self.name_var, "提醒里显示的名字，比如：XX项目、客户A")
        field("关键词", self.word_var, "出现这个字就算命中，比如：XX项目、张三、内部代号")

        foot = tk.Frame(outer, bg=BG)
        foot.pack(fill="x", pady=(px(18), 0))

        ui.FlatButton(foot, "添加", self._ok, "primary",
                      f["ui_b"], 20, 8).pack(side="right")
        ui.FlatButton(foot, "取消", self._cancel, "text",
                      f["ui"], 12, 8).pack(side="right", padx=(0, px(10)))

        win.bind("<Return>", lambda e: self._ok())
        win.bind("<Escape>", lambda e: self._cancel())
        win.protocol("WM_DELETE_WINDOW", self._cancel)

        win.update_idletasks()
        w = px(460)
        h = win.winfo_reqheight()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        win.geometry("%dx%d+%d+%d" % (w, h, (sw - w) // 2, (sh - h) // 2))
        self._geom = "%dx%d" % (w, h)
        e1.focus_set()

    def _ok(self):
        name = self.name_var.get().strip()
        word = self.word_var.get().strip()
        if not name or not word:
            messagebox.showwarning("还差一点", "名称和关键词都要填。", parent=self.win)
            return
        self.result = (name, word)
        self.win.destroy()

    def _cancel(self):
        self.result = None
        self.win.destroy()

    def show(self):
        self.win.update()
        if not ui.OFFSCREEN:
            ui.reveal(self.win)
        else:
            self.win.deiconify()
            self.win.update()
        self.win.resizable(False, False)
        if not ui.OFFSCREEN:
            self.win.focus_force()
            self.win.grab_set()
        self.win.wait_window()
        return self.result
