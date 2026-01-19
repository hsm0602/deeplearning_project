from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List
from sqlalchemy.engine import Engine
from sqlalchemy import text


@dataclass
class ColumnInfo:
    name: str
    type: str
    nullable: bool
    comment: str


@dataclass
class ForeignKeyInfo:
    column: str
    ref_table: str
    ref_column: str


@dataclass
class TableInfo:
    name: str
    comment: str
    columns: List[ColumnInfo]
    pks: List[str]
    fks: List[ForeignKeyInfo]


def load_schema(engine: Engine, schema: str) -> Dict[str, TableInfo]:
    tables: Dict[str, TableInfo] = {}

    with engine.connect() as conn:
        table_rows = conn.execute(text("""
            SELECT
              table_name   AS table_name,
              table_comment AS table_comment
            FROM information_schema.tables
            WHERE table_schema = :schema
              AND table_type = 'BASE TABLE'
        """), {"schema": schema}).mappings().all()

        for r in table_rows:
            tname = r["table_name"]
            tables[tname] = TableInfo(
                name=tname,
                comment=r.get("table_comment") or "",
                columns=[],
                pks=[],
                fks=[]
            )

        # columns
        col_rows = conn.execute(text("""
            SELECT
              table_name      AS table_name,
              column_name     AS column_name,
              column_type     AS column_type,
              is_nullable     AS is_nullable,
              column_comment  AS column_comment
            FROM information_schema.columns
            WHERE table_schema = :schema
            ORDER BY table_name, ordinal_position
        """), {"schema": schema}).mappings().all()

        for r in col_rows:
            tname = r["table_name"]
            if tname not in tables:
                # view 등 예외 케이스 방어
                tables[tname] = TableInfo(name=tname, comment="", columns=[], pks=[], fks=[])

            tables[tname].columns.append(
                ColumnInfo(
                    name=r["column_name"],
                    type=r["column_type"],
                    nullable=(r["is_nullable"] == "YES"),
                    comment=r.get("column_comment") or ""
                )
            )

        # primary keys
        pk_rows = conn.execute(text("""
            SELECT
              table_name  AS table_name,
              column_name AS column_name
            FROM information_schema.key_column_usage
            WHERE table_schema = :schema
              AND constraint_name = 'PRIMARY'
        """), {"schema": schema}).mappings().all()

        for r in pk_rows:
            tname = r["table_name"]
            if tname in tables:
                tables[tname].pks.append(r["column_name"])

        # foreign keys
        fk_rows = conn.execute(text("""
            SELECT
              table_name             AS table_name,
              column_name            AS column_name,
              referenced_table_name  AS ref_table,
              referenced_column_name AS ref_column
            FROM information_schema.key_column_usage
            WHERE table_schema = :schema
              AND referenced_table_name IS NOT NULL
        """), {"schema": schema}).mappings().all()

        for r in fk_rows:
            tname = r["table_name"]
            if tname in tables:
                tables[tname].fks.append(
                    ForeignKeyInfo(
                        column=r["column_name"],
                        ref_table=r["ref_table"],
                        ref_column=r["ref_column"],
                    )
                )

    return tables


def schema_to_compact_text(schema: Dict[str, TableInfo], table_names: List[str]) -> str:
    lines: List[str] = []

    for name in table_names:
        t = schema.get(name)
        if not t:
            continue

        lines.append(f"TABLE {t.name} -- {t.comment}")

        for c in t.columns:
            lines.append(
                f"  - {c.name} ({c.type}, {'NULL' if c.nullable else 'NOT NULL'}) -- {c.comment}"
            )

        if t.pks:
            lines.append(f"  PK: {', '.join(t.pks)}")

        for fk in t.fks:
            lines.append(f"  FK: {t.name}.{fk.column} -> {fk.ref_table}.{fk.ref_column}")

        lines.append("")

    return "\n".join(lines).strip()


def find_candidate_tables(schema_map: Dict[str, TableInfo], query_text: str, top_k: int = 8) -> List[str]:
    """
    메타데이터를 '읽기' 위한 함수가 아니라,
    LLM에 넣을 스키마 컨텍스트를 '줄이기' 위한 후보 테이블 선택기.
    """
    q = (query_text or "").lower()
    scores: List[tuple[str, int]] = []

    for tname, ti in schema_map.items():
        score = 0
        t_lower = tname.lower()

        if t_lower in q:
            score += 5

        # 테이블 코멘트 반영
        if ti.comment and any(w in (ti.comment or "").lower() for w in q.split()):
            score += 2

        for c in ti.columns:
            cname = c.name.lower()
            if cname in q:
                score += 2
            if c.comment and any(w in (c.comment or "").lower() for w in q.split()):
                score += 1

            if any(k in q for k in ["매출", "revenue", "sales"]) and cname in ["total_amount", "amount", "price", "unit_price"]:
                score += 2
            if any(k in q for k in ["주문", "order"]) and ("order" in t_lower or "order" in cname):
                score += 2
            if any(k in q for k in ["환불", "refund"]) and ("refund" in t_lower or "refund" in cname):
                score += 2
            if any(k in q for k in ["배송", "delivery", "shipment"]) and ("ship" in t_lower or "deliver" in t_lower):
                score += 2
            if any(k in q for k in ["고객", "user", "customer"]) and ("customer" in t_lower or "user" in t_lower):
                score += 2
            if any(k in q for k in ["상품", "product", "카테고리", "category"]) and (
                "product" in t_lower or "category" in t_lower or "product" in cname or "category" in cname
            ):
                score += 2

        if score > 0:
            scores.append((tname, score))

    scores.sort(key=lambda x: x[1], reverse=True)
    picked = [t for t, _ in scores[:top_k]]

    if not picked:
        picked = list(schema_map.keys())[: min(top_k, len(schema_map))]

    return picked
