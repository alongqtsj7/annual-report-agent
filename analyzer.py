"""
============================================================
  analyzer.py — 查询、分析与可视化

  从数据库中查询三大报表数据，进行分析和图表生成。
  支持：
    - 查询指定公司/年份的三大报表
    - 关键指标趋势分析
    - 多公司横向对比
    - 自然语言查询（调用 LLM 做语义理解）
============================================================
"""

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
import config
from utils import log, print_table


def list_companies(db) -> list[dict]:
    """列出数据库中所有公司"""
    companies = db.get_all_companies()
    if not companies:
        log("数据库中没有公司数据。请先运行：python main.py extract <年报.pdf>")
        return []

    headers = ["ID", "公司名称", "股票代码", "入库时间"]
    rows = []
    for c in companies:
        rows.append([str(c["id"]), c["name"],
                    c.get("stock_code", "") or "",
                    str(c.get("created_at", ""))[:16]])
    print_table(headers, rows)
    return companies


def query_balance_sheet(db, company_name: str, year: int) -> list[dict]:
    """查询资产负债表"""
    report_id = db.get_report_id(company_name, year)
    if not report_id:
        log(f"未找到 {company_name} {year} 年的数据", "WARN")
        return []
    rows = db.query(
        "SELECT item_name, item_level, period_end, period_begin, sort_order "
        "FROM balance_sheet_items WHERE report_id = ? ORDER BY sort_order"
        if db.db_type == "sqlite" else
        "SELECT item_name, item_level, period_end, period_begin, sort_order "
        "FROM balance_sheet_items WHERE report_id = %s ORDER BY sort_order",
        (report_id,)
    )
    return rows


def query_income_statement(db, company_name: str, year: int) -> list[dict]:
    """查询利润表"""
    report_id = db.get_report_id(company_name, year)
    if not report_id:
        return []
    rows = db.query(
        "SELECT item_name, item_level, current_period, prior_period, sort_order "
        "FROM income_statement_items WHERE report_id = ? ORDER BY sort_order"
        if db.db_type == "sqlite" else
        "SELECT item_name, item_level, current_period, prior_period, sort_order "
        "FROM income_statement_items WHERE report_id = %s ORDER BY sort_order",
        (report_id,)
    )
    return rows


def query_cashflow(db, company_name: str, year: int) -> list[dict]:
    """查询现金流量表"""
    report_id = db.get_report_id(company_name, year)
    if not report_id:
        return []
    rows = db.query(
        "SELECT item_name, item_level, current_period, prior_period, sort_order "
        "FROM cashflow_items WHERE report_id = ? ORDER BY sort_order"
        if db.db_type == "sqlite" else
        "SELECT item_name, item_level, current_period, prior_period, sort_order "
        "FROM cashflow_items WHERE report_id = %s ORDER BY sort_order",
        (report_id,)
    )
    return rows


def print_report_table(rows: list[dict], title: str):
    """在终端打印报表数据"""
    if not rows:
        log(f"{title}: 无数据")
        return

    log(f"\n📋 {title}")
    headers = ["科目名称", "本期/期末", "上期/期初"]
    table_rows = []
    for r in rows:
        val1 = f"{r.get('current_period') or r.get('period_end') or '':>12}" if r.get('current_period') or r.get('period_end') else "           -"
        val2 = f"{r.get('prior_period') or r.get('period_begin') or '':>12}" if r.get('prior_period') or r.get('period_begin') else "           -"
        prefix = "  " * (r.get("item_level", 0) or 0)
        table_rows.append([f"{prefix}{r['item_name']}", val1, val2])
    print_table(headers, table_rows)


