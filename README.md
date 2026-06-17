# 年报三大报表提取 Agent

从上市公司年报 PDF 中自动提取**资产负债表、利润表、现金流量表**的表格数据，保留科目层级结构，经 LLM 标准化后写入 MySQL 数据库，并基于实习校审 800+ 份年报的经验进行自动数据质量校验。

> 本项目将一段 2 个月的金融数据实习经验（人工校审 800+ 年报，准确率 80% → 98%）程序化为自动校验规则，是实习经历->技术能力转化的实战项目。

## 核心流程

```
PDF年报 → detect_table_pages() 关键词定位三大报表页码范围
       → pdfplumber 提取原始表格
       → merge_cross_page_tables() 跨页合并 + 去重表头
       → infer_item_levels() 推断科目层级
       → DeepSeek API 标准化理解（统一单位→亿元）
       → 8条自动校验规则验证数据质量
       → 写入 MySQL 数据库
       → 支持查询/分析/出图
```

## 技术栈

| 环节 | 工具 |
|------|------|
| PDF 处理 | pdfplumber |
| LLM 表格理解 | DeepSeek API（OpenAI 兼容格式） |
| 数据库 | MySQL 8.0（自动回退 SQLite） |
| 数据分析 | Pandas |
| 可视化 | Matplotlib + Seaborn |
| 架构 | Agent 命令调度模式 |

## 项目结构

```
annual-report-agent/
├── main.py           Agent 入口（命令解析 + 流程调度）
├── config.py         全局配置
├── extractor.py      PDF 表格提取引擎（核心 ⭐）
├── table_parser.py   LLM 表格理解与标准化
├── database.py       MySQL + SQLite 双模式
├── validator.py      数据校验（实习经验核心 ⭐⭐）
├── analyzer.py       查询 + 分析 + 可视化
├── utils.py          工具函数（日志、重试等）
├── requirements.txt
└── README.md
```

## 安装

```bash
# 1. 克隆仓库
git clone https://github.com/yourname/annual-report-agent.git
cd annual-report-agent

# 2. 安装依赖
pip install -r requirements.txt

# 3. 配置 config.py
#    - 填入 DeepSeek API Key
#    - 修改 MySQL 连接信息（或保持默认，会自动回退 SQLite）
```

## 使用

### 提取三大报表

```bash
python main.py extract ../2025年报.pdf
```

流程：
1. 关键词定位 → 找到三大报表在 PDF 中的页码范围
2. 表格提取 → pdfplumber 提取原始表格行
3. LLM 解析 → DeepSeek 理解科目语义、统一金额单位
4. 自动校验 → 8 条规则检测提取质量
5. 入库保存 → 写入 MySQL 数据库

### 查询数据

```bash
# 列出所有已入库公司
python main.py list

# 自然语言查询（LLM 意图识别）
python main.py query "贵州茅台2025年营业收入和净利润"

# 直接分析并出图
python main.py analyze "贵州茅台酒股份有限公司" --year 2025
```

## 数据库表设计（6 张表）

| 表名 | 说明 |
|------|------|
| companies | 公司元数据 |
| financial_reports | 报表元数据 |
| balance_sheet_items | 资产负债表科目 |
| income_statement_items | 利润表科目 |
| cashflow_items | 现金流量表科目 |
| validation_logs | 校验日志 |

## 数据校验规则（实习经验转化）

每条规则都来自校审 800+ 份年报时发现的 AI 提取常见错误模式：

| 规则 | 说明 | 来源经验 |
|------|------|----------|
| 资产负债表恒等式 | 资产 = 负债 + 所有者权益 | 会计第一恒等式 |
| 利润表逻辑链 | 营收 - 成本 - 费用 ≈ 利润 | LLM 混淆"营业成本"和"营业总成本" |
| 现金流量表平衡 | 期末 = 期初 + 净增加 | 汇率影响符号经常搞反 |
| 分项合计校验 | 流动资产合计 = 各项之和 | LLM 常漏掉小科目 |
| 财务比率合理性 | 毛利率、净利率在合理范围 | 营收增长 1000% 必是提取错误 |
| 关键科目缺失 | 每张表必须有核心科目 | 提取不完整即时警告 |
| 资产非负 | 固定资产不应为负数 | 括号负数常被误读为正数 |
| 金额单位校验 | 数值在合理量级范围内 | 万元/亿元单位搞混差 10000 倍 |

## 解决的实际问题

- **跨页表格合并**：年报大表跨 2-3 页，自动合并续表
- **重复表头去重**：每页顶部重打的表头自动去除
- **科目层级推断**：从"一、""（一）""1、"等前缀推断科目层级
- **附注列跳过**：识别并跳过中间的"附注"编号列
- **假阳性页面过滤**：检测并排除目录页中的关键词干扰
- **金额单位统一**：LLM 自动将元/万元统一为亿元
- **Windows GBK 兼容**：终端 emoji 自动替换为 ASCII 文本
