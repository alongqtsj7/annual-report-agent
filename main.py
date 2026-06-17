"""
============================================================
  main.py -- Agent 调度入口

  Agent 根据用户的命令自动决策：
    - extract       提取三大报表表格并入库
    - query         自然语言查询
    - analyze       分析并可视化
    - list          列出已入库公司
    - init-db       初始化数据库
    - export-csv    导出JSON为CSV

用法：
    python main.py extract <年报PDF路径>
    python main.py list
    python main.py query "贵州茅台2024年营业收入"
    python main.py analyze "贵州茅台" --year 2024
    python main.py init-db
    python main.py export-csv output/xxx.json
============================================================
"""

import sys
import os
import argparse
import json
import pandas as pd
from openai import OpenAI

import config
from utils import log
from database import Database


def cmd_extract(args):
    """提取命令 -- 核心流程"""
    pdf_path = args.pdf
    if not os.path.exists(pdf_path):
        log(f"[X] 文件不存在: {pdf_path}", "ERROR")
        return

    log(f"\n{'='*55}")
    log("[AI] 年报三大报表表格提取 Agent 启动")
    log(f"文件: {pdf_path}")
    log(f"{'='*55}")

    from extractor import extract_all_tables
    data = extract_all_tables(pdf_path)

    has_data = any(v for v in data["tables"].values())
    if not has_data:
        log("[X] 未从PDF中提取到任何表格数据", "ERROR")
        return

    from table_parser import parse_all_tables
    client = OpenAI(api_key=config.DEEPSEEK_API_KEY,
                    base_url=config.DEEPSEEK_BASE_URL)

    log(f"\n{'='*55}")
    log("[AI] Agent: 正在调用 DeepSeek 解析表格...")
    log(f"{'='*55}")
    parsed_data = parse_all_tables(client, data["tables"])

    data["tables"] = parsed_data

    from validator import validate_all
    errors, warnings = validate_all(data)

    db = Database()
    db.init_database()

    log(f"\n{'='*55}")
    log("[PAK] Agent: 正在写入数据库...")
    log(f"{'='*55}")

    company_id = db.save_company(data["company_name"])
    report_id = db.save_report(
        company_id,
        data["report_year"] or 2024,
        pdf_path,
    )

    for stmt_type in ["balance_sheet", "income_statement", "cashflow"]:
        items = parsed_data.get(stmt_type, [])
        if items:
            if stmt_type == "balance_sheet":
                db.save_balance_sheet(report_id, items)
            elif stmt_type == "income_statement":
                db.save_income_statement(report_id, items)
            elif stmt_type == "cashflow":
                db.save_cashflow(report_id, items)
            log(f"  [OK] {stmt_type}: {len(items)} 条写入数据库")

    if errors or warnings:
        for item in errors + warnings:
            db.save_validation_log(
                report_id,
                item.get("rule", "unknown"),
                item.get("severity", "warning"),
                item.get("message", "")
            )

    os.makedirs("output", exist_ok=True)
    json_path = f"output/{data['company_name']}_{data['report_year'] or 'unknown'}.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(parsed_data, f, ensure_ascii=False, indent=2)
    log(f"  [OK] 原始JSON已保存: {json_path}")

    log(f"\n{'='*55}")
    log("[LST] 提取报告")
    log(f"{'='*55}")
    log(f"公司: {data['company_name']}")
    log(f"年度: {data['report_year'] or '未知'}")
    for stmt_type, cn_name in [("balance_sheet", "资产负债表"),
                                 ("income_statement", "利润表"),
                                 ("cashflow", "现金流量表")]:
        items = parsed_data.get(stmt_type, [])
        log(f"  {cn_name}: {len(items)} 条科目")
    log(f"校验结果: {len(errors)} 个错误, {len(warnings)} 个警告")
    log(f"\n{'='*55}")
    log("[OK] Agent 任务完成！")
    log(f"后续可运行:")
    log(f"  python main.py list")
    log(f"  python main.py query \"{data['company_name']}的营收和利润\"")
    log(f"  python main.py analyze \"{data['company_name']}\" --year {data['report_year'] or '2024'}")
    log(f"{'='*55}")

    db.close()


def cmd_query(args):
    """查询命令"""
    question = args.question
    log(f"[BRAIN] Agent: 正在理解问题...\n  问题: {question}")

    db = Database()

    from analyzer import natural_language_query, query_balance_sheet, \
        query_income_statement, print_report_table

    intent = natural_language_query(db, question)

    if intent.get("intent") == "unknown":
        log("[X] 无法理解问题意图", "ERROR")
        db.close()
        return

    company = intent.get("company")
    year = intent.get("year") or 2024

    if company:
        log(f"  识别到公司: {company}, 年度: {year}")

        bs = query_balance_sheet(db, company, year)
        is_ = query_income_statement(db, company, year)

        if bs:
            print_report_table(bs, f"[LST] {company} {year}年 资产负债表")
        if is_:
            print_report_table(is_, f"[LST] {company} {year}年 利润表")

        if not bs and not is_:
            log(f"[WARN] 数据库中没有 {company} {year}年的数据", "WARN")
            log("请先运行: python main.py extract <年报.pdf>")

    db.close()


