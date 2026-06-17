"""
============================================================
  extractor.py — PDF 表格提取引擎（核心模块 ⭐）

  从年报 PDF 中自动定位并提取三大报表的表格数据。
  处理跨页合并、表头去重、科目层级推断等实际问题。
============================================================

流程：
    PDF文件 → detect_table_pages() 定位报表页码范围
           → extract_table_with_pdfplumber() 提取原始表格
           → merge_cross_page_tables() 跨页续表合并
           → clear_repeated_headers() 去除重复表头
           → infer_item_levels() 推断科目层级
           → 返回结构化数据 → 交给 table_parser.py
"""

import re
import pdfplumber
import config
from utils import log


def extract_text_from_pdf(pdf_path: str) -> str:
    """提取PDF全部文本（用于表格关键词定位）"""
    log(f"正在读取PDF全文: {pdf_path}")
    text_parts = []
    with pdfplumber.open(pdf_path) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text()
            if text:
                text_parts.append(f"--- 第{i+1}页 ---\n{text}")
            if (i + 1) % 50 == 0:
                log(f"  已读取 {i+1}/{len(pdf.pages)} 页...")
    full = "\n".join(text_parts)
    log(f"PDF读取完成: {len(full)} 字符, {len(pdf.pages)} 页")
    return full


def detect_table_pages(pdf_path: str) -> dict:
    """
    通过关键词检测，定位三大报表在PDF中的页码范围 ⭐

    策略：
        - 扫描 PDF 每一页，匹配关键词（强信号 + 弱信号组合）
        - 每张表独立检测：
            a) 强信号（标题"资产负债表/利润表/现金流量表"）→ 最高优先级
            b) 次强信号（组合关键词如"营业收入+营业成本"）→ 辅助定位
            c) 锚点推断（以资产负债表为基准，向前/向后推断）
        - 先检测到的为起始页，最多跨 TABLE_WINDOW 页

    返回：
        {
            "balance_sheet": {"start": 5, "end": 8, "pages": [5,6,7,8]},
            "income_statement": {"start": 9, "end": 10, "pages": [9,10]},
            "cashflow": {"start": 11, "end": 13, "pages": [11,12,13]}
        }
    """
    result = {
        "balance_sheet": None,
        "income_statement": None,
        "cashflow": None,
    }

    log("正在检测三大报表的页码范围...")
    with pdfplumber.open(pdf_path) as pdf:
        total_pages = min(len(pdf.pages), config.MAX_PAGES)

        # 财务报表通常在年报后半部分
        min_search_page = 40
        TABLE_WINDOW = 5

        # 扫描每一页，记录匹配状态
        strong_found = {}  # stmt_type -> 0-based page index
        weak_found = {}    # stmt_type -> 0-based page index (组合信号)

        for i in range(min_search_page, total_pages):
            text = pdf.pages[i].extract_text() or ""

            for stmt_type in ["balance_sheet", "income_statement", "cashflow"]:
                # 如果已找到强信号，跳过
                if stmt_type in strong_found:
                    continue

                keywords = config.TABLE_KEYWORDS.get(stmt_type, [])
                for kw in keywords:
                    if kw in ["资产负债表", "利润表", "现金流量表"] and kw in text:
                        strong_found[stmt_type] = i
                        break

            # 次强检测：用组合关键词（利润表的"营业收入+营业成本+净利润"）
            if "income_statement" not in strong_found and "income_statement" not in weak_found:
                is_weak_count = sum(1 for kw in ["营业收入", "营业成本", "净利润"] if kw in text)
                if is_weak_count >= 2:
                    weak_found["income_statement"] = i

            if "cashflow" not in strong_found and "cashflow" not in weak_found:
                cf_weak_count = sum(1 for kw in ["经营活动", "投资活动", "筹资活动"] if kw in text)
                if cf_weak_count >= 2:
                    weak_found["cashflow"] = i

        # 去假阳性检测：如果利润表和资产负债表在同一页找到强信号，
        # 大概率是 section header 在同一页提到了两个词，不是真的利润表
        bs_start = strong_found.get("balance_sheet")
        is_start = strong_found.get("income_statement")
        cf_start = strong_found.get("cashflow")

        if is_start is not None and bs_start is not None and is_start == bs_start:
            log(f"  利润表强信号与资产负债表在同一页({is_start+1})，视为假阳性")
            del strong_found["income_statement"]
            is_start = None

        # 强信号优先，其次弱信号，最后锚点推断
        if is_start is None:
            is_start = weak_found.get("income_statement")
        if cf_start is None:
            cf_start = weak_found.get("cashflow")

        if bs_start is not None:
            bs_end = min(bs_start + TABLE_WINDOW, total_pages - 1)
            result["balance_sheet"] = {
                "start": bs_start + 1, "end": bs_end + 1,
                "pages": [p + 1 for p in range(bs_start, bs_end + 1)],
            }
            log(f"  balance_sheet: {bs_start+1}-{bs_end+1}页")

            # 利润表：独立检测优先，否则在 bs 之后或之前各搜索一段
            if is_start is None:
                log("  利润表: 未检测到强信号，正在搜索周围页面...")
                # 在 bs 前后各搜索 10 页
                search_start = max(min_search_page, bs_start - 10)
                search_end = min(bs_start + 10, total_pages - 1)
                for j in range(search_start, search_end + 1):
                    if j < bs_start or j > bs_end:
                        text = pdf.pages[j].extract_text() or ""
                        is_weak_count = sum(1 for kw in ["营业收入", "营业成本", "净利润"]
                                            if kw in text)
                        if is_weak_count >= 2:
                            is_start = j
                            log(f"  利润表组合信号在 {j+1} 页")
                            break
            if is_start is None:
                # 仍找不到，使用保守推断：在bs之后
                is_start = bs_end + 1
                log(f"  利润表: 信号探测失败，假设在 bs 之后 ({is_start+1}页)")

            is_end = min(is_start + TABLE_WINDOW, total_pages - 1)
            # 防止利润表与现金流量表重叠
            if cf_start is not None and is_end >= cf_start:
                is_end = cf_start - 1
                log(f"  income_statement 调整为 {is_start+1}-{is_end+1}页 (避免重叠)")
            result["income_statement"] = {
                "start": is_start + 1, "end": is_end + 1,
                "pages": [p + 1 for p in range(is_start, is_end + 1)],
            }
            log(f"  income_statement: {is_start+1}-{is_end+1}页" +
                ("" if "income_statement" in strong_found or "income_statement" in weak_found else " (推断)"))

            # 现金流量表
            if cf_start is None:
                cf_start = bs_end + 1
            cf_end = min(cf_start + TABLE_WINDOW, total_pages - 1)
            result["cashflow"] = {
                "start": cf_start + 1, "end": cf_end + 1,
                "pages": [p + 1 for p in range(cf_start, cf_end + 1)],
            }
            log(f"  cashflow: {cf_start+1}-{cf_end+1}页" +
                ("" if "cashflow" in strong_found or "cashflow" in weak_found
                 else " (推断)"))

    return result


