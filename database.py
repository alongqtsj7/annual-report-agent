"""
============================================================
  database.py — 数据库模块
  6张表的建表与 CRUD 操作
  MySQL 优先，连接失败自动回退 SQLite（零配置）
============================================================

用法：
    from database import Database
    db = Database()
    db.init_database()
    company_id = db.save_company("贵州茅台", "600519")
"""

import os
import config


class Database:
    """数据库操作封装，MySQL / SQLite 双模式"""

    def __init__(self):
        """初始化：先试 MySQL，失败则回退 SQLite"""
        self.conn = None
        self.cursor = None
        self.db_type = "sqlite"  # 默认

        # 先试 MySQL
        if config.DB_TYPE == "mysql":
            try:
                import mysql.connector
                # 先连接 mysql 系统库，确保目标数据库存在
                bootstrap_config = dict(config.DB_CONFIG)
                bootstrap_config["database"] = "mysql"
                self.conn = mysql.connector.connect(**bootstrap_config)
                self.cursor = self.conn.cursor()
                self.cursor.execute(
                    f"CREATE DATABASE IF NOT EXISTS `{config.DB_CONFIG['database']}` "
                    f"CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
                )
                self.cursor.execute(f"USE `{config.DB_CONFIG['database']}`")
                self.conn.commit()
                self.db_type = "mysql"
                from utils import log
                log(f"已连接 MySQL: {config.DB_CONFIG['host']}:{config.DB_CONFIG['port']}")
            except Exception as e:
                from utils import log
                log(f"MySQL 连接失败: {e}", "WARN")
                log("自动回退 SQLite...")
                self._init_sqlite()

        # SQLite 回退
        if self.conn is None:
            self._init_sqlite()

    def _init_sqlite(self):
        """初始化 SQLite 连接"""
        import sqlite3
        os.makedirs(os.path.dirname(config.SQLITE_PATH) or ".", exist_ok=True)
        self.conn = sqlite3.connect(config.SQLITE_PATH)
        self.conn.row_factory = sqlite3.Row
        self.cursor = self.conn.cursor()
        self.db_type = "sqlite"
        from utils import log
        log(f"✅ 已连接 SQLite: {config.SQLITE_PATH}")

    def _p(self, placeholder: str = "%s"):
        """返回占位符：MySQL 用 %s，SQLite 用 ?"""
        return "%s" if self.db_type == "mysql" else "?"

    # ═════════════════════════════════════════════════════════
    # 建表
    # ═════════════════════════════════════════════════════════
    def init_database(self):
        """初始化所有表（CREATE TABLE IF NOT EXISTS）"""
        from utils import log
        log("正在初始化数据库表...")

        if self.db_type == "mysql":
            self._create_tables_mysql()
        else:
            self._create_tables_sqlite()

        self.conn.commit()
        log("数据库表初始化完成（6张表）")

    def _create_tables_mysql(self):
        """MySQL 建表"""
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS companies (
                id          INT AUTO_INCREMENT PRIMARY KEY,
                name        VARCHAR(200) NOT NULL UNIQUE,
                stock_code  VARCHAR(20),
                industry    VARCHAR(100),
                created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS financial_reports (
                id              INT AUTO_INCREMENT PRIMARY KEY,
                company_id      INT NOT NULL,
                report_year     INT NOT NULL,
                report_type     VARCHAR(20) DEFAULT 'annual',
                source_file     VARCHAR(500),
                currency_unit   VARCHAR(20) DEFAULT '元',
                created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (company_id) REFERENCES companies(id)
            )
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS balance_sheet_items (
                id              INT AUTO_INCREMENT PRIMARY KEY,
                report_id       INT NOT NULL,
                item_name       VARCHAR(300) NOT NULL,
                item_level      TINYINT DEFAULT 0,
                period_end      DECIMAL(30,2) DEFAULT NULL,
                period_begin    DECIMAL(30,2) DEFAULT NULL,
                sort_order      INT DEFAULT 0,
                note            VARCHAR(500),
                FOREIGN KEY (report_id) REFERENCES financial_reports(id)
            )
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS income_statement_items (
                id              INT AUTO_INCREMENT PRIMARY KEY,
                report_id       INT NOT NULL,
                item_name       VARCHAR(300) NOT NULL,
                item_level      TINYINT DEFAULT 0,
                current_period  DECIMAL(30,2) DEFAULT NULL,
                prior_period    DECIMAL(30,2) DEFAULT NULL,
                sort_order      INT DEFAULT 0,
                note            VARCHAR(500),
                FOREIGN KEY (report_id) REFERENCES financial_reports(id)
            )
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS cashflow_items (
                id              INT AUTO_INCREMENT PRIMARY KEY,
                report_id       INT NOT NULL,
                item_name       VARCHAR(300) NOT NULL,
                item_level      TINYINT DEFAULT 0,
                current_period  DECIMAL(30,2) DEFAULT NULL,
                prior_period    DECIMAL(30,2) DEFAULT NULL,
                sort_order      INT DEFAULT 0,
                note            VARCHAR(500),
                FOREIGN KEY (report_id) REFERENCES financial_reports(id)
            )
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS validation_logs (
                id              INT AUTO_INCREMENT PRIMARY KEY,
                report_id       INT NOT NULL,
                rule_name       VARCHAR(100),
                severity        VARCHAR(20),
                message         TEXT,
                created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (report_id) REFERENCES financial_reports(id)
            )
        """)

    def _create_tables_sqlite(self):
        """SQLite 建表"""
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS companies (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                name        VARCHAR(200) NOT NULL UNIQUE,
                stock_code  VARCHAR(20),
                industry    VARCHAR(100),
                created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS financial_reports (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                company_id      INTEGER NOT NULL,
                report_year     INTEGER NOT NULL,
                report_type     VARCHAR(20) DEFAULT 'annual',
                source_file     VARCHAR(500),
                currency_unit   VARCHAR(20) DEFAULT '元',
                created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (company_id) REFERENCES companies(id)
            )
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS balance_sheet_items (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                report_id       INTEGER NOT NULL,
                item_name       VARCHAR(300) NOT NULL,
                item_level      TINYINT DEFAULT 0,
                period_end      DECIMAL(30,2) DEFAULT NULL,
                period_begin    DECIMAL(30,2) DEFAULT NULL,
                sort_order      INTEGER DEFAULT 0,
                note            VARCHAR(500),
                FOREIGN KEY (report_id) REFERENCES financial_reports(id)
            )
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS income_statement_items (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                report_id       INTEGER NOT NULL,
                item_name       VARCHAR(300) NOT NULL,
                item_level      TINYINT DEFAULT 0,
                current_period  DECIMAL(30,2) DEFAULT NULL,
                prior_period    DECIMAL(30,2) DEFAULT NULL,
                sort_order      INTEGER DEFAULT 0,
                note            VARCHAR(500),
                FOREIGN KEY (report_id) REFERENCES financial_reports(id)
            )
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS cashflow_items (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                report_id       INTEGER NOT NULL,
                item_name       VARCHAR(300) NOT NULL,
                item_level      TINYINT DEFAULT 0,
                current_period  DECIMAL(30,2) DEFAULT NULL,
                prior_period    DECIMAL(30,2) DEFAULT NULL,
                sort_order      INTEGER DEFAULT 0,
                note            VARCHAR(500),
                FOREIGN KEY (report_id) REFERENCES financial_reports(id)
            )
        """)

        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS validation_logs (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                report_id       INTEGER NOT NULL,
                rule_name       VARCHAR(100),
                severity        VARCHAR(20),
                message         TEXT,
                created_at      DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (report_id) REFERENCES financial_reports(id)
            )
        """)

    # ═════════════════════════════════════════════════════════
    # 公司相关
    # ═════════════════════════════════════════════════════════
    def save_company(self, name: str, stock_code: str = "") -> int:
        """保存公司，存在则返回已有ID"""
        p = self._p()
        # 先查是否已存在
        self.cursor.execute(
            f"SELECT id FROM companies WHERE name = {p}", (name,))
        row = self.cursor.fetchone()
        if row:
            return row[0]

        # 不存在则插入
        self.cursor.execute(
            f"INSERT INTO companies (name, stock_code) VALUES ({p}, {p})",
            (name, stock_code or None)
        )
        self.conn.commit()
        return self.cursor.lastrowid

    def get_all_companies(self) -> list[dict]:
        """获取所有公司列表"""
        self.cursor.execute("SELECT id, name, stock_code, created_at FROM companies ORDER BY name")
        rows = self.cursor.fetchall()
        if self.db_type == "sqlite":
            return [dict(r) for r in rows]
        # MySQL 返回 tuple，手动转换
        columns = ["id", "name", "stock_code", "created_at"]
        return [dict(zip(columns, r)) for r in rows]

    # ═════════════════════════════════════════════════════════
    # 报表相关
    # ═════════════════════════════════════════════════════════
    def save_report(self, company_id: int, report_year: int,
                    source_file: str = "", report_type: str = "annual") -> int:
        """保存报表元数据"""
        p = self._p()
        # 查重
        self.cursor.execute(
            f"SELECT id FROM financial_reports WHERE company_id = {p} AND report_year = {p} AND report_type = {p}",
            (company_id, report_year, report_type)
        )
        row = self.cursor.fetchone()
        if row:
            return row[0]

        self.cursor.execute(
            f"INSERT INTO financial_reports (company_id, report_year, report_type, source_file) "
            f"VALUES ({p}, {p}, {p}, {p})",
            (company_id, report_year, report_type, source_file)
        )
        self.conn.commit()
        return self.cursor.lastrowid

    # ═════════════════════════════════════════════════════════
    # 批量写入科目数据
    # ═════════════════════════════════════════════════════════
    def _clear_items(self, report_id: int, table: str):
        """删除已存在的科目数据，避免重复（幂等写入）"""
        p = self._p()
        self.cursor.execute(
            f"DELETE FROM {table} WHERE report_id = {p}", (report_id,))
        self.conn.commit()

    def _bulk_insert(self, table: str, columns: list, data: list[tuple]):
        """批量插入通用方法（先清后写，保证幂等）"""
        if not data:
            return
        placeholders = ", ".join([self._p()] * len(columns))
        col_str = ", ".join(columns)
        sql = f"INSERT INTO {table} ({col_str}) VALUES ({placeholders})"
        self.cursor.executemany(sql, data)
        self.conn.commit()

    def save_balance_sheet(self, report_id: int, items: list[dict]):
        """批量写入资产负债表科目（幂等：先清后写）"""
        self._clear_items(report_id, "balance_sheet_items")
        rows = []
        for i, item in enumerate(items):
            rows.append((
                report_id,
                item.get("item_name", ""),
                item.get("item_level", 0),
                self._to_decimal(item.get("period_end")),
                self._to_decimal(item.get("period_begin")),
                item.get("sort_order", i),
                item.get("note", ""),
            ))
        cols = ["report_id", "item_name", "item_level", "period_end",
                "period_begin", "sort_order", "note"]
        self._bulk_insert("balance_sheet_items", cols, rows)

    def save_income_statement(self, report_id: int, items: list[dict]):
        """批量写入利润表科目（幂等：先清后写）"""
        self._clear_items(report_id, "income_statement_items")
        rows = []
        for i, item in enumerate(items):
            rows.append((
                report_id,
                item.get("item_name", ""),
                item.get("item_level", 0),
                self._to_decimal(item.get("current_period")),
                self._to_decimal(item.get("prior_period")),
                item.get("sort_order", i),
                item.get("note", ""),
            ))
        cols = ["report_id", "item_name", "item_level", "current_period",
                "prior_period", "sort_order", "note"]
        self._bulk_insert("income_statement_items", cols, rows)

    def save_cashflow(self, report_id: int, items: list[dict]):
        """批量写入现金流量表科目（幂等：先清后写）"""
        self._clear_items(report_id, "cashflow_items")
        rows = []
        for i, item in enumerate(items):
            rows.append((
                report_id,
                item.get("item_name", ""),
                item.get("item_level", 0),
                self._to_decimal(item.get("current_period")),
                self._to_decimal(item.get("prior_period")),
                item.get("sort_order", i),
                item.get("note", ""),
            ))
        cols = ["report_id", "item_name", "item_level", "current_period",
                "prior_period", "sort_order", "note"]
        self._bulk_insert("cashflow_items", cols, rows)

    def save_validation_log(self, report_id: int, rule_name: str, severity: str, message: str):
        """写入校验日志"""
        p = self._p()
        self.cursor.execute(
            f"INSERT INTO validation_logs (report_id, rule_name, severity, message) VALUES ({p}, {p}, {p}, {p})",
            (report_id, rule_name, severity, message)
        )
        self.conn.commit()

    # ═════════════════════════════════════════════════════════
    # 查询
    # ═════════════════════════════════════════════════════════
    def _fetch_all_dict(self, sql: str, params: tuple = ()) -> list[dict]:
        """执行 SQL 并返回 dict 列表"""
        if self.db_type == "mysql":
            # MySQL 使用 %s 占位符，且 cursor 不返回 dict
            self.cursor.execute(sql, params)
            columns = [desc[0] for desc in self.cursor.description]
            return [dict(zip(columns, row)) for row in self.cursor.fetchall()]
        else:
            self.cursor.execute(sql, params)
            rows = self.cursor.fetchall()
            return [dict(r) for r in rows]

    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        """通用查询接口"""
        return self._fetch_all_dict(sql, params)

    def get_report_id(self, company_name: str, year: int) -> int | None:
        """根据公司名和年份获取 report_id"""
        p = self._p()
        rows = self._fetch_all_dict(
            f"SELECT r.id FROM financial_reports r "
            f"JOIN companies c ON r.company_id = c.id "
            f"WHERE c.name = {p} AND r.report_year = {p}",
            (company_name, year))
        return rows[0]["id"] if rows else None

    # ═════════════════════════════════════════════════════════
    # 辅助
    # ═════════════════════════════════════════════════════════
    @staticmethod
    def _to_decimal(value) -> float | None:
        """将各种格式转为 float，None 转 None"""
        if value is None:
            return None
        try:
            return float(value)
        except (ValueError, TypeError):
            return None

    def close(self):
        """关闭连接"""
        if self.cursor:
            self.cursor.close()
        if self.conn:
            self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
