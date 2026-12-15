# -*- coding: utf-8 -*-
"""粘贴哨兵 —— 雏形版（第二轮：加了悬浮球、引导、自动检查）

用法：
    python main.py              正常启动：常驻后台 + 右下角悬浮球
    python main.py --demo       演示模式：拿一段假数据弹窗给你看
    python main.py --test       规则自检：跑一遍规则，打印结果
    python main.py --flowtest   离屏跑一遍完整流程
    python main.py --snapshot   离屏渲染结果弹窗（截图验证用）
    python main.py --snapshotw  离屏渲染引导卡片（截图验证用）

三种使用方式：
    1. 点右下角的绿色小球
    2. 按快捷键 Ctrl+Alt+Q
    3. 打开"复制后自动检查"，复制完自动提醒，什么都不用按
"""

import argparse
import json
import os
import queue
import sys

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# 用 pythonw 启动时没有控制台，输出要兜住，否则 print 会报错
if sys.stdout is None or sys.stderr is None:
    class _DevNull:
        def write(self, *a, **k):
            pass

        def flush(self):
            pass

    sys.stdout = _DevNull()
    sys.stderr = _DevNull()

# 高分屏适配（必须在建窗口之前）
try:
    from ctypes import windll
    windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

import tkinter as tk

import engine as engine_mod
import settings_ui
import ui

BASE = os.path.dirname(os.path.abspath(__file__))

DEFAULT_CONFIG = {
    "hotkey": "ctrl+alt+q",
    "rules_file": "rules.json",
    "max_scan_chars": 200000,
    "whitelist": [],
}

# 运行时状态（位置、是否看过引导、是否自动检查），存在 state.json
DEFAULT_STATE = {
    "pos": None,
    "welcome_shown": False,
    "auto": True,
    "checks": 0,
}

SAMPLE_TEXT = """spring:
  datasource:
    url: jdbc:mysql://10.0.3.21:3306/prod_db
    username: root
    password: Pr0d@2024

# 同事发来的配置
OPENAI_API_KEY=sk-proj-AbCdEfGhIjKlMnOpQrStUvWx1234567890

客户李经理电话 13812345678，合同金额 45 万，下周三签约。
这台机器部署在 db-prod.internal，内网地址 192.168.1.44。
"""

SAMPLE_CASES = [
    ("配置文件", "spring:\n  datasource:\n    url: jdbc:mysql://10.0.3.21:3306/prod\n"
                 "    password: Pr0d@2024\n    username: root\n"),
    ("聊天记录", "帮我把这段话发给客户：李经理电话13812345678，合同金额45万，下周签。\n"),
    ("报错日志", "2026-06-01 ERROR connect failed, retry=3, host=192.168.1.44\n"),
    ("密钥行", "OPENAI_API_KEY=sk-proj-AbCdEfGhIjKlMnOpQrStUvWx1234567890\n"),
    ("数据库密码", "DATABASE_URL=postgresql://admin:S3cretPwd@db.internal:5432/app\n"),
    ("私钥块", "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA...\n"),
    ("正常英文", "the disk-usage report and task-management doc are ready\n"),
    ("干净的文本", "今天下午三点开会，讨论下周的排期。\n"),
]


# ---------------------------------------------------------------- 配置和状态
def load_config():
    path = os.path.join(BASE, "config.json")
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                cfg.update(json.load(f))
        except Exception as exc:
            print("[提示] config.json 读不动，先用默认配置：%s" % exc)
    return cfg


CONFIG = load_config()
RULES_PATH = os.path.join(BASE, CONFIG.get("rules_file", "rules.json"))
ENGINE = engine_mod.Engine(RULES_PATH, CONFIG.get("max_scan_chars", 200000))
HOTKEY = CONFIG.get("hotkey", "ctrl+alt+q")

STATE_PATH = os.path.join(BASE, "state.json")