def extract_table_with_pdfplumber(pdf_path: str, pages: list[int]) -> list[list]:
    """
    使用 pdfplumber 从指定页提取表格 ⭐

    返回：[[行1], [行2], ...]
    每行 = [列1, 列2, 列3, ...]
    """
    if not pages:
        return []

    log(f"正在提取{pages[0]}-{pages[-1]}页的表格...")
    all_rows = []

    with pdfplumber.open(pdf_path) as pdf:
        for page_num in pages:
            page_idx = page_num - 1  # pdfplumber 是0-based
            if page_idx >= len(pdf.pages):
                continue

            page = pdf.pages[page_idx]
            tables = page.extract_tables()

            if tables:
                for table in tables:
                    for row in table:
                        # 清理 None 和纯空格
                        cleaned = [str(c).strip() if c else "" for c in row]
                        # 跳过全空行
                        if any(c for c in cleaned if c):
                            all_rows.append(cleaned)
            else:
                # pdfplumber 没识别到表格 → 回退为文本行
                text = page.extract_text() or ""
                lines = text.split("\n")
                for line in lines:
                    line = line.strip()
                    if line:
                        all_rows.append([line])

    log(f"  提取到 {len(all_rows)} 行原始数据")
    return all_rows


def clear_repeated_headers(rows: list[list]) -> list[list]:
    """
    去除跨页重复表头

    PDF 跨页时每页顶部会把表头重打一遍（如"项目/行次/期末余额/期初余额"），
    这些重复行会干扰后续处理，需要去掉。

    策略：如果某行和上一行完全相同，或包含明显的表头关键词，则移除
    """
    if not rows:
        return []

    header_keywords = ["项目", "行次", "期末", "期初", "年初", "年末",
                       "本期", "上期", "金额", "报表", "单位"]

    cleaned = []
    seen_rows = set()

    for row in rows:
        row_str = "|".join(row).strip()

        # 跳过空行
        if not row_str:
            continue

        # 跳过纯分隔符行（如 ---+---+---）
        if re.match(r'^[\s\-\|_+=]+$', row_str):
            continue

        # 跳过表头重复行（如果内容和前一行太像）
        # 检测：这一行是不是"项目 行次 期末余额"这种表头
        header_count = sum(1 for kw in header_keywords if kw in row_str)
        if header_count >= 2 and len(row_str) < 30:
            # 很可能是表头，跳过
            continue

        # 跳过完全重复的行
        if row_str not in seen_rows:
            seen_rows.add(row_str)
            cleaned.append(row)

    return cleaned


