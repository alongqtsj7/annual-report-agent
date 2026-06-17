"""
============================================================
  validator.py — 数据校验模块（实习经验核心体现 ⭐⭐）

  每一条校验规则都来自你实习中校审 800+ 份年报的经验。
  这些规则的作用相当于把"人工校审"变成了"自动检测"，
  是简历上最亮眼的部分。

  共 8 条校验规则，每条都有中文注释说明来源。
============================================================

校审流程：
    LLM提取结果 → validate_all() → 每一条规则逐一检测
    → 收集 errors / warnings → 写入 validation_logs 表

与实习的关联：
    实习中你发现 AI 提取的数据有很多常见错误模式（如金额单位搞错、
    分项加总不等于合计、漏掉小科目等），这些规则就是你当时
    人工校审时判断逻辑的程序化版本。
"""

from utils import log


def validate_all(data: dict) -> tuple[list[dict], list[dict]]:
    """
    运行所有校验规则，返回 (errors, warnings)

    每个校验项：
        {"rule": "xxx", "severity": "error|warning", "message": "xxx"}
    """
    errors = []
    warnings = []

    log("\n🔍" + "=" * 40)
    log("开始数据校验（基于实习校审800+份年报经验）")
    log("=" * 40)

    tables = data.get("tables", {})
    company = data.get("company_name", "未知")

    # 运行各条规则
    for rule_func in [_rule_balance_formula, _rule_income_logic,
                      _rule_cashflow_balance, _rule_subtotal_check,
                      _rule_plausibility_range, _rule_missing_items,
                      _rule_non_negative_assets, _rule_unit_check]:
        try:
            rule_name = rule_func.__name__.replace("_rule_", "")
            result = rule_func(tables)
            for item in result:
                item["rule"] = rule_name
                if item["severity"] == "error":
                    errors.append(item)
                else:
                    warnings.append(item)
        except Exception as e:
            log(f"  规则 {rule_func.__name__} 执行异常: {e}", "WARN")

    # 汇总
    log(f"\n📋 校验完成: {len(errors)} 个错误, {len(warnings)} 个警告")
    for e in errors:
        log(f"  ❌ [{e['rule']}] {e['message']}", "ERROR")
    for w in warnings:
        log(f"  ⚠️  [{w['rule']}] {w['message']}", "WARN")
    if not errors and not warnings:
        log("  🎉 全部校验通过！")

    return errors, warnings


def _rule_balance_formula(tables: dict) -> list[dict]:
    """
    [规则1] 资产负债表恒等式校验 ⭐
    来源：会计第一恒等式，也是最基础的校验

    原理：总资产 = 总负债 + 所有者权益
    实习中发现的问题：
        LLM 有时会把"资产总计"和"负债和所有者权益总计"提取为两个不同的值，
        但如果其中一方有合并单元格问题，两边可能不一致。
        你在校审时每次都会加总验证。

    策略：
        找到"资产总计"、"负债合计"、"所有者权益合计"行，
        验证 资产总计 - 负债合计 ≈ 所有者权益合计
        偏差 > 5% 报错
    """
    errors = []
    bs_items = tables.get("balance_sheet", [])
    if not bs_items:
        return errors

    # 查找关键项
    total_assets = _find_item(bs_items, ["资产总计", "资产总额"])
    total_liab = _find_item(bs_items, ["负债合计", "负债总计"])
    total_equity = _find_item(bs_items, ["所有者权益合计", "股东权益合计", "权益合计"])

    if total_assets is not None and total_liab is not None:
        calculated_equity = total_assets - total_liab
        if total_equity is not None and total_equity > 0:
            diff_pct = abs(calculated_equity - total_equity) / total_equity * 100
            if diff_pct > 5:
                errors.append({
                    "severity": "error",
                    "message": (f"资产负债表不平: 资产总计({total_assets:.2f}) - "
                                f"负债合计({total_liab:.2f}) = 权益{calculated_equity:.2f}, "
                                f"但权益合计为{total_equity:.2f}, 差异{diff_pct:.1f}%")
                })

    return errors


