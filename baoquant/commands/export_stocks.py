from __future__ import annotations

import logging
import os
import shutil
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Iterable, List, Optional, Set

import baostock as bs
import pandas as pd


COMMAND_NAME = "export_stocks"
OUTPUT_BASE = Path.cwd() / "output" / COMMAND_NAME
log = logging.getLogger(__name__)

# 新增：严格获取“上一个交易日”（严格小于给定日）
def _prev_trading_day(upto_day: str) -> str:
    dt = datetime.strptime(upto_day, "%Y-%m-%d").date()
    start_dt = dt - timedelta(days=30)
    rs = bs.query_trade_dates(start_date=start_dt.strftime("%Y-%m-%d"), end_date=upto_day)
    prev = None
    while rs.error_code == "0" and rs.next():
        row = rs.get_row_data()  # [calendar_date, is_trading_day]
        if len(row) >= 2 and row[1] == "1" and row[0] < upto_day:
            prev = row[0]
    return prev or upto_day


# 新增：类型解析与判定
def _parse_types(types: Optional[str]) -> Set[str]:
    default = {"stock"}
    if not types:
        return default
    items = {t.strip().lower() for t in types.split(",") if t.strip()}
    allowed = {"stock", "index", "fund", "bond", "all"}
    if not items.issubset(allowed):
        raise ValueError(f"Unsupported types: {sorted(items - allowed)}")
    if "all" in items:
        return {"stock", "index", "fund", "bond"}
    return items or default


def _code_type(code: str) -> str:
    c = code.lower()
    # Index
    if c.startswith("sh.000") or c.startswith("sz.399"):
        return "index"
    # Fund common prefixes
    if c.startswith("sh.5") or c.startswith("sh.51") or c.startswith("sh.56") or \
       c.startswith("sz.15") or c.startswith("sz.16") or c.startswith("sz.18"):
        return "fund"
    # Bonds heuristic
    if c.startswith("sh.1") or c.startswith("sz.1"):
        return "bond"
    # Stocks
    if c.startswith("sh.") or c.startswith("sz.") or c.startswith("bj."):
        return "stock"
    return "stock"


def _last_trading_day(upto_day: str) -> str:
    dt = datetime.strptime(upto_day, "%Y-%m-%d").date()
    start_dt = dt - timedelta(days=15)
    rs = bs.query_trade_dates(start_date=start_dt.strftime("%Y-%m-%d"), end_date=upto_day)
    last = upto_day
    while rs.error_code == "0" and rs.next():
        row = rs.get_row_data()  # [calendar_date, is_trading_day]
        if len(row) >= 2 and row[1] == "1":
            last = row[0]
    return last


def _ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def _normalize_date(d: str | None) -> str:
    if not d:
        return date.today().strftime("%Y-%m-%d")
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(d, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError("Invalid date format. Use YYYY-MM-DD or YYYYMMDD.")


def _market_prefixes(market: str) -> tuple[str, ...]:
    market = (market or "all").lower()
    if market == "sh":
        return ("sh.",)
    if market == "sz":
        return ("sz.",)
    if market == "bj":
        return ("bj.",)
    # default: all A-share in SH + SZ + BJ
    return ("sh.", "sz.", "bj.")


def _filter_codes_by_market(codes: Iterable[str], market: str) -> List[str]:
    prefixes = _market_prefixes(market)
    return [c for c in codes if c.lower().startswith(prefixes)]


def run(date_str: str | None = None, market: str = "all", *, types: Optional[str] = None, overwrite: bool = True) -> Path:
    """Export A-share list for given date/market/types to CSV.

    - types: {stock,index,fund,bond,all} or comma-separated; default stock
    - overwrite: if True, overwrite existing file
    Returns the generated CSV path.
    Assumes BaoStock login has been performed by the caller.
    """
    day = _normalize_date(date_str)
    sel_types = _parse_types(types)
    types_label_for_log = ",".join(sorted(sel_types))
    log.info("export-stocks: input date=%s, market=%s, types=%s, overwrite=%s", date_str or "<today>", market, types_label_for_log, overwrite)

    # Prepare output directory（不清空目录）
    _ensure_dir(OUTPUT_BASE)
    log.debug("output dir prepared: %s", OUTPUT_BASE)

    def _do_query(the_day: str) -> list[dict]:
        log.info("query_all_stock(%s) ...", the_day)
        rs = bs.query_all_stock(the_day)
        if rs.error_code != "0":
            log.error("query_all_stock failed: %s %s", rs.error_code, rs.error_msg)
            raise RuntimeError(f"query_all_stock failed: {rs.error_code} {rs.error_msg}")
        rows: list[dict] = []
        codes: list[str] = []
        cnt = 0
        while rs.error_code == "0" and rs.next():
            cnt += 1
            data = rs.get_row_data()  # [code, tradeStatus, code_name]
            code = data[0]
            ctype = _code_type(code)
            if ctype not in sel_types:
                continue
            codes.append(code)
            rows.append({
                "code": code,
                "tradeStatus": data[1] if len(data) > 1 else "",
                "code_name": data[2] if len(data) > 2 else "",
            })
        log.info("query_all_stock rows(all)=%d, rows(selected types)=%d on %s", cnt, len(rows), the_day)
        if rows and log.isEnabledFor(logging.DEBUG):
            log.debug("sample codes: %s", [r["code"] for r in rows[:5]])
        sel_codes = set(_filter_codes_by_market([r["code"] for r in rows], market))
        log.info("after market filter (%s) => %d", market, len(sel_codes))
        return [r for r in rows if r["code"] in sel_codes]

    rows = _do_query(day)

    # 无论是否显式传入日期，只要无数据就回退到上一个交易日
    if not rows:
        prev_day = _prev_trading_day(day)
        if prev_day != day:
            log.warning("no rows on %s, fallback to previous trading day %s", day, prev_day)
            rows = _do_query(prev_day)
            day = prev_day
        else:
            log.error("no rows on %s and no previous trading day found", day)

    # 回退后仍无数据则记录错误日志
    if not rows:
        log.error("no data after fallback: date=%s, market=%s, types=%s", day, market, types_label_for_log)

    df = pd.DataFrame(rows, columns=["code", "tradeStatus", "code_name"])  # stable column order

    types_label = "+".join(sorted(sel_types)) if sel_types else "stock"
    out_csv = OUTPUT_BASE / f"stocks_{day.replace('-', '')}_{market.lower()}_{types_label}.csv"

    if out_csv.exists() and not overwrite:
        log.info("file exists and overwrite=False, skip writing: %s", out_csv)
        return out_csv

    df.to_csv(out_csv, index=False, encoding="utf-8-sig")
    log.info("written csv: %s (rows=%d)", out_csv, len(df))
    return out_csv