def merge_cross_page_tables(raw_tables: dict) -> dict:
    """
    合并跨页续表 ⭐

    年报的大表（如资产负债表）经常跨2-3页。
    每页的表头会被各页单独提取，需要合并。

    输入：{"balance_sheet": [[行1], ...], ...}
    输出：同上，但跨页表已合并
    """
    merged = {}
    for stmt_type, rows in raw_tables.items():
        if rows:
            merged[stmt_type] = clear_repeated_headers(rows)
        else:
            merged[stmt_type] = []
    return merged


def infer_item_levels(rows: list[list]) -> list[dict]:
    """
    推断科目层级 ⭐

    年报中的科目有层级关系：
        "一、营业收入"                     → level 0（一级科目，加粗）
        "  （1）主营业务收入"             → level 1（二级科目，缩进）
        "    其中：销售商品收入"          → level 2（三级科目，更多缩进）

    输入：[["一、营业收入", "100亿", "80亿"], ...]
    输出：[{"item_name":"一、营业收入", "item_level":0, ...}, ...]

    策略：
        - 用正则匹配序号前缀判断层级
        - 科目名如果有"合计""总计""小计" → 标记为 special=True
        - 过滤掉明显不是财务报表条目的行（如人员统计、教育程度等）
    """
    if not rows:
        return []

    result = []

    # 层级判断的正则
    level_patterns = [
        (0, r'^[一二三四五六七八九十]+[、．. ]'),        # 一、  二、  （一级）
        (1, r'^[（\(][一二三四五六七八九十]+[）\)]'),     # （一）（二）（二级）
        (1, r'^[①②③④⑤⑥⑦⑧⑨⑩]'),                       # 枚举符号
        (2, r'^[0-9]+[、．.．]'),                          # 1、  2、  （三级）
        (2, r'^[（\(][0-9]+[）\)]'),                      # （1）（2）（三级）
    ]

    subtotal_keywords = ["合计", "总计", "小计", "净额", "净"]

    # 非财务条目的关键词（这些是业务描述/分析文本，不是财务表格行）
    non_financial_keywords = [
        "学历", "博士", "硕士", "本科", "大专", "年龄", "员工", "人员", "人数",
        "占比", "比例", "结构", "构成", "教育",
        "产品", "白酒", "茅台酒", "系列酒", "销售模式", "批发", "直销",
        "境内", "境外", "区域", "地区", "行业",
        "前五", "主要客户", "供应商", "关联方",
        "分公司", "子公司", "控股", "参股",
        "在建", "募投", "项目", "产能",
    ]

    for row in rows:
        # 取第一列作为科目名
        item_name = row[0].strip() if row else ""

        if not item_name:
            continue

        # 过滤非财务条目：如果第一列包含明显的非指标关键词，跳过
        if any(kw in item_name for kw in non_financial_keywords):
            # 但保留含"合计/总计"的行（可能是分项汇总）
            if not any(kw in item_name for kw in ["合计", "总计", "小计"]):
                continue

        # 默认层级 = 继承上一行，或0
        level = result[-1]["item_level"] if result else 0

        # 用正则匹配层级
        for lvl, pattern in level_patterns:
            if re.match(pattern, item_name):
                level = lvl
                break

        # 特殊规则：含"合计/总计/小计"的行 → 保持上一级的 level，不加缩进
        is_subtotal = any(kw in item_name for kw in subtotal_keywords)

        # "其中：" → 通常是提示性文字，可忽略
        if item_name.startswith("其中"):
            continue

        # 提取数值 — 跳过中间的空白列和附注编号列
        # 年报表格常见格式：[科目名, 附注(可空/编号), 金额1(本期), 金额2(上期)]
        vals = []
        for cell in row[1:]:
            cleaned = cell.strip().replace(",", "").replace("，", "").replace(" ", "")
            if cleaned and cleaned not in ("None", "null"):
                is_date = bool(re.match(r'^\d{4}-\d{1,2}-\d{1,2}$', cleaned))
                is_number = bool(re.match(r'^-?\d+(\.\d+)?$', cleaned))
                if is_number and not is_date:
                    vals.append(cleaned)

        # 如果提取到 >=3 个数字且第一个很小（<10000），大概率是附注编号，跳过
        if len(vals) >= 3 and vals[0].lstrip('-').isdigit() and float(vals[0]) < 10000:
            vals = vals[1:]

        result.append({
            "item_name": item_name,
            "item_level": level,
            "value_1": float(vals[0]) if len(vals) > 0 and vals[0] else None,
            "value_2": float(vals[1]) if len(vals) > 1 and vals[1] else None,
            "raw_cells": [c.strip() for c in row[1:] if c and c.strip()],  # 原始列数据给LLM参考
            "is_subtotal": is_subtotal,
            "sort_order": len(result),
        })

    return result