def cmd_analyze(args):
    """分析命令"""
    company = args.company
    year = args.year or 2024

    log(f"[CHT] Agent: 正在分析 {company}（{year}）...")

    db = Database()
    from analyzer import (query_balance_sheet, query_income_statement,
                          print_report_table, generate_charts)

    bs = query_balance_sheet(db, company, year)
    is_ = query_income_statement(db, company, year)

    if bs:
        print_report_table(bs, f"[LST] {company} {year}年 资产负债表")
    if is_:
        print_report_table(is_, f"[LST] {company} {year}年 利润表")

    if not bs and not is_:
        log(f"[X] 数据库中没有 {company} {year}年的数据", "ERROR")
        log("请先运行: python main.py extract <年报.pdf>")
        db.close()
        return

    generate_charts(db, company, year)

    log(f"\n[OK] 分析完成！图表已保存到 output/ 目录")
    db.close()


def cmd_list(args):
    """列出公司"""
    log("[LST] 正在查询数据库...")
    db = Database()
    from analyzer import list_companies
    list_companies(db)
    db.close()


def cmd_init_db(args):
    """初始化数据库"""
    log("[DB] Agent: 正在初始化数据库...")
    db = Database()
    db.init_database()
    log("[OK] 数据库初始化完成")
    db.close()


def cmd_export_csv(args):
    """将提取结果的 JSON 文件导出为 CSV"""
    json_path = args.json
    if not os.path.exists(json_path):
        log(f"[X] 文件不存在: {json_path}", "ERROR")
        return

    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    out_dir = os.path.dirname(json_path) or "."
    basename = os.path.splitext(os.path.basename(json_path))[0]

    statements = {
        "balance_sheet": ("资产负债表", ["item_name", "item_level", "period_end", "period_begin"]),
        "income_statement": ("利润表", ["item_name", "item_level", "current_period", "prior_period"]),
        "cashflow": ("现金流量表", ["item_name", "item_level", "current_period", "prior_period"]),
    }

    for key, (cn_name, columns) in statements.items():
        items = data.get(key, [])
        if not items:
            log(f"  {cn_name}: 无数据，跳过", "WARN")
            continue

        df = pd.DataFrame(items)
        out_cols = [c for c in columns if c in df.columns]
        df = df[out_cols]

        csv_path = os.path.join(out_dir, f"{basename}_{cn_name}.csv")
        df.to_csv(csv_path, index=False, encoding="utf-8-sig")
        log(f"  [OK] {cn_name}: {len(df)} 条 -> {csv_path}")

    log(f"导出完成，文件在 {out_dir}/ 目录")


def main():
    parser = argparse.ArgumentParser(
        description="[AI] 年报三大报表表格提取 Agent",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用示例:
  python main.py init-db                         初始化数据库
  python main.py extract 茅台2024年报.pdf         提取三大报表
  python main.py list                             查看已入库公司
  python main.py query "贵州茅台2024年营收"        查询
  python main.py analyze "贵州茅台" --year 2024   分析并出图
  python main.py export-csv output/xxx.json       导出CSV
        """
    )
    subparsers = parser.add_subparsers(dest="command", help="Agent 命令")

    p_extract = subparsers.add_parser("extract", help="提取年报三大报表表格并入库")
    p_extract.add_argument("pdf", help="年报PDF文件路径")

    p_query = subparsers.add_parser("query", help="自然语言查询")
    p_query.add_argument("question", help="查询内容")

    p_analyze = subparsers.add_parser("analyze", help="分析数据并生成图表")
    p_analyze.add_argument("company", help="公司名称")
    p_analyze.add_argument("--year", type=int, default=2024, help="报告年度")

    subparsers.add_parser("list", help="列出已入库的公司")

    subparsers.add_parser("init-db", help="初始化数据库")

    p_csv = subparsers.add_parser("export-csv", help="将提取结果的JSON导出为CSV")
    p_csv.add_argument("json", help="JSON文件路径（如 output/xxx.json）")

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        return

    command_map = {
        "extract": cmd_extract,
        "query": cmd_query,
        "analyze": cmd_analyze,
        "list": cmd_list,
        "init-db": cmd_init_db,
        "export-csv": cmd_export_csv,
    }

    handler = command_map.get(args.command)
    if handler:
        handler(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