def _rule_income_logic(tables: dict) -> list[dict]:
    """
    [规则2] 利润表逻辑链校验 ⭐
    来源：营收 - 成本 - 费用 ≈ 净利润

    实习中发现的问题：
        LLM 经常混淆"营业成本"和"营业总成本"。
        实际上：营业总成本 = 营业成本 + 税金及附加 + 销售费用 + 管理费用 + 财务费用
        你在校审时发现很多条目的数值被 LLM 张冠李戴了。

    策略：
        找到"营业收入"、"营业成本"、"净利润"
        ✅ 营业收入 > 营业成本（否则企业亏损，特殊情况下也需标注）
        ✅ 净利润 <= 营业收入（利润率不超过100%）
    """
    warnings = []
    is_items = tables.get("income_statement", [])
    if not is_items:
        return warnings

    revenue = _find_item(is_items, ["营业收入", "营业总收入", "营业总收入"])
    cost = _find_item(is_items, ["营业成本", "营业总成本"])
    profit = _find_item(is_items, ["净利润", "归属于母公司股东的净利润"])

    if revenue is not None and profit is not None and revenue > 0:
        if profit > revenue:
            warnings.append({
                "severity": "error",
                "message": f"净利润({profit:.2f}) > 营业收入({revenue:.2f})，逻辑异常"
            })
        elif abs(profit) > revenue * 0.9:
            warnings.append({
                "severity": "warning",
                "message": f"净利率异常高: {profit / revenue * 100:.1f}%，请核实"
            })

    if revenue is not None and cost is not None and revenue > 0 and cost > 0:
        if cost > revenue:
            warnings.append({
                "severity": "warning",
                "message": f"营业成本({cost:.2f}) > 营业收入({revenue:.2f})，毛利率为负"
            })

    return warnings


def _rule_cashflow_balance(tables: dict) -> list[dict]:
    """
    [规则3] 现金流量表平衡校验
    来源：现金流量表的核心恒等式

    原理：期末现金 = 期初现金 + 现金净增加额
    实习中发现的问题：
        LLM 可能会把"汇率变动对现金的影响"的符号弄反，
        导致算出来的净增加额对不上。

    策略：
        如果能找到"现金及现金等价物期末余额"、"期初余额"、"净增加额"，
        验证期末 ≈ 期初 + 净增加额
    """
    errors = []
    cf_items = tables.get("cashflow", [])
    if not cf_items:
        return errors

    end_cash = _find_item(cf_items, ["现金及现金等价物期末余额", "期末现金及现金等价物余额",
                                       "现金的期末余额"])
    begin_cash = _find_item(cf_items, ["现金及现金等价物期初余额", "期初现金及现金等价物余额",
                                         "现金的期初余额"])
    net_cash = _find_item(cf_items, ["现金及现金等价物净增加额", "现金净增加额",
                                       "现金流量净额"])

    if all(v is not None for v in [end_cash, begin_cash, net_cash]):
        computed = begin_cash + net_cash
        diff_pct = abs(computed - end_cash) / end_cash * 100 if end_cash else 999
        if diff_pct > 5:
            errors.append({
                "severity": "error",
                "message": (f"现金流量表不平: 期初({begin_cash:.2f}) + "
                            f"净增加({net_cash:.2f}) = {computed:.2f}, "
                            f"但期末为{end_cash:.2f}, 差异{diff_pct:.1f}%")
            })

    return errors


