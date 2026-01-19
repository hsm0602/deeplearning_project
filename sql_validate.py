from __future__ import annotations
from dataclasses import dataclass
from typing import List, Tuple
import re
import sqlparse


DANGEROUS = [
    r"\binsert\b",
    r"\bupdate\b",
    r"\bdelete\b",
    r"\bdrop\b",
    r"\balter\b",
    r"\btruncate\b",
    r"\bcreate\b",
    r"\bgrant\b",
    r"\brevoke\b",
    r"\brename\b",
]


@dataclass
class ValidationResult:
    ok: bool
    errors: List[str]
    final_sql: str


def is_select_only(sql: str) -> bool:
    parsed = sqlparse.parse(sql)
    if not parsed:
        return False
    stmt = parsed[0]
    first = next((t for t in stmt.tokens if not t.is_whitespace), None)
    return first is not None and first.value.lower().startswith("select") or first.value.lower().startswith("with")


def has_dangerous(sql: str) -> List[str]:
    s = sql.lower()
    hits = []
    for pat in DANGEROUS:
        if re.search(pat, s):
            hits.append(pat)
    return hits


def enforce_limit(sql: str, default_limit: int = 200) -> str:
    s = sql.strip().rstrip(";")
    if re.search(r"\blimit\b\s+\d+", s, flags=re.IGNORECASE):
        return s + ";"
    return f"{s}\nLIMIT {default_limit};"


def validate_sql(sql: str, default_limit: int = 200) -> ValidationResult:
    errors: List[str] = []
    s = sql.strip()

    if not s:
        return ValidationResult(ok=False, errors=["SQL이 비어있습니다."], final_sql="")

    if not is_select_only(s):
        errors.append("SELECT(또는 WITH) 쿼리만 허용됩니다.")

    hits = has_dangerous(s)
    if hits:
        errors.append(f"위험한 SQL 키워드가 포함되어 있습니다: {', '.join(hits)}")

    final_sql = enforce_limit(s, default_limit=default_limit)

    return ValidationResult(ok=(len(errors) == 0), errors=errors, final_sql=final_sql)
