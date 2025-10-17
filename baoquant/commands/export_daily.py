from __future__ import annotations

import logging
from datetime import datetime, timedelta, date
from typing import List
import baostock as bs
import pandas as pd
from pathlib import Path

log = logging.getLogger(__name__)

COMMAND_NAME = "export_daily"


def _ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def _adj_to_flag(adj: str | None) -> str:
    """Map friendly adj option to BaoStock adjustflag.
    qfq -> '2' (前复权), hfq -> '1' (后复权), none -> '3' (不复权)
    """
    key = (adj or "qfq").lower()
    if key == "hfq":
        return "1"
    if key == "qfq":
        return "2"
    if key in ("none", "bfq", "no"):
        return "3"
    # default 前复权
    return "2"


# 新增：名称清洗，避免文件名非法字符
def _sanitize_name(name: str) -> str:
    if not name:
        return "unknown"
    bad = '\\/:*?"<>|'
    s = name.strip()
    return "".join('_' if ch in bad else ch for ch in s) or "unknown"


# 新增：获取上一个或最近交易日
def _last_trading_day(upto_day: str) -> str:
    dt = datetime.strptime(upto_day, "%Y-%m-%d").date()
    start_dt = dt - timedelta(days=30)
    rs = bs.query_trade_dates(start_date=start_dt.strftime("%Y-%m-%d"), end_date=upto_day)
    last = upto_day
    while rs.error_code == "0" and rs.next():
        row = rs.get_row_data()  # [calendar_date, is_trading_day]
        if len(row) >= 2 and row[1] == "1":
            last = row[0]
    return last


# 新增：根据参考日期获取股票名称
def _get_code_name(code: str, ref_day: str) -> str:
    day = _last_trading_day(ref_day)
    rs = bs.query_all_stock(day)
    if rs.error_code != "0":
        log.warning("query_all_stock for name failed: %s %s", rs.error_code, rs.error_msg)
        return ""
    while rs.error_code == "0" and rs.next():
        data = rs.get_row_data()  # [code, tradeStatus, code_name]
        if data and data[0] == code:
            return data[2] if len(data) > 2 else ""
    return ""


def run(code: str, adj: str = "qfq", outdir: str | None = None):
    """Export last 1-year daily K-line for a single stock to CSV.

    Parameters:
    - code: e.g., 'sh.600000' / 'sz.000001' / 'bj.xxxxxx'
    - adj: qfq/hfq/none (default qfq)
    - outdir: optional output directory; default ./output/export_daily

    Returns: generated CSV Path
    Assumes caller has already logged in BaoStock.
    """
    end = date.today()
    start = end - timedelta(days=365)

    start_s = start.strftime("%Y-%m-%d")
    end_s = end.strftime("%Y-%m-%d")

    fields = "date,code,open,high,low,close,volume,amount,adjustflag"
    rs = bs.query_history_k_data_plus(
        code,
        fields,
        start_date=start_s,
        end_date=end_s,
        frequency="d",
        adjustflag=_adj_to_flag(adj),
    )
    if rs.error_code != "0":
        raise RuntimeError(f"query_history_k_data_plus failed: {rs.error_code} {rs.error_msg}")

    rows: List[list[str]] = []
    while rs.error_code == "0" and rs.next():
        rows.append(rs.get_row_data())

    df = pd.DataFrame(rows, columns=rs.fields)

    # 获取名称并加入列
    try:
        ref_day = end_s if 'end_s' in locals() or 'end_s' in globals() else date.today().strftime("%Y-%m-%d")
    except Exception:
        ref_day = date.today().strftime("%Y-%m-%d")
    name = _get_code_name(code, ref_day)
    if isinstance(df, pd.DataFrame):
        df["name"] = name
        # 重排列为 code,name,date, 其余在后
        cols = df.columns.tolist()
        leading = [c for c in ["code", "name", "date"] if c in cols]
        rest = [c for c in cols if c not in ("code", "name", "date")]
        df = df[leading + rest]

    # 生成文件名：包含名称
    safe_name = _sanitize_name(name)
    try:
        start_tag = start_s.replace('-', '')
        end_tag = end_s.replace('-', '')
    except Exception:
        # 回退：从数据中推断
        if isinstance(df, pd.DataFrame) and not df.empty and 'date' in df.columns:
            start_tag = str(min(df['date']))[:10].replace('-', '')
            end_tag = str(max(df['date']))[:10].replace('-', '')
        else:
            today_tag = date.today().strftime("%Y%m%d")
            start_tag = today_tag
            end_tag = today_tag

    file_name = f"{code.replace('.', '_')}_{safe_name}_{start_tag}_{end_tag}_{adj}.csv"

    # 写入
    out_dir = Path(outdir) if outdir else (Path.cwd() / "output" / "export_daily")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_csv = out_dir / file_name
    if isinstance(df, pd.DataFrame):
        df.to_csv(out_csv, index=False, encoding="utf-8-sig")
        log.info("written csv: %s (rows=%d)", out_csv, len(df))
    else:
        log.error("export-daily: df is not a DataFrame, skip writing")
    return out_csv