def _rule_subtotal_check(tables: dict) -> list[dict]:
    """
    [规则4] 分项合计校验 ⭐
    来源：你实习中最常见的错误类型

    实习中发现的问题：
        AI 提取的时候经常漏掉"其他流动资产"、"开发支出"等小科目，
        导致"流动资产合计"下面的各分项加总 ≠ 合计行。
        你校审时每次都要重新加总一遍。

    策略：
        对于有"XXX合计"或"XXX总计"的行，把前面 level 相同的分项相加，
        验证分项和 ≈ 合计行
    """
    warnings = []
    for stmt_type, items in tables.items():
        if not items:
            continue
        total_idx = None
        subtotal_sum = 0
        base_level = 1  # 默认从二级科目开始

        for i, item in enumerate(items):
            name = item.get("item_name", "")
            if any(kw in name for kw in ["合计", "总计"]):
                # 找到合计行，把前面的同层科目加起来
                if total_idx is not None and subtotal_sum > 0:
                    total_val = _get_value(item)
                    if total_val is not None and total_val > 0:
                        diff = abs(subtotal_sum - total_val)
                        if diff / total_val > 0.1:
                            warnings.append({
                                "severity": "warning",
                                "message": f"{stmt_type}: {name} = {total_val:.2f}, "
                                           f"但前面分项之和 = {subtotal_sum:.2f}, "
                                           f"差异{diff / total_val * 100:.1f}%"
                            })
                total_idx = i
                subtotal_sum = 0
                continue

            # 如果还没遇到合计行，先不处理
            if total_idx is not None:
                val = _get_value(item)
                if val is not None and val > 0:
                    level = item.get("item_level", 1)
                    if level >= base_level:
                        subtotal_sum += val

    return warnings


def _rule_plausibility_range(tables: dict) -> list[dict]:
    """
    [规则5] 财务指标合理性校验 ⭐
    来源：你在校审时积累的"数值直觉"

    实习中发现的问题：
        有些 AI 提取的数值明显不合逻辑（如资产负债率 500%、营收增长 1000 倍），
        你一眼就能看出来是提取错误，但因为涉及校验所以还要翻原始年报核对。
        现在用自动规则替代这部分直觉。

    策略：
        - 资产负债率在 0-100% 之间
        - 毛利率在 0-100% 之间
        - 营收增长率不应超过 500%（除非特殊情况）
    """
    warnings = []
    is_items = tables.get("income_statement", [])
    bs_items = tables.get("balance_sheet", [])

    # 检查资产负债率
    total_assets = _find_item(bs_items, ["资产总计", "资产总额"])
    total_liab = _find_item(bs_items, ["负债合计", "负债总计"])
    if total_assets is not None and total_liab is not None and total_assets > 0:
        ratio = total_liab / total_assets * 100
        if ratio < 0 or ratio > 100:
            warnings.append({
                "severity": "error",
                "message": f"资产负债率异常: {ratio:.1f}%，应在0-100%之间"
            })
        elif ratio > 95:
            warnings.append({
                "severity": "warning",
                "message": f"资产负债率极高: {ratio:.1f}%，请核实"
            })

    # 检查毛利率范围
    revenue = _find_item(is_items, ["营业收入", "营业总收入"])
    cost = _find_item(is_items, ["营业成本", "营业总成本"])
    if revenue is not None and cost is not None and revenue > 0:
        margin = (revenue - cost) / revenue * 100
        if margin < 0:
            warnings.append({
                "severity": "warning",
                "message": f"毛利率为负: {margin:.1f}%"
            })

    return warnings