def load_state():
    st = dict(DEFAULT_STATE)
    if os.path.exists(STATE_PATH):
        try:
            with open(STATE_PATH, "r", encoding="utf-8-sig") as f:
                st.update(json.load(f))
        except Exception:
            pass
    return st


def save_state(**kw):
    st = load_state()
    st.update(kw)
    try:
        with open(STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(st, f, ensure_ascii=False, indent=2)
    except Exception as exc:
        print("[提示] state.json 存不了：%s" % exc)


STATE = load_state()
AUTO = {"on": bool(STATE.get("auto"))}

try:
    import pyperclip
except ImportError:
    pyperclip = None


# ---------------------------------------------------------------- 剪贴板
LAST_CLIP = {"hash": None}


def fingerprint(text):
    return (len(text), hash(text))


def read_clipboard():
    if pyperclip is not None:
        try:
            return pyperclip.paste() or ""
        except Exception:
            return ""
    try:
        return ROOT.clipboard_get()
    except Exception:
        return ""


def write_clipboard(text):
    try:
        if pyperclip is not None:
            pyperclip.copy(text)
        else:
            ROOT.clipboard_clear()
            ROOT.clipboard_append(text)
            ROOT.update()
    except Exception as exc:
        print("[提示] 写剪贴板失败：%s" % exc)
    LAST_CLIP["hash"] = fingerprint(text)


# ---------------------------------------------------------------- 核心流程
BUSY = {"on": False}
# 用户点过"这次跳过"的内容指纹，同一段内容不再反复弹
SKIPPED = set()


def process_text(text, source="user"):
    """拿到一段文本：扫描 → 弹窗 → 按用户选择处理。

    source:
      user = 用户主动检查（点小球 / 按快捷键）——没发现问题也回一句
      auto = 复制后自动检查——没发现问题就完全安静，不许打扰
    """
    if not text or not text.strip():
        if source == "user":
            ui.toast(ROOT, "剪贴板是空的，先复制一段文字", kind="warn", ms=1500)
        return "empty"

    fp = fingerprint(text)

    # 点过"这次跳过"的同一段内容，不再弹
    if fp in SKIPPED:
        return "skipped"

    # 白名单：内容里出现这些词就整段跳过
    for word in (CONFIG.get("whitelist") or []):
        if word and word.lower() in text.lower():
            if source == "user":
                ui.toast(ROOT, "内容里有白名单词「%s」，已跳过" % word,
                         kind="info", ms=1600)
            return "whitelisted"

    findings = ENGINE.scan(text)
    if not findings:
        if source == "user":
            ui.toast(ROOT, "没发现可疑内容", kind="ok", ms=1400)
        return "clean"

    dialog = ui.ResultDialog(ROOT, findings, text, engine_mod,
                             on_ignore=lambda: True)
    choice = dialog.show()

    if choice == "skip":
        SKIPPED.add(fp)
        record_history(source, "skip", findings)
        ui.toast(ROOT, "这次跳过，不再提醒", kind="info", ms=1200)
        return "skip"

    if choice == "ignore":
        ids = {f.rule_id for f in findings}
        ENGINE.disable_rules(ids)
        record_history(source, "ignore", findings)
        ui.toast(ROOT, "以后不再提醒这类内容", kind="info", ms=1600)
        return "ignore"

    record_history(source, choice, findings)

    if choice == "replace":
        new_text = ENGINE.apply(text, findings)
        write_clipboard(new_text)
        ui.toast(ROOT, "已替换 %d 处并复制" % len(findings), kind="ok", ms=1500)
    elif choice == "copy":
        write_clipboard(text)
        ui.toast(ROOT, "已保留原文", kind="info", ms=1200)
    else:
        ui.toast(ROOT, "已取消", kind="info", ms=900)
    return choice


def safe_process(text, source="user"):
    if BUSY["on"]:
        return
    BUSY["on"] = True
    try:
        process_text(text, source=source)
    except Exception as exc:
        print("[出错] %s" % exc)
        ui.toast(ROOT, "出错了，看黑窗口里的提示", kind="warn")
    finally:
        BUSY["on"] = False


# ---------------------------------------------------------------- 触发方式
QUEUE = queue.Queue()


def on_hotkey():
    """快捷键回调。在别的线程里跑，不能直接操作界面。"""
    QUEUE.put("scan")


def poll_queue():
    try:
        while True:
            QUEUE.get_nowait()
            safe_process(read_clipboard())
    except queue.Empty:
        pass
    ROOT.after(120, poll_queue)


def poll_clipboard():
    """自动检查：发现剪贴板变了就扫一遍，命中才弹窗，没命中完全安静。"""
    try:
        if AUTO["on"] and not BUSY["on"]:
            text = read_clipboard()
            h = fingerprint(text)
            if text and text.strip() and h != LAST_CLIP["hash"]:
                LAST_CLIP["hash"] = h
                if ENGINE.scan(text):
                    safe_process(text, source="auto")
    except Exception as exc:
        print("[自动检查出错] %s" % exc)
    ROOT.after(700, poll_clipboard)


def check_now():
    safe_process(read_clipboard())


# ---------------------------------------------------------------- 快捷键
HOTKEY_HANDLE = {"h": None}


def install_hotkey():
    """注册（或重新注册）全局快捷键。改完快捷键不用重启。"""
    try:
        import keyboard
    except ImportError:
        print("缺少 keyboard 库。请先运行：")
        print('  .venv\\Scripts\\pip install keyboard pyperclip')
        return False
    try:
        if HOTKEY_HANDLE["h"] is not None:
            try:
                keyboard.remove_hotkey(HOTKEY_HANDLE["h"])
            except Exception:
                pass
            HOTKEY_HANDLE["h"] = None
        HOTKEY_HANDLE["h"] = keyboard.add_hotkey(HOTKEY, on_hotkey)
        return True
    except Exception as exc:
        print("[快捷键] 注册失败：%s" % exc)
        return False


# ---------------------------------------------------------------- 设置
def show_tutorial():
    """弹出"三步就能用"教程。第一次自动弹，之后从菜单里随时可以调出来。"""
    def done():
        save_state(welcome_shown=True)
    ui.show_welcome(ROOT, on_try=lambda: ROOT.after(80, run_demo_inline),
                    on_done=done, hotkey_text=HOTKEY.upper())


def apply_whitelist(words):
    """白名单改动立刻生效，并写回 config.json。"""
    CONFIG["whitelist"] = list(words)
    try:
        with open(os.path.join(BASE, "config.json"), "w", encoding="utf-8") as fh:
            json.dump(CONFIG, fh, ensure_ascii=False, indent=2)
    except Exception as exc:
        print("[白名单] 保存失败：%s" % exc)


# ---------------------------------------------------------------- 托盘图标
TRAY = {"icon": None}
TRAY_Q = queue.Queue()
BALL = {"obj": None}


def _tray_put(fn):
    TRAY_Q.put(fn)


def poll_tray():
    """在 Tk 主线程里执行托盘菜单发过来的动作。"""
    try:
        while True:
            fn = TRAY_Q.get_nowait()
            try:
                fn()
            except Exception:
                pass
    except queue.Empty:
        pass
    ROOT.after(120, poll_tray)


def start_tray():
    """系统托盘图标。

    用 Windows 原生 API 自己实现（pystray 在这台机器上会被权限策略拦住）。
    如果连原生接口也被拦（Shell_NotifyIcon 返回拒绝访问），就静默跳过。
    """
    try:
        import tray as tray_mod
    except Exception as exc:
        print("[托盘] 加载失败：%s" % exc)
        return None

    icon = icon_path()
    if not icon or not os.path.exists(icon):
        return None

    items = [
        (1, "检查当前剪贴板", lambda: _tray_put(check_now)),
        (2, "使用教程", lambda: _tray_put(show_tutorial)),
        (3, "设置…", lambda: _tray_put(open_settings)),
        None,
        (4, "复制后自动检查", lambda: _tray_put(lambda: toggle_auto(not AUTO["on"]))),
        None,
        (5, "退出", lambda: _tray_put(quit_app)),
    ]
    try:
        t = tray_mod.TrayIcon(icon, "粘贴哨兵", items,
                              on_click=lambda: _tray_put(check_now))
        if t.start():
            TRAY["icon"] = t
            return t
        print("[托盘] Shell_NotifyIcon 被拒绝，跳过托盘图标")
    except Exception as exc:
        print("[托盘] 启动失败：%s" % exc)
    return None


def open_settings():
    def on_saved(cfg):
        global HOTKEY
        CONFIG.update(cfg)
        AUTO["on"] = bool(cfg.get("auto", False))
        save_state(auto=AUTO["on"])
        new_hk = (cfg.get("hotkey") or HOTKEY).strip().lower()
        if new_hk != HOTKEY:
            HOTKEY = new_hk
            install_hotkey()
        ui.toast(ROOT, "设置已保存", kind="ok", ms=1800)

    settings_ui.SettingsWindow(
        ROOT, ENGINE, os.path.join(BASE, "config.json"),
        dict(CONFIG, auto=AUTO["on"]), on_saved,
        on_whitelist=apply_whitelist
    ).show()


# ---------------------------------------------------------------- 菜单
def log_error(msg):
    """无窗口模式下没地方打印，只能写日志。"""
    try:
        import time
        with open(os.path.join(BASE, "错误日志.txt"), "a", encoding="utf-8") as fh:
            fh.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


# ---------------------------------------------------------------- 历史记录
def record_history(source, action, findings):
    """只记类型和处理方式，不存原文。"""
    try:
        import history
        history.add(source, action, findings)
    except Exception:
        pass


def open_history():
    try:
        import history_ui
        history_ui.HistoryWindow(ROOT).show()
    except Exception as exc:
        print("[历史] 打开失败：%s" % exc)


def quit_app():
    icon = TRAY.get("icon")
    if icon is not None:
        try:
            icon.stop()
        except Exception:
            pass
        TRAY["icon"] = None
    ROOT.destroy()


def toggle_auto(value):
    AUTO["on"] = bool(value)
    save_state(auto=AUTO["on"])
    ui.toast(ROOT, "自动检查：%s" % ("已打开，复制后会自动提醒" if AUTO["on"]
                                     else "已关闭，改用快捷键或点小球"),
             kind="ok" if AUTO["on"] else "info", ms=2400)


def show_menu(x, y):
    """右键小球：弹自己画的白面板（不用 tk.Menu，那个在 Windows 上不稳）。"""
    ui.BallPanel(ROOT, [
        {"label": "检查当前剪贴板", "command": lambda: ROOT.after(10, check_now)},
        {"label": "看一遍演示", "command": lambda: ROOT.after(10, run_demo_inline)},
        {"label": "使用教程", "command": lambda: ROOT.after(10, show_tutorial)},
        {"label": "检查历史", "command": lambda: ROOT.after(10, open_history)},
        {"separator": True},
        {"label": "复制后自动检查", "checked": AUTO["on"],
         "command": lambda: toggle_auto(not AUTO["on"])},
        {"separator": True},
        {"label": "设置…", "command": lambda: ROOT.after(10, open_settings)},
        {"separator": True},
        {"label": "退出", "command": quit_app},
    ], x, y)


# ---------------------------------------------------------------- 演示
def run_demo_inline():
    """菜单里点"看一遍演示"用：直接拿示例文本弹结果窗。"""
    findings = ENGINE.scan(SAMPLE_TEXT)
    dialog = ui.ResultDialog(ROOT, findings, SAMPLE_TEXT, engine_mod)
    choice = dialog.show()
    if choice == "replace":
        write_clipboard(ENGINE.apply(SAMPLE_TEXT, findings))
        ui.toast(ROOT, "演示：已把示例里的敏感内容替换并复制", kind="ok", ms=2600)
    else:
        ui.toast(ROOT, "演示结束，没动你的剪贴板", kind="info", ms=2400)


# ---------------------------------------------------------------- 各模式
def run_test():
    total = 0
    for name, sample in SAMPLE_CASES:
        findings = ENGINE.scan(sample)
        total += len(findings)
        print("\n【%s】命中 %d 处" % (name, len(findings)))
        for f in findings:
            print("   - [%s] %s  第 %d 行  %s"
                  % (engine_mod.SEVERITY_LABEL.get(f.severity, f.severity),
                     f.name, engine_mod.line_of(sample, f.start), f.preview))
        cleaned = ENGINE.apply(sample, findings)
        print("   替换后：%s" % cleaned.replace("\n", " / ")[:120])
    print("\n自检完成：规则 %d 条，共命中 %d 处。" % (len(ENGINE.compiled), total))
    if total == 0:
        print("⚠ 一处都没命中，规则文件可能没加载对。")
        sys.exit(1)


def run_flowtest():
    ui.OFFSCREEN = True
    ui.MUTE = True
    text = SAMPLE_TEXT
    findings = ENGINE.scan(text)
    dialog = ui.ResultDialog(ROOT, findings, text, engine_mod)
    ROOT.after(800, dialog._on_replace)
    choice = dialog.show()
    new_text = ENGINE.apply(text, findings)

    ok = (choice == "replace"
          and "[已隐藏" in new_text
          and "sk-proj" not in new_text
          and "13812345678" not in new_text)
    print("命中 %d 处，用户选择：%s" % (len(findings), choice))
    print("替换后（节选）：%s" % new_text.replace("\n", " / ")[:100])
    print("流程测试：%s" % ("通过" if ok else "失败"))
    ROOT.destroy()
    sys.exit(0 if ok else 1)


def run_snapshot():
    ui.OFFSCREEN = True
    findings = ENGINE.scan(SAMPLE_TEXT)
    dialog = ui.ResultDialog(ROOT, findings, SAMPLE_TEXT, engine_mod)
    ROOT.after(8000, lambda: dialog.win.destroy())
    dialog.show()
    ROOT.destroy()


def run_snapshot_welcome():
    ui.OFFSCREEN = True
    win = ui.show_welcome(ROOT, None, None, HOTKEY.upper())
    ROOT.after(8000, win.destroy)
    ROOT.mainloop()
    ROOT.destroy()


def run_demo():
    print("演示模式：假数据里有密钥、手机号、内网地址，看看能不能全找出来。\n")
    findings = ENGINE.scan(SAMPLE_TEXT)
    print("预设数据应命中 %d 处：" % len(findings))
    for f in findings:
        print("   - %s  %s" % (f.name, f.preview))
    print("\n下面弹出窗口（关掉窗口就会退出演示模式）……\n")

    def show_demo():
        dialog = ui.ResultDialog(ROOT, findings, SAMPLE_TEXT, engine_mod)
        choice = dialog.show()
        if choice == "replace":
            print("你选择了【替换】，替换后的内容是：\n")
            print(ENGINE.apply(SAMPLE_TEXT, findings))
        elif choice == "copy":
            print("你选择了【仍然复制原文】。")
        else:
            print("你选择了【取消】。")
        ROOT.after(200, ROOT.destroy)

    ROOT.withdraw()
    ROOT.after(400, show_demo)
    ROOT.mainloop()


def run_normal():
    try:
        import keyboard  # noqa: F401
    except ImportError:
        print("缺少 keyboard 库。请先运行：")
        print('  .venv\\Scripts\\pip install keyboard pyperclip')
        sys.exit(1)

    ROOT.withdraw()

    # 启动时先把当前剪贴板记成"旧的"：
    # 否则你昨天复制的东西会在今天启动时又弹一次窗
    try:
        LAST_CLIP["hash"] = fingerprint(read_clipboard())
    except Exception:
        pass

    if not install_hotkey():
        print("快捷键 %s 注册失败，可以右键绿球 → 设置，换一个快捷键" % HOTKEY)
        sys.exit(1)

    print("=" * 56)
    print("  粘贴哨兵 已启动（规则 %d 条）" % len(ENGINE.compiled))
    print("")
    print("  怎么用，三选一：")
    print("    1. 点右下角那个绿色小球")
    print("    2. 复制内容后按 %s" % HOTKEY.upper())
    print("    3. 右键小球 → 打开「复制后自动检查」")
    print("")
    print("  退出：右键小球 → 退出（或关掉这个黑窗口）")
    print("=" * 56)

    # 右下角悬浮球（自动化测试时放到屏幕外面，避免打扰）
    ball_pos = STATE.get("pos")
    if ui.MUTE:
        ball_pos = (-4000, -4000)
    BALL["obj"] = ui.FloatingBall(
        ROOT,
        on_check=check_now,
        on_menu=show_menu,
        on_move=lambda x, y: save_state(pos=[x, y]),
        pos=ball_pos,
    )

    # 第一次启动，教一遍
    def maybe_welcome():
        if load_state().get("welcome_shown"):
            return
        show_tutorial()

    ROOT.after(120, poll_queue)
    ROOT.after(120, poll_tray)
    ROOT.after(700, poll_show_flag)
    # 自动检查晚一点开始，免得和教程卡抢焦点
    ROOT.after(3000, poll_clipboard)
    if not ui.MUTE:
        # 系统托盘图标（测试模式不显示）
        start_tray()
        # 每次启动都露个脸，否则用户不知道它到底开没开
        ROOT.after(600, lambda: ui.toast(
            ROOT, "已启动 · 复制内容 → 点右下角小球", kind="ok", ms=3600))
        ROOT.after(900, maybe_welcome)
    ROOT.mainloop()
    icon = TRAY.get("icon")
    if icon is not None:
        try:
            icon.stop()
        except Exception:
            pass


# ---------------------------------------------------------------- 单实例
_MUTEX_HANDLE = None


def is_second_instance():
    """用系统互斥体判断是不是已经开着一个了。"""
    global _MUTEX_HANDLE
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = wintypes.HANDLE
        k32.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
        _MUTEX_HANDLE = k32.CreateMutexW(None, False, "PasteSentinel_SingleInstance_v1")
        return ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS
    except Exception:
        return False


def notify_already_running():
    """已经有实例在跑了：闪一句提示，然后自己退出。"""
    try:
        r = tk.Tk()
        r.withdraw()
        ui.toast(r, "已经在运行了 · 小球在右下角", kind="info", ms=4500)
        r.after(4800, r.destroy)
        r.mainloop()
    except Exception:
        pass


SHOW_FLAG = os.path.join(BASE, "show.flag")


def bring_ball_back():
    """第二次双击图标时，让已经在跑的那份把小球重新亮出来。"""
    b = BALL.get("obj")
    if b is None:
        return
    try:
        b.show_again()
        ui.toast(ROOT, "小球在这儿 · 双击图标就能把它叫出来", kind="ok", ms=2000)
    except Exception:
        pass


def poll_show_flag():
    try:
        if os.path.exists(SHOW_FLAG):
            try:
                os.remove(SHOW_FLAG)
            except Exception:
                pass
            bring_ball_back()
    except Exception:
        pass
    ROOT.after(700, poll_show_flag)


def icon_path():
    """返回可用的图标路径。

    踩过的坑：这台机器上 Windows 读不了「文档」目录里的 .ico（图标变空白文档），
    但「公共用户目录」和临时目录都可以。所以把图标复制到 C:\\Users\\Public 下再用。
    """
    src = os.path.join(BASE, "app.ico")
    if not os.path.exists(src):
        return None
    try:
        public = os.environ.get("PUBLIC") or r"C:\Users\Public"
        dst_dir = os.path.join(public, "PasteSentinel")
        os.makedirs(dst_dir, exist_ok=True)
        dst = os.path.join(dst_dir, "app.ico")
        if (not os.path.exists(dst)
                or os.path.getmtime(src) > os.path.getmtime(dst)):
            import shutil
            shutil.copyfile(src, dst)
        return dst
    except Exception:
        return src


# ---------------------------------------------------------------- 入口
def main():
    global ROOT
    parser = argparse.ArgumentParser(description="粘贴哨兵 - 发送前检查剪贴板")
    parser.add_argument("--demo", action="store_true", help="演示模式")
    parser.add_argument("--test", action="store_true", help="规则自检")
    parser.add_argument("--flowtest", action="store_true", help="离屏完整流程测试")
    parser.add_argument("--snapshot", action="store_true", help="离屏渲染结果弹窗")
    parser.add_argument("--snapshotw", action="store_true", help="离屏渲染引导卡片")
    parser.add_argument("--nofx", action="store_true", help="静音模式（自动化测试用）")
    args = parser.parse_args()

    ui.MUTE = bool(args.nofx)

    # 只有正常模式才做单实例判断（测试模式可以随便开）
    if not (args.test or args.flowtest or args.snapshot or args.snapshotw):
        if is_second_instance():
            # 已经有在跑的：留个标记，让它把小球亮出来
            try:
                with open(SHOW_FLAG, "w", encoding="utf-8") as fh:
                    fh.write("show")
            except Exception:
                pass
            if not ui.MUTE:
                notify_already_running()
            return

    ROOT = tk.Tk()
    ROOT.withdraw()
    ICON_PATH = icon_path()
    if ICON_PATH:
        try:
            ROOT.iconbitmap(ICON_PATH)
        except Exception:
            pass
        ui.APP_ICON = ICON_PATH
    try:
        from ctypes import windll
        ROOT.tk.call("tk", "scaling", windll.user32.GetDpiForSystem() / 72.0)
    except Exception:
        pass

    # 界面里的异常默认只打到标准错误，无窗口模式下会凭空消失。
    # 这里接管一下：写日志 + 给用户一句话。
    def _tk_error(exc, val, tb):
        import traceback
        text = "".join(traceback.format_exception(exc, val, tb))
        try:
            import time
            with open(os.path.join(BASE, "错误日志.txt"), "a", encoding="utf-8") as fh:
                fh.write("\n===== %s =====\n%s" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
        except Exception:
            pass
        try:
            ui.toast(ROOT, "出错了，详情见文件夹里的 错误日志.txt", kind="warn", ms=3000)
        except Exception:
            pass

    ROOT.report_callback_exception = _tk_error

    if args.test:
        run_test()
    elif args.flowtest:
        run_flowtest()
    elif args.snapshot:
        run_snapshot()
    elif args.snapshotw:
        run_snapshot_welcome()
    elif args.demo:
        run_demo()
    else:
        run_normal()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback
        tb = traceback.format_exc()
        try:
            with open(os.path.join(BASE, "错误日志.txt"), "a", encoding="utf-8") as fh:
                import time
                fh.write("\n===== %s =====\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
                fh.write(tb)
        except Exception:
            pass
        # 没有控制台的时候，至少让用户看到一句话
        try:
            from ctypes import windll
            windll.user32.MessageBoxW(
                0,
                "粘贴哨兵出错了，详细信息已写入「错误日志.txt」。\n\n%s"
                % tb.strip().splitlines()[-1][:300],
                "粘贴哨兵",
                0x10,
            )
        except Exception:
            pass
        sys.exit(1)
