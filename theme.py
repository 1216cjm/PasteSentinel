# -*- coding: utf-8 -*-
"""粘贴哨兵 - 主题（颜色 + 字体）

设计原则（按用户要求重做）：
1. 白底。不用深色卡片，不像"AI 生成的东西"。
2. 只有一个主色（Windows 蓝），其余全是灰阶。
   红/橙只用在"严重程度"的圆点上，不再有荧光绿、荧光蓝。
3. 正文用衬线字（宋体 / Times 风格），标题用黑体——接近正式文档和论文的排版。
4. 边框用 1 像素浅灰，不用大色块分隔。
"""

import tkinter as tk
from tkinter import font as tkfont

# ---------- 颜色 ----------
BG          = "#FFFFFF"   # 窗口底色：纯白
BG_SOFT     = "#F7F8FA"   # 次级区域：极浅灰
BG_HOVER    = "#F0F2F5"   # 鼠标悬停
BORDER      = "#E1E4E8"   # 分隔线 / 边框
BORDER_DARK = "#C9D1D9"   # 控件边框

TEXT        = "#1F2328"   # 正文
TEXT_DIM    = "#59636E"   # 次要文字
TEXT_FAINT  = "#8B949E"   # 更淡的说明
TEXT_LINK   = "#3A3A3A"   # 文字链接：加下划线的深灰，不用蓝色

ACCENT      = "#0F6CBD"   # 保留给链接等极少数地方
ACCENT_DARK = "#0B5AA0"
ACCENT_FG   = "#FFFFFF"

# 按钮：Windows 11 风格的白底 + 细边框，不用彩色填充
BTN_BG          = "#FFFFFF"
BTN_BG_HOVER    = "#F2F2F2"
BTN_BORDER      = "#D4D4D4"
BTN_BORDER_MAIN = "#9A9A9A"   # 主按钮边框更深一点，用来区分层级

# 悬浮球：中性深灰，不用蓝色
BALL_BG       = "#474F58"
BALL_BG_HOVER = "#5B646E"

SEV_HIGH    = "#C42B1C"   # 高危：暗红
SEV_MED     = "#9A6700"   # 注意：暗橙
SEV_LOW     = "#59636E"   # 提示：灰

# 兼容旧代码里的名字
GREEN = ACCENT
GREEN_FG = ACCENT_FG
FG = TEXT
FG_DIM = TEXT_DIM
FG_FAINT = TEXT_FAINT
AMBER = SEV_MED
RED = SEV_HIGH
BLUE = ACCENT

# ---------- 字体 ----------
_cached_families = None
_cached_fonts = None


def _families():
    global _cached_families
    if _cached_families is None:
        try:
            _cached_families = set(tkfont.families())
        except Exception:
            _cached_families = set()
    return _cached_families


def _first_available(names, fallback="TkDefaultFont"):
    fams = _families()
    for name in names:
        if name in fams:
            return name
    return fallback


def cjk_serif():
    """正文：宋体一类。论文正文常用宋体，屏幕上也清楚。"""
    return _first_available(
        ("宋体", "SimSun", "Source Han Serif SC", "思源宋体", "Songti SC"),
        "TkDefaultFont")


def cjk_ui():
    """标题和控件文字：黑体一类，Windows 上的标准界面字体。"""
    return _first_available(
        ("Microsoft YaHei UI", "Microsoft YaHei", "微软雅黑", "SimHei", "Segoe UI"),
        "TkDefaultFont")


def fonts(reload=False):
    """字号对齐 Windows 系统界面：正文 9pt、标题 12pt、区块标题 10pt。

    说明：上一版正文用过宋体（论文正文的常规字体），但在屏幕上偏细、
    和系统界面不统一，所以改回微软雅黑。
    """
    global _cached_fonts
    if _cached_fonts is not None and not reload:
        return _cached_fonts
    sans = cjk_ui()
    _cached_fonts = {
        "title":   (sans, 12, "bold"),   # 弹窗主标题
        "heading": (sans, 10, "bold"),   # 区块标题
        "body":    (sans, 9),            # 正文（Windows 默认字号）
        "body_b":  (sans, 9, "bold"),    # 正文强调
        "small":   (sans, 9),            # 注解
        "ui":      (sans, 9),            # 按钮
        "ui_b":    (sans, 9, "bold"),    # 主按钮
        "ui_small": (sans, 9),           # 菜单、小链接
        "ball":    (sans, 14, "bold"),   # 悬浮球上的字
    }
    return _cached_fonts


def px(v):
    """96dpi 下的设计尺寸 -> 当前屏幕实际像素。"""
    try:
        from ctypes import windll
        scale = max(1.0, windll.user32.GetDpiForSystem() / 96.0)
    except Exception:
        scale = 1.0
    return int(round(v * scale))