def generate_charts(db, company_name: str, year: int, output_dir: str = "output"):
    """
    根据数据库中的数据生成可视化图表

    图表1：核心财务指标柱状图（营收、利润、资产负债）
    图表2：资产负债结构堆叠图
    """
    os.makedirs(output_dir, exist_ok=True)
    sns.set_style("whitegrid")
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    log(f"\n📊 正在生成 {company_name}（{year}）可视化图表...")

    # 查询关键指标
    is_data = query_income_statement(db, company_name, year)
    bs_data = query_balance_sheet(db, company_name, year)

    def find(items, keywords):
        for item in items:
            for kw in keywords:
                if kw in item.get("item_name", ""):
                    return item.get("current_period") or item.get("period_end")
        return None

    revenue = find(is_data, ["营业收入", "营业总收入"])
    cost = find(is_data, ["营业成本", "营业总成本"])
    profit = find(is_data, ["净利润"])
    total_assets = find(bs_data, ["资产总计", "资产总额"])
    total_liab = find(bs_data, ["负债合计", "负债总计"])
    total_equity = find(bs_data, ["所有者权益合计", "股东权益合计"])

    # ---- 图表1：核心财务指标 ----
    fig1, ax1 = plt.subplots(figsize=(10, 6))
    labels = []
    values = []
    colors = []

    if revenue is not None:
        labels.append("营业收入"); values.append(float(revenue)); colors.append("#2E86AB")
    if cost is not None:
        labels.append("营业成本"); values.append(float(cost)); colors.append("#A23B72")
    if profit is not None:
        labels.append("净利润"); values.append(float(profit)); colors.append("#F18F01")
    if total_assets is not None:
        labels.append("总资产"); values.append(float(total_assets)); colors.append("#118AB2")
    if total_liab is not None:
        labels.append("总负债"); values.append(float(total_liab)); colors.append("#D62828")

    if values:
        bars = ax1.bar(labels, values, color=colors, width=0.5, edgecolor="white")
        for bar, val in zip(bars, values):
            ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() * 1.02,
                    f"{val:.1f}亿", ha="center", fontsize=11, fontweight="bold")
        ax1.set_title(f"{company_name}（{year}）核心财务指标", fontsize=16, fontweight="bold")
        ax1.set_ylabel("金额（亿元）", fontsize=12)

    chart1 = os.path.join(output_dir, f"{company_name}_indicators.png")
    fig1.savefig(chart1, dpi=150, bbox_inches="tight")
    plt.close(fig1)
    log(f"  ✅ {chart1}")

    # ---- 图表2：资产负债结构 ----
    if total_assets is not None and total_liab is not None:
        equity = total_equity if total_equity is not None else (total_assets - total_liab)
        if equity > 0:
            fig2, ax2 = plt.subplots(figsize=(8, 6))
            ax2.bar(["资产负债结构"], [float(total_liab)], color="#D62828",
                    label=f"总负债({float(total_liab):.1f}亿)", width=0.4)
            ax2.bar(["资产负债结构"], [float(equity)],
                    bottom=[float(total_liab)], color="#2A9D8F",
                    label=f"净资产({float(equity):.1f}亿)", width=0.4)
            debt_ratio = total_liab / total_assets * 100
            ax2.text(0, total_liab / 2,
                    f"负债\n{total_liab:.1f}亿\n({debt_ratio:.1f}%)",
                    ha="center", va="center", fontsize=12, color="white", fontweight="bold")
            ax2.text(0, total_liab + equity / 2,
                    f"净资产\n{equity:.1f}亿\n({100-debt_ratio:.1f}%)",
                    ha="center", va="center", fontsize=12, color="white", fontweight="bold")
            ax2.set_title(f"{company_name}（{year}）资产负债结构", fontsize=16, fontweight="bold")
            ax2.set_ylabel("金额（亿元）", fontsize=12)
            ax2.legend(loc="upper right")

            chart2 = os.path.join(output_dir, f"{company_name}_asset_structure.png")
            fig2.savefig(chart2, dpi=150, bbox_inches="tight")
            plt.close(fig2)
            log(f"  ✅ {chart2}")


def natural_language_query(db, question: str):
    """
    自然语言查询 — 把问题传给 LLM，让 LLM 决定查什么
    （MVP 版本：LLM 仅做意图识别，后续完善为完整 SQL 生成）
    """
    from openai import OpenAI

    # 先获取数据库概览
    companies = db.get_all_companies()
    company_list = "\n".join([f"- {c['name']}" for c in companies]) if companies else "（空）"

    prompt = f"""你是年报金融数据分析助手。用户问了一个问题，你需要：
1. 从以下公司列表中识别涉及哪家公司
2. 判断用户想要什么指标（营收/利润/资产/负债等）
3. 判断是否需要查数据库

数据库中的公司：
{company_list}

用户问题：{question}

请以JSON格式返回分析结果：
{{
  "intent": "query_single|query_compare|query_trend|unknown",
  "company": "公司名或null",
  "year": 年份或null,
  "indicators": ["指标1", "指标2"],
  "sql_needed": true/false,
  "explanation": "一句话解释你要做什么"
}}

只返回JSON。"""
    client = OpenAI(api_key=config.DEEPSEEK_API_KEY, base_url=config.DEEPSEEK_BASE_URL)
    response = client.chat.completions.create(
        model=config.DEEPSEEK_MODEL,
        messages=[
            {"role": "system", "content": "你是金融数据分析助手，返回JSON。"},
            {"role": "user", "content": prompt}
        ],
        temperature=0.1,
    )
    import json
    try:
        result = json.loads(response.choices[0].message.content.strip().strip("`").strip())
        log(f"🧠 意图识别: {result.get('explanation', '')}")
        return result
    except Exception as e:
        log(f"意图识别失败: {e}", "WARN")
        return {"intent": "unknown", "explanation": "无法理解问题"}
