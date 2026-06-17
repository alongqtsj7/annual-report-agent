"""
============================================================
  table_parser.py — LLM 表格理解与标准化

  pdfplumber 提取的原始表格是二维文本数组，需要交给 LLM
  来理解每一行的语义：哪个科目、哪个层级、什么金额单位。

  流程：
    原始表格行 → build_llm_prompt() → DeepSeek API
    → 返回标准化 JSON → parse_with_llm() 解析入库
============================================================
"""

import json
from openai import OpenAI
import config
from utils import log, retry


def build_llm_prompt(table_rows: list[dict], statement_type: str) -> str:
    """
    构建 LLM Prompt ⭐

    将 pdfplumber 提取的原始表格行(含科目名 + 疑似金额)发给 LLM，
    让 LLM 识别：
        1. 每一行是什么科目
        2. 每个数值对应什么字段（期末余额/期初余额/本期/上期）
        3. 金额单位（元/万元/亿元），统一转为亿元
        4. 科目层级是否正确

    statement_type: balance_sheet / income_statement / cashflow
    """

    # 不同报表的字段名映射
    field_names = {
        "balance_sheet": {
            "name": "资产负债表",
            "cols": ["期末余额", "期初余额"],
            "field1": "period_end",
            "field2": "period_begin",
        },
        "income_statement": {
            "name": "利润表",
            "cols": ["本期金额", "上期金额"],
            "field1": "current_period",
            "field2": "prior_period",
        },
        "cashflow": {
            "name": "现金流量表",
            "cols": ["本期金额", "上期金额"],
            "field1": "current_period",
            "field2": "prior_period",
        },
    }

    info = field_names.get(statement_type, field_names["balance_sheet"])

    # 将行数据转为文本格式给 LLM
    lines_text = ""
    for row in table_rows:
        item = row.get("item_name", "")
        v1 = row.get("value_1", "")
        v2 = row.get("value_2", "")
        v1_str = f"{v1:,.2f}" if v1 is not None else ""
        v2_str = f"{v2:,.2f}" if v2 is not None else ""
        raw_cells = row.get("raw_cells", [])
        raw_text = " | ".join(raw_cells).replace("\n", " ")
        lines_text += f"  {item}"
        if v1_str or v2_str:
            lines_text += f" | {v1_str} | {v2_str}"
        if raw_text:
            lines_text += f"  [{raw_text}]"
        lines_text += "\n"

    prompt = f"""你是一个金融数据分析专家。以下是从上市公司年报PDF中提取的{info['name']}原始数据。

=== 你的任务 ===
1. 识别每一行的科目名称和层级（0=一级科目如"一、营业收入"，1=二级如"（1）主营业务"，2=三级）
2. 将金额统一转为「亿元」（原始可能是元/万元/亿元，请根据数值大小判断）
3. {"判断哪些是期末余额、哪些是期初余额" if statement_type == "balance_sheet" else "判断哪些是本期金额、哪些是上期金额"}
4. 小计/合计行请标记 is_subtotal = true

=== 从实习校审800+份年报总结的注意事项 ===
- 「营业总收入」=「营业收入」，取合并报表数据
- 注意金额单位！如果是"万元"级数值，要转为"亿元"（除以10000）
- 如果某科目在原始数据中无对应数值，填 null，不要编造
- 资产负债表三栏格式通常是：科目名、期末余额、期初余额
- 利润表通常是：科目名、本期金额、上期金额
- 注意检查科目层级关系是否正确

=== 原始数据 ===
{lines_text}

=== 请以 JSON 数组格式返回 ===
[
  {{
    "item_name": "一、营业收入",
    "item_level": 0,
    "{info['field1']}": 1505.83,
    "{info['field2']}": 1275.54,
    "is_subtotal": false
  }},
  ...
]

=== 必须包含的重要科目（如果年报中有）===
- 利润表必须包含：营业收入、营业成本、税金及附加、销售费用、管理费用、财务费用、净利润、归属于母公司股东的净利润
- 资产负债表必须包含：货币资金、应收账款、存货、固定资产、资产总计、负债合计、所有者权益合计
- 现金流量表必须包含：经营活动产生的现金流量净额、投资活动产生的现金流量净额、筹资活动产生的现金流量净额、现金及现金等价物净增加额、期初/期末现金余额

=== 特别注意 ===
- {"资产负债表" if statement_type == "balance_sheet" else "利润表" if statement_type == "income_statement" else "现金流量表"}的**期初/上期数据**也需要提取！如果年报中有两列数据的，第二列是期初/上期值
- 如果某科目在文本中只有一列数据（只有本期），第2列填null

只返回 JSON 数组，绝不返回其他文字。"""
    return prompt


@retry(max_attempts=2, delay=2.0)
def parse_with_llm(client: OpenAI, table_rows: list[dict],
                    statement_type: str) -> list[dict]:
    """
    调用 DeepSeek API 解析一张报表

    参数：
        client: OpenAI 客户端实例
        table_rows: extractor.py 输出的行数据
        statement_type: balance_sheet / income_statement / cashflow

    返回：
        标准化后的 JSON 数组，可直接入库
    """
    cn_name = {
        "balance_sheet": "资产负债表",
        "income_statement": "利润表",
        "cashflow": "现金流量表",
    }.get(statement_type, statement_type)

    log(f"🤖 正在解析{cn_name}...")

    prompt = build_llm_prompt(table_rows, statement_type)

    response = client.chat.completions.create(
        model=config.DEEPSEEK_MODEL,
        messages=[
            {"role": "system",
             "content": "你是金融数据提取专家。只返回JSON，绝不返回其他内容。"},
            {"role": "user", "content": prompt}
        ],
        temperature=config.LLM_TEMPERATURE,
    )

    result_text = response.choices[0].message.content.strip()

    # 清理可能出现的 markdown 代码块标记
    if result_text.startswith("```"):
        lines = result_text.split("\n")
        lines = [l for l in lines if not l.startswith("```")]
        result_text = "\n".join(lines)
        if result_text.startswith("json"):
            result_text = result_text[4:]
    result_text = result_text.strip()

    # 尝试解析 JSON
    parsed = json.loads(result_text)

    # 确保是列表
    if isinstance(parsed, dict):
        if statement_type in parsed:
            parsed = parsed[statement_type]
        else:
            # 如果只返回单条数据，包成列表
            if "item_name" in parsed:
                parsed = [parsed]
            else:
                parsed = list(parsed.values())

    if not isinstance(parsed, list):
        parsed = [parsed]

    log(f"  ✅ 解析完成: {len(parsed)} 条科目")
    return parsed


def parse_all_tables(client: OpenAI, tables: dict) -> dict:
    """
    解析三大报表，返回标准化数据

    输入：
        tables = {
            "balance_sheet": [{"item_name":..., ...}],
            "income_statement": [...],
            "cashflow": [...]
        }

    返回：
        {
            "balance_sheet": [标准化JSON, ...],
            "income_statement": [...],
            "cashflow": [...]
        }
    """
    result = {}
    for stmt_type in ["balance_sheet", "income_statement", "cashflow"]:
        rows = tables.get(stmt_type, [])
        if rows:
            try:
                result[stmt_type] = parse_with_llm(client, rows, stmt_type)
            except Exception as e:
                log(f"  ❌ {stmt_type} 解析失败: {e}", "ERROR")
                result[stmt_type] = []
        else:
            result[stmt_type] = []
    return result
