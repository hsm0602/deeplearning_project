from __future__ import annotations
import os
import streamlit as st
import pandas as pd
from dotenv import load_dotenv

from db import DBConfig, get_engine
from metadata import load_schema
from ollama_client import OllamaClient, OllamaConfig
from agent import run_agent, AgentConfig
from summarize import basic_summary

load_dotenv()

st.set_page_config(page_title="ShopQuery Agent (NL→SQL)", layout="wide")


# ===== Sidebar: Config =====
st.sidebar.title("설정")

db_dialect = st.sidebar.text_input("DB_DIALECT", os.getenv("DB_DIALECT", "mysql+pymysql"))
db_host = st.sidebar.text_input("DB_HOST", os.getenv("DB_HOST", "127.0.0.1"))
db_port = int(st.sidebar.text_input("DB_PORT", os.getenv("DB_PORT", "3306")))
db_name = st.sidebar.text_input("DB_NAME", os.getenv("DB_NAME", "ecommerce"))
db_user = st.sidebar.text_input("DB_USER", os.getenv("DB_USER", "readonly_user"))
db_pass = st.sidebar.text_input("DB_PASS", os.getenv("DB_PASS", ""), type="password")

st.sidebar.divider()

ollama_base = st.sidebar.text_input("OLLAMA_BASE_URL", os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"))
ollama_model = st.sidebar.text_input("OLLAMA_MODEL", os.getenv("OLLAMA_MODEL", "qwen2.5:7b-instruct"))

st.sidebar.divider()

default_limit = int(st.sidebar.number_input("DEFAULT_LIMIT", min_value=10, max_value=5000, value=int(os.getenv("DEFAULT_LIMIT", "200"))))
default_days = int(st.sidebar.number_input("DEFAULT_DAYS", min_value=1, max_value=365, value=int(os.getenv("DEFAULT_DAYS", "30"))))
max_retries = int(st.sidebar.number_input("MAX_RETRIES", min_value=0, max_value=5, value=int(os.getenv("MAX_RETRIES", "2"))))
use_explain = st.sidebar.checkbox("EXPLAIN 먼저 실행", value=True)
status_filter = st.sidebar.multiselect(
    "주문 상태 필터(기본: paid)",
    options=["created", "paid", "shipped", "delivered", "cancelled", "refunded"],
    default=["paid"],
    help="매출/주문수/객단가(AOV) 계산 시 포함할 주문 상태를 지정합니다."
)


reload_schema = st.sidebar.button("메타데이터 새로고침")


@st.cache_resource
def cached_engine(cfg: DBConfig):
    return get_engine(cfg)


@st.cache_data(show_spinner=False)
def cached_schema(_engine, schema_name: str):
    # MySQL에서는 schema_name=DB_NAME이 일반적
    return load_schema(_engine, schema=schema_name)


# ===== Main =====
st.title("ShopQuery Agent (이커머스 자연어 → SQL)")
st.caption("자연어로 원하는 분석을 입력하면, DB 메타데이터를 참고해 SQL을 생성/검증/실행합니다. (읽기 전용, SELECT만 허용)")

col_left, col_right = st.columns([1.2, 1.0], gap="large")

with col_left:
    st.subheader("1) 분석 요구 입력")
    examples = [
        "최근 8주 주간 매출, 주문수, 객단가 추이를 보여줘",
        "최근 30일 카테고리별 환불률 Top 10을 보여줘",
        "지난 3개월 신규 고객 vs 재구매 고객 비율을 월별로 보고 싶어",
        "쿠폰 사용 여부에 따른 평균 주문금액(AOV)을 비교해줘",
    ]
    ex = st.selectbox("예시 선택(선택사항)", ["(직접 입력)"] + examples)
    user_request = st.text_area(
        "자연어 요구사항",
        value="" if ex == "(직접 입력)" else ex,
        height=130,
        placeholder="예) 최근 8주 주간 매출/주문수/객단가 추이",
    )
    st.caption(f"적용 상태 필터: {', '.join(status_filter) if status_filter else '(없음)'}")


    run_btn = st.button("SQL 생성 + 실행", type="primary", disabled=(not user_request.strip()))

with col_right:
    st.subheader("2) 실행 로그 / 상태")
    log_container = st.container()
    status_container = st.container()


# Build configs
db_cfg = DBConfig(
    dialect=db_dialect,
    host=db_host,
    port=db_port,
    name=db_name,
    user=db_user,
    password=db_pass,
)

ollama_cfg = OllamaConfig(base_url=ollama_base, model=ollama_model)
llm = OllamaClient(ollama_cfg)

agent_cfg = AgentConfig(
    default_limit=default_limit,
    default_days=default_days,
    max_retries=max_retries,
    use_explain=use_explain,
)

# Connect / Load schema
try:
    engine = cached_engine(db_cfg)
    if reload_schema:
        cached_schema.clear()

    schema_map = cached_schema(engine, db_name)
    with status_container:
        st.success(f"DB 연결 OK / 테이블 {len(schema_map)}개 로드됨")
except Exception as e:
    with status_container:
        st.error(f"DB 연결 또는 스키마 로딩 실패: {e}")
    st.stop()

if run_btn:
    # LLM이 모호해하지 않도록 "정의"를 자연어 요구사항에 추가
    user_request2 = user_request.strip()
    if status_filter:
        user_request2 += f"\n\n[정의]\n- 주문수/매출/객단가 계산에는 orders.status가 다음 값인 주문만 포함: {', '.join(status_filter)}"

    with st.spinner("Agent 실행 중..."):
        result = run_agent(engine, schema_map, user_request2, llm, agent_cfg)


    # Logs
    with log_container:
        st.markdown("### Agent 단계 로그")
        for step in result.logs:
            with st.expander(step.title, expanded=False):
                st.code(step.detail)

    if not result.ok:
        st.error(result.error or "실행 실패")
        st.stop()

    # SQL output
    st.markdown("### 생성된 SQL")
    st.code(result.sql, language="sql")

    # Explain
    if result.explain_df is not None and isinstance(result.explain_df, pd.DataFrame) and len(result.explain_df) > 0:
        st.markdown("### EXPLAIN 결과(선택)")
        st.dataframe(result.explain_df, use_container_width=True)

    # Assumptions / tables used
    meta_col1, meta_col2 = st.columns(2)
    with meta_col1:
        st.markdown("### 가정(Assumptions)")
        if result.assumptions:
            for a in result.assumptions:
                st.write(f"- {a}")
        else:
            st.write("- (없음)")
    with meta_col2:
        st.markdown("### 사용 테이블(Tables)")
        if result.tables_used:
            st.write(", ".join(result.tables_used))
        else:
            st.write("(LLM이 명시하지 않음)")

    # Results
    st.markdown("### 결과")
    st.dataframe(result.result_df, use_container_width=True)

    st.markdown("### 요약")
    st.markdown(basic_summary(result.result_df))

    # Download
    csv = result.result_df.to_csv(index=False).encode("utf-8-sig")
    st.download_button("CSV 다운로드", data=csv, file_name="result.csv", mime="text/csv")
