from __future__ import annotations
from typing import Optional
import pandas as pd


def basic_summary(df: pd.DataFrame) -> str:
    if df is None:
        return "결과가 없습니다."
    lines = []
    lines.append(f"- 행(row) 수: {len(df)}")
    lines.append(f"- 열(column) 수: {len(df.columns)}")
    if len(df) > 0:
        lines.append(f"- 상위 5개 컬럼: {', '.join(list(df.columns)[:5])}")
    return "\n".join(lines)
