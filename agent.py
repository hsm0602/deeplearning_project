from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Optional, Any
import json

from sqlalchemy.engine import Engine

from metadata import TableInfo, find_candidate_tables, schema_to_compact_text
from sql_validate import validate_sql, ValidationResult
from db import run_query, explain_query
from ollama_client import OllamaClient
from prompts import SYSTEM_SQL, USER_SQL_TEMPLATE


@dataclass
class AgentConfig:
    default_limit: int = 200
    default_days: int = 30
    max_retries: int = 2
    use_explain: bool = True


@dataclass
class AgentStepLog:
    title: str
    detail: str


@dataclass
class AgentResult:
    ok: bool
    logs: List[AgentStepLog]
    sql: str
    validation: Optional[ValidationResult]
    explain_df: Optional[Any]  # pandas DataFrame
    result_df: Optional[Any]   # pandas DataFrame
    assumptions: List[str]
    tables_used: List[str]
    error: Optional[str] = None


def _safe_json_load(s: str) -> dict:
    """
    LLM이 JSON 앞뒤로 잡문을 붙여도 첫 { ~ 마지막 } 사이를 잘라 파싱
    """
    start = s.find("{")
    end = s.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("LLM 응답에서 JSON을 찾을 수 없습니다.")
    return json.loads(s[start:end + 1])


def run_agent(
    engine: Engine,
    schema_map: Dict[str, TableInfo],
    user_request: str,
    llm: OllamaClient,
    cfg: AgentConfig,
) -> AgentResult:
    logs: List[AgentStepLog] = []
    explain_df = None
    result_df = None
    last_err: Optional[str] = None

    candidates = find_candidate_tables(schema_map, user_request, top_k=8)
    logs.append(AgentStepLog("Candidate Tables", ", ".join(candidates)))

    schema_text = schema_to_compact_text(schema_map, candidates)

    prompt = USER_SQL_TEMPLATE.format(
        user_request=user_request,
        default_days=cfg.default_days,
        default_limit=cfg.default_limit,
        schema_text=schema_text,
    )

    system = SYSTEM_SQL + f"\n\n(기본 기간: {cfg.default_days}일)"

    for attempt in range(cfg.max_retries + 1):
        logs.append(AgentStepLog("LLM Generate", f"attempt={attempt + 1}"))

        try:
            if last_err:
                prompt2 = (
                    prompt
                    + "\n\n[이전 실행 오류]\n"
                    + last_err
                    + "\n\n위 오류를 해결하도록 JSON(sql 포함)을 다시 생성하라."
                )
            else:
                prompt2 = prompt

            llm_text = llm.generate(
                prompt=prompt2,
                system=system,
                temperature=0.2,
                top_p=0.9,
                num_predict=900,
            )
            logs.append(
                AgentStepLog(
                    "LLM Raw Output",
                    llm_text[:1400] + ("..." if len(llm_text) > 1400 else ""),
                )
            )

            data = _safe_json_load(llm_text)

            assumptions = data.get("assumptions", []) or []
            tables_used = data.get("tables_used", []) or []
            sql = (data.get("sql", "") or "").strip()

            if not sql:
                last_err = "LLM이 SQL을 생성하지 않았습니다(sql이 비어있음)."
                logs.append(AgentStepLog("Error", last_err))
                continue

            v = validate_sql(sql, default_limit=cfg.default_limit)
            logs.append(AgentStepLog("Validation", "OK" if v.ok else "FAIL: " + "; ".join(v.errors)))

            if not v.ok:
                last_err = " ; ".join(v.errors)
                logs.append(AgentStepLog("Error", last_err))
                continue

            final_sql = v.final_sql
            logs.append(AgentStepLog("Final SQL", final_sql))

            if cfg.use_explain:
                try:
                    explain_df = explain_query(engine, final_sql.rstrip(";"))
                    logs.append(AgentStepLog("EXPLAIN", f"rows={len(explain_df)}"))
                except Exception as e:
                    logs.append(AgentStepLog("EXPLAIN Failed", str(e)))

            result_df = run_query(engine, final_sql)
            logs.append(AgentStepLog("EXECUTE", f"rows={len(result_df)} cols={len(result_df.columns)}"))

            return AgentResult(
                ok=True,
                logs=logs,
                sql=final_sql,
                validation=v,
                explain_df=explain_df,
                result_df=result_df,
                assumptions=assumptions,
                tables_used=tables_used,
                error=None,
            )

        except Exception as e:
            last_err = str(e)
            logs.append(AgentStepLog("Error", last_err))

    return AgentResult(
        ok=False,
        logs=logs,
        sql="",
        validation=None,
        explain_df=explain_df,
        result_df=result_df,
        assumptions=[],
        tables_used=[],
        error=f"최대 재시도 초과. 마지막 오류: {last_err}",
    )
