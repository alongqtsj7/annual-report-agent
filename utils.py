"""
============================================================
  utils.py — 工具函数
  日志输出、重试装饰器、表格打印等通用功能
============================================================
"""

import functools
import time
from datetime import datetime


def log(msg: str, level: str = "INFO"):
    """带时间戳的统一日志输出（兼容Windows GBK终端）"""
    ts = datetime.now().strftime("%H:%M:%S")
    # 移除 emoji / 替换为 ASCII（Windows GBK 终端不支持 UTF-8 emoji）
    clean = msg
    for emoji, alt in EMOJI_MAP.items():
        clean = clean.replace(emoji, alt)
    # 兜底：替换所有剩余的非GBK字符（如漏网的emoji）
    try:
        print(f"[{ts}] [{level}] {clean}")
    except UnicodeEncodeError:
        # 逐字符替换
        safe = ""
        for ch in clean:
            try:
                ch.encode("gbk")
                safe += ch
            except UnicodeEncodeError:
                safe += "?"
        print(f"[{ts}] [{level}] {safe}")


# emoji 替换表（Windows GBK 终端兼容）
EMOJI_MAP = {
    "✅": "[OK]",
    "❌": "[X]",
    "❗": "[!]",
    "⚠️": "[WARN]",
    "ℹ️": "[i]",
    "⏳": "[..]",
    "✏️": "[/]",
    "✨": "[*]",
    "\U0001f4c4": "[DOC]",
    "\U0001f4cb": "[LST]",
    "\U0001f4c8": "[CHT]",
    "\U0001f4ca": "[CHT]",
    "\U0001f4e6": "[PAK]",
    "\U0001f4e5": "[OUT]",
    "\U0001f509": "[INF]",
    "\U0001f916": "[AI]",
    "\U0001f50d": "[SRH]",
    "\U0001f50e": "[SRH]",
    "\U0001f9e9": "[PUZ]",
    "\U0001f511": "[KEY]",
    "\U0001f5c4️": "[DB]",
    "\U0001f4be": "[DB]",
    "\U0001f4c1": "[DIR]",
    "\U0001f4c2": "[DIR]",
    "\U0001f3f7️": "[PRT]",
    "⭐": "[*]",
    "\U0001f31f": "[*]",
    "\U0001f389": "[!]",
    "‼️": "[!!]",
    "\U0001f4a1": "[IDEA]",
    "\U0001f6a8": "[ALERT]",
    "\U0001f514": "[NOTIF]",
    "\U0001f4ac": "[SAY]",
    "\U0001f4ad": "[THINK]",
    "\U0001f44d": "[OK]",
    "\U0001f44e": "[NO]",
    "\U0001f4a0": "[INFO]",
    "\U0001f9e0": "[BRAIN]",
}


def retry(max_attempts: int = 2, delay: float = 1.0):
    """
    函数重试装饰器 —— LLM 调用偶尔失败时自动重试

    用法：
        @retry(max_attempts=3)
        def call_llm(...):
            ...
    """
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            last_error = None
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    last_error = e
                    log(f"第{attempt}次调用失败: {e}", "WARN")
                    if attempt < max_attempts:
                        log(f"{delay}秒后重试...", "INFO")
                        time.sleep(delay)
            log(f"重试{max_attempts}次后仍然失败", "ERROR")
            raise last_error
        return wrapper
    return decorator


def print_table(headers: list, rows: list[list]):
    """
    在终端打印 ASCII 格式表格

    参数：
        headers: ["公司名", "营业收入", "净利润"]
        rows: [["茅台", "1500亿", "700亿"], ...]
    """
    if not rows:
        log("无数据", "WARN")
        return

    # 计算每列最大宽度
    col_widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            col_widths[i] = max(col_widths[i], len(str(cell)))

    # 画表头分隔线
    sep = "+" + "+".join("-" * (w + 2) for w in col_widths) + "+"
    print(sep)

    # 打印表头
    header_row = "|" + "|".join(f" {h.center(col_widths[i])} " for i, h in enumerate(headers)) + "|"
    print(header_row)
    print(sep)

    # 打印数据行
    for row in rows:
        data_row = "|" + "|".join(f" {str(row[i]).ljust(col_widths[i])} " for i in range(len(headers))) + "|"
        print(data_row)
    print(sep)
