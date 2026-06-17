"""
============================================================
  config.example.py — 配置模板
  复制为 config.py 并填入你的 API Key
============================================================
"""

# DeepSeek API 配置
DEEPSEEK_API_KEY = "sk-你的API密钥"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_MODEL = "deepseek-chat"

# 数据库配置（MySQL / SQLite）
DB_TYPE = "mysql"  # "mysql" | "sqlite"
DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "root",
    "password": "你的密码",
    "database": "annual_report"
}
SQLITE_PATH = "data/annual_report.db"

# PDF 提取配置
MAX_PAGES = 300
TABLE_KEYWORDS = {
    "balance_sheet": ["资产负债表", "资产", "负债", "流动负债", "所有者权益"],
    "income_statement": ["利润表", "营业收入", "营业成本", "净利润", "每股收益"],
    "cashflow": ["现金流量表", "经营活动", "投资活动", "筹资活动", "现金及现金等价物"],
}
STATEMENT_TYPES = {
    "balance_sheet": "资产负债表",
    "income_statement": "利润表",
    "cashflow": "现金流量表",
}

# 校验规则
VALIDATION_RULES = {
    "balance_check": True,
    "subtotal_check": True,
    "income_logic_check": True,
    "ratio_check": True,
    "missing_item_check": True,
    "non_negative_check": True,
    "cashflow_check": True,
}

# LLM 参数
LLM_TEMPERATURE = 0.1
LLM_MAX_RETRIES = 2
LOG_LEVEL = "INFO"
