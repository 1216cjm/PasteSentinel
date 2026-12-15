# -*- coding: utf-8 -*-
"""粘贴哨兵 - 检查历史

只记录：什么时间、命中了哪些类型、你最后怎么处理的。
**绝不保存剪贴板原文**，只存类型名字（如"手机号"、"密码"）。

存在项目目录的 history.json，最多保留最近 500 条。
"""

import json
import os
import time

BASE = os.path.dirname(os.path.abspath(__file__))
HISTORY_FILE = os.path.join(BASE, "history.json")
MAX_ENTRIES = 500


def load():
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def save(entries):
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as fh:
            json.dump(entries, fh, ensure_ascii=False, indent=2)
        return True
    except Exception:
        return False


def add(source, action, findings):
    """记一条。findings 是 engine.Finding 列表（只取类型名，不取内容）。"""
    entry = {
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "source": source,               # user（主动） / auto（自动）
        "action": action,               # replace / copy / cancel / skip / ignore
        "names": sorted({f.name for f in findings}),
        "count": len(findings),
    }
    entries = load()
    entries.append(entry)
    if len(entries) > MAX_ENTRIES:
        entries = entries[-MAX_ENTRIES:]
    save(entries)
    return entry


def clear():
    return save([])