def extract_all_tables(pdf_path: str) -> dict:
    """
    主入口 — 协调整个提取流程 ⭐

    返回：
        {
            "pdf_path": "xxx.pdf",
            "company_name": "贵州茅台",  # 从PDF第一页提取
            "report_year": 2024,         # 从PDF第一页提取
            "tables": {
                "balance_sheet": [{"item_name":..., "item_level":..., ...}, ...],
                "income_statement": [...],
                "cashflow": [...]
            },
            "page_ranges": { ... }       # 报表页码范围
        }
    """
    import pdfplumber

    log(f"\n{'='*50}")
    log(f"📄 Agent: 开始提取年报表格")
    log(f"文件: {pdf_path}")
    log(f"{'='*50}")

    # 第1步：检测报表页码范围
    page_ranges = detect_table_pages(pdf_path)

    # 第2步：从PDF第一页获取公司名称和报告年度
    company_name = "未知公司"
    report_year = None
    try:
        with pdfplumber.open(pdf_path) as pdf:
            first_page_text = pdf.pages[0].extract_text() or ""
            # 尝试匹配公司名（通常在"XX年度报告"之前）
            match = re.search(r'([一-鿿]{2,20}股份有限公司)', first_page_text)
            if match:
                company_name = match.group(1)
            else:
                match = re.search(r'([一-鿿]{2,20}有限公司)', first_page_text)
                if match:
                    company_name = match.group(1)
            # 匹配年度
            match = re.search(r'(\d{4})\s*年\s*(?:度报告|半年度报告|第一季度报告)', first_page_text)
            if match:
                report_year = int(match.group(1))
            else:
                match = re.search(r'(\d{4})\s*年度', first_page_text)
                if match:
                    report_year = int(match.group(1))
            # 如果PDF第一页没找到，尝试从文件名提取
            if not report_year:
                import os as os_mod
                fname = os_mod.path.basename(pdf_path)
                match = re.search(r'(\d{4})', fname)
                if match:
                    report_year = int(match.group(1))
    except Exception as e:
        log(f"提取公司名称失败: {e}", "WARN")

    log(f"公司: {company_name}")
    log(f"年度: {report_year or '未知'}")

    # 第3步：提取每张报表的表格
    raw_tables = {}
    for stmt_type in ["balance_sheet", "income_statement", "cashflow"]:
        page_info = page_ranges.get(stmt_type)
        if page_info and page_info.get("pages"):
            rows = extract_table_with_pdfplumber(pdf_path, page_info["pages"])
            raw_tables[stmt_type] = rows
        else:
            log(f"  {stmt_type}: 未检测到该报表", "WARN")
            raw_tables[stmt_type] = []

    # 第4步：跨页合并 & 去重表头
    merged_tables = merge_cross_page_tables(raw_tables)

    # 第5步：推断科目层级
    # 如果表格行数太少（< 10行），大概率pdfplumber没提取好表格，
    # 这种情况回退为提取原始文本发给LLM处理
    MIN_TABLE_ROWS = 10
    structured = {}
    for stmt_type, rows in merged_tables.items():
        if len(rows) < MIN_TABLE_ROWS:
            log(f"  {stmt_type}: 仅{len(rows)}行表格数据，回退为文本提取...", "WARN")
            # 重新提取这一页的原始文本
            page_info = page_ranges.get(stmt_type)
            if page_info and page_info.get("pages"):
                all_text = ""
                with pdfplumber.open(pdf_path) as pdf:
                    for p in page_info["pages"]:
                        page_idx = p - 1
                        if page_idx < len(pdf.pages):
                            t = pdf.pages[page_idx].extract_text() or ""
                            all_text += f"\n--- 第{p}页 ---\n{t}"
                # 把文本当成一行数据
                structured[stmt_type] = [{"item_name": line.strip(),
                                          "item_level": 0, "value_1": None,
                                          "value_2": None, "is_subtotal": False,
                                          "sort_order": i}
                                         for i, line in enumerate(all_text.split("\n"))
                                         if line.strip()]
            else:
                structured[stmt_type] = []
        else:
            structured[stmt_type] = infer_item_levels(rows)
        log(f"  {stmt_type}: {len(structured[stmt_type])} 条科目")

    return {
        "pdf_path": pdf_path,
        "company_name": company_name,
        "report_year": report_year,
        "tables": structured,
        "page_ranges": page_ranges,
    }
