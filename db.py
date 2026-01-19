from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Optional, Tuple
import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine


@dataclass
class DBConfig:
    dialect: str
    host: str
    port: int
    name: str
    user: str
    password: str


def make_db_url(cfg: DBConfig) -> str:
    return f"{cfg.dialect}://{cfg.user}:{cfg.password}@{cfg.host}:{cfg.port}/{cfg.name}"


def get_engine(cfg: DBConfig) -> Engine:
    # pool_pre_ping: 끊긴 커넥션 자동 체크
    return create_engine(make_db_url(cfg), pool_pre_ping=True)


def run_query(engine: Engine, sql: str) -> pd.DataFrame:
    with engine.connect() as conn:
        df = pd.read_sql_query(text(sql), conn)
    return df


def explain_query(engine: Engine, sql: str) -> pd.DataFrame:
    """
    MySQL 기준 EXPLAIN. (다른 DB는 이 함수만 교체하면 됨)
    """
    explain_sql = f"EXPLAIN {sql}"
    return run_query(engine, explain_sql)
