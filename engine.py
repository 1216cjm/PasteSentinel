# -*- coding: utf-8 -*-
"""粘贴哨兵 - 规则引擎

负责四件事：
1. 把 rules.json 里的规则读进来
2. 扫描一段文本，找出所有命中
3. 把命中内容打码，用于在窗口里显示（不能把密钥原文摊在屏幕上）
4. 把命中的内容替换掉，得到"干净"的文本

这个文件不碰界面、不碰剪贴板，只做纯计算，所以最好测。
"""

import json
import re

# 严重程度的排序权重：数字越大越严重
SEVERITY_RANK = {"high": 3, "medium": 2, "low": 1}
SEVERITY_LABEL = {"high": "高危", "medium": "注意", "low": "提示"}


class Finding:
    """一处命中。"""

    __slots__ = ("rule_id", "name", "category", "severity",
                 "start", "end", "preview", "replacement")

    def __init__(self, rule, start, end, preview):
        self.rule_id = rule["id"]
        self.name = rule["name"]
        self.category = rule.get("category", "其他")
        self.severity = rule.get("severity", "medium")
        self.start = start
        self.end = end
        self.preview = preview
        self.replacement = rule.get("replacement") or ("[已隐藏:%s]" % rule["name"])


def mask(raw, head=4, tail=3):
    """把一段敏感内容打码。比如 sk-Ab3d****9f2、138****78。"""
    raw = raw.strip()
    n = len(raw)
    if n <= 6:
        return (raw[:1] + "***") if n > 1 else "***"
    if n <= 12:
        return raw[:3] + "****" + raw[-2:]
    return raw[:head] + "****" + raw[-tail:]


class Engine:
    def __init__(self, rules_path, max_scan_chars=200000):
        self.rules_path = rules_path
        self.max_scan_chars = max_scan_chars
        self.compiled = []
        self.load()

    def load(self):
        """读取规则文件，编译成正则。返回可用规则条数。"""
        with open(self.rules_path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)

        compiled = []
        for rule in data.get("rules", []):
            if not rule.get("enabled", True):
                continue
            pattern = rule.get("pattern", "")
            if rule.get("kind") == "keyword":
                pattern = re.escape(pattern)
            try:
                regex = re.compile(pattern)
            except re.error as exc:
                print("[规则错误] %s 的正则写错了，已跳过：%s" % (rule.get("id"), exc))
                continue
            compiled.append((rule, regex))

        self.compiled = compiled
        return len(compiled)

    # ---------- 给设置窗口用的读写 ----------
    def load_raw(self):
        """原样读出整个规则文件（包括被关掉的规则）。"""
        with open(self.rules_path, "r", encoding="utf-8-sig") as f:
            return json.load(f)

    def save_raw(self, data):
        with open(self.rules_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def set_enabled_map(self, mapping):
        """批量设置规则开关，然后重新加载。mapping: {规则id: True/False}"""
        data = self.load_raw()
        changed = 0
        for rule in data.get("rules", []):
            rid = rule.get("id")
            if rid in mapping:
                rule["enabled"] = bool(mapping[rid])
                changed += 1
        self.save_raw(data)
        self.load()
        return changed

    def disable_rules(self, rule_ids):
        """把若干条规则关掉（弹窗里"这类以后不提醒"用）。"""
        ids = set(rule_ids)
        if not ids:
            return 0
        return self.set_enabled_map({rid: False for rid in ids})

    def scan(self, text):
        """扫描文本，返回不重叠的命中列表（按出现位置排序）。"""
        findings = []
        limit = min(len(text), self.max_scan_chars)

        for rule, regex in self.compiled:
            for match in regex.finditer(text, 0, limit):
                start, end = match.span()
                if end <= start:
                    continue
                findings.append(Finding(rule, start, end, mask(match.group(0))))

        return _resolve_overlaps(findings)

    def apply(self, text, findings):
        """按命中列表替换文本。从后往前替换，这样下标不会错位。"""
        out = text
        for f in sorted(findings, key=lambda x: x.start, reverse=True):
            out = out[:f.start] + f.replacement + out[f.end:]
        return out


def _resolve_overlaps(findings):
    """两处命中重叠时，保留更重要的那一处，避免同一段被替换两次。

    重要程度 = 严重级别优先，其次命中的内容更长。
    这样「环境变量」这种大范围、低级别的命中，不会盖住里面更精确的「API Key」。
    """
    if not findings:
        return []
    ordered = sorted(
        findings,
        key=lambda f: (-SEVERITY_RANK.get(f.severity, 0), -(f.end - f.start), f.start),
    )
    kept = []
    for f in ordered:
        if all(f.end <= k.start or f.start >= k.end for k in kept):
            kept.append(f)
    kept.sort(key=lambda f: f.start)
    return kept


def line_of(text, offset):
    """算某个字符位置在第几行（从 1 开始）。"""
    return text.count("\n", 0, offset) + 1