def _rule_missing_items(tables: dict) -> list[dict]:
    """
    [规则6] 关键科目缺失检测
    来源：三大报表各有必须存在的科目

    实习中发现的问题：
        LLM 可能只提取了部分科目（尤其当某些科目在PDF中位置不显眼时），
        导致表格不完整。你校审时一眼就能看出缺了什么。

    策略：
        检查每张报表的关键科目是否存在
    """
    warnings = []

    # 资产负债表必须项
    bs_must = ["货币资金", "应收账款", "存货", "固定资产",
               "资产总计", "负债合计"]
    bs_existing = [item.get("item_name", "")
                   for item in tables.get("balance_sheet", [])]
    missing_bs = [m for m in bs_must
                  if not any(m in name for name in bs_existing)]
    if len(missing_bs) >= 3:
        warnings.append({
            "severity": "warning",
            "message": f"资产负债表缺失多项科目: {', '.join(missing_bs[:5])}..."
        })

    # 利润表必须项（子串匹配：LLM可能返回"一、营业总收入"而非"营业收入"）
    is_must = ["营业收入", "营业成本", "净利润"]
    is_existing = [item.get("item_name", "")
                   for item in tables.get("income_statement", [])]
    missing_is = [m for m in is_must
                  if not any(m in name for name in is_existing)]
    if missing_is:
        warnings.append({
            "severity": "error" if "营业收入" in missing_is else "warning",
            "message": f"利润表缺失关键科目: {', '.join(missing_is)}"
        })

    return warnings


def _rule_non_negative_assets(tables: dict) -> list[dict]:
    """
    [规则7] 资产类科目不应为负数 ⭐
    来源：你在校审中最常见的低级错误

    实习中发现的问题：
        AI 有时候会把括号里的负数（表示减少项）误认为是正数，
        导致固定资产、无形资产等出现负数。你校审时看到负数
        会立刻警觉去翻原始年报。

    策略：
        检查资产负债表中的资产类科目（固定资产、无形资产、在建工程等），
        期末余额不应为负数
    """
    warnings = []
    non_negative_items = ["固定资产", "无形资产", "在建工程", "货币资金",
                           "应收账款", "存货", "长期股权投资"]

    for item in tables.get("balance_sheet", []):
        name = item.get("item_name", "")
        for keyword in non_negative_items:
            if keyword in name:
                val = item.get("period_end")
                if val is not None and val < 0:
                    warnings.append({
                        "severity": "error",
                        "message": f"{name}为负数({val:.2f})，不合会计逻辑"
                    })
                break

    return warnings


def _rule_unit_check(tables: dict) -> list[dict]:
    """
    [规则8] 金额单位校验
    来源：你是如何判断金额是元还是亿元的

    实习中发现的问题：
        单位混乱是 AI 提取中最常见的错误之一。
        年报中部分表格用"元"，部分用"万元"甚至"亿元"。
        AI 有时候会把"万元"的数据当"元"来写，导致数值差 10000 倍。
        你校审时靠的就是"这家公司大概的规模感"来判断。

    规则：
        上市公司营收通常在 1 亿~1 万亿之间。
        如果提取出的营业收入 < 0.01 亿（即 100 万），可能是单位错误
        如果 > 100 万亿，也可能是单位错误
    """
    warnings = []

    for item in tables.get("income_statement", []):
        name = item.get("item_name", "")
        if "营收" in name or "营业" in name:
            val = item.get("current_period")
            if val is not None and val > 0:
                if val < 0.01:
                    warnings.append({
                        "severity": "warning",
                        "message": f"{name} = {val:.4f}亿元，数值异常偏小，请检查金额单位"
                    })
                elif val > 100000:
                    warnings.append({
                        "severity": "warning",
                        "message": f"{name} = {val:.2f}亿元，数值异常偏大，请检查金额单位"
                    })

    return warnings


# ═════════════════════════════════════════════════════════
# 辅助函数
# ═════════════════════════════════════════════════════════

def _find_item(items: list[dict], keywords: list[str]) -> float | None:
    """
    在科目列表中，查找匹配关键词的第一个科目的数值
    资产负债表返回 period_end，利润表和现金流量表返回 current_period
    """
    for item in items:
        name = item.get("item_name", "")
        for kw in keywords:
            if kw in name:
                # 优先取 current_period，再取 period_end
                val = item.get("current_period") or item.get("period_end")
                return float(val) if val is not None else None
    return None


def _get_value(item: dict) -> float | None:
    """获取一个科目的主数值"""
    for field in ["current_period", "period_end", "value_1"]:
        val = item.get(field)
        if val is not None:
            return float(val)
    return None
