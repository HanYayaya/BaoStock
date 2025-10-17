from __future__ import annotations

import shutil
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable, List, Optional, Set, Tuple

import baostock as bs
import pandas as pd
import logging


COMMAND_NAME = "export_market_daily"
log = logging.getLogger(__name__)

# 新增：名称清洗，避免文件名非法字符


def _sanitize_name(name: str) -> str:
    if not name:
        return "unknown"
    bad = '\\/:*?"<>|'
    s = name.strip()
    return "".join('_' if ch in bad else ch for ch in s) or "unknown"


def _ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def _clear_dir_contents(p: Path) -> None:
    if not p.exists():
        return
    for entry in p.iterdir():
        try:
            if entry.is_file() or entry.is_symlink():
                entry.unlink(missing_ok=True)
            elif entry.is_dir():
                shutil.rmtree(entry, ignore_errors=True)
        except Exception:
            pass


def _parse_date(s: str) -> str:
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError("Invalid date format. Use YYYY-MM-DD or YYYYMMDD.")


def _determine_range(start: Optional[str], end: Optional[str]) -> Tuple[str, str]:
    """Return (start_date, end_date) in YYYY-MM-DD.
    Default: last 250 trading days up to today.
    """
    if start and end:
        return _parse_date(start), _parse_date(end)
    if start and not end:
        return _parse_date(start), date.today().strftime("%Y-%m-%d")
    if not start and end:
        # Backfill ~400 days to get >=250 trading days before end
        end_s = _parse_date(end)
        end_dt = datetime.strptime(end_s, "%Y-%m-%d").date()
        begin_dt = end_dt - timedelta(days=400)
    else:
        end_dt = date.today()
        begin_dt = end_dt - timedelta(days=400)
    rs = bs.query_trade_dates(start_date=begin_dt.strftime("%Y-%m-%d"), end_date=end_dt.strftime("%Y-%m-%d"))
    trading_days: List[str] = []
    while rs.error_code == "0" and rs.next():
        row = rs.get_row_data()  # [calendar_date, is_trading_day]
        if len(row) >= 2 and row[1] == "1":
            trading_days.append(row[0])
    if not trading_days:
        raise RuntimeError("No trading days found in the specified range")
    # take last 250 trading days window
    window = trading_days[-250:] if len(trading_days) > 250 else trading_days
    return window[0], window[-1]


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
    """Heuristic mapping from code to security type."""
    c = code.lower()
    # Index
    if c.startswith("sh.000") or c.startswith("sz.399"):
        return "index"
    # Funds (common ETF/LOF prefixes)
    if c.startswith("sh.5") or c.startswith("sh.51") or c.startswith("sh.56") or \
       c.startswith("sz.15") or c.startswith("sz.16") or c.startswith("sz.18"):
        return "fund"
    # Bonds (rough heuristic)
    if c.startswith("sh.1") or c.startswith("sz.1"):
        return "bond"
    # Stocks: SH/SZ/BJ common prefixes
    if c.startswith("sh.600") or c.startswith("sh.601") or c.startswith("sh.603") or c.startswith("sh.605") or c.startswith("sh.688") or \
       c.startswith("sz.000") or c.startswith("sz.001") or c.startswith("sz.002") or c.startswith("sz.300") or c.startswith("sz.301") or \
       c.startswith("bj."):
        return "stock"
    # Fallback: treat as stock
    return "stock"


def run(types: Optional[str] = None, start: Optional[str] = None, end: Optional[str] = None, limit: Optional[int] = None, outdir: Optional[str] = None) -> Path:
    """Export market daily K-line for selected security types.

    - types: comma-separated in {stock,index,fund,bond,all}; default stock
    - start/end: YYYY-MM-DD or YYYYMMDD; default last 250 trading days
    - limit: export first N symbols for testing; default no limit
    - outdir: output directory; default ./output/export_market_daily

    Returns the output directory path.
    Assumes caller has already logged in BaoStock.
    """
    selected = _parse_types(types)
    start_s, end_s = _determine_range(start, end)
    log.info("export-market-daily: types=%s, range=%s..%s, limit=%s", ",".join(sorted(selected)), start_s, end_s, limit)

    base = Path(outdir) if outdir else (Path.cwd() / "output" / COMMAND_NAME)
    _ensure_dir(base)
    _clear_dir_contents(base)
    log.debug("output dir prepared and cleaned: %s", base)

    # Query symbols at end_s; if none, fallback to previous trading day
    def _load_symbols(day_for_universe: str) -> List[Tuple[str, str]]:
        rs = bs.query_all_stock(day_for_universe)
        if rs.error_code != "0":
            log.error("query_all_stock failed: %s %s", rs.error_code, rs.error_msg)
            raise RuntimeError(f"query_all_stock failed: {rs.error_code} {rs.error_msg}")
        symbols_local: List[Tuple[str, str]] = []
        while rs.error_code == "0" and rs.next():
            data = rs.get_row_data()  # [code, tradeStatus, code_name]
            code = data[0]
            # Limit to mainland markets
            if not (code.startswith("sh.") or code.startswith("sz.") or code.startswith("bj.")):
                continue
            if _code_type(code) in selected:
                symbols_local.append((code, data[2] if len(data) > 2 else ""))
        return symbols_local

    symbols = _load_symbols(end_s)
    if not symbols:
        prev_u = _prev_trading_day(end_s)
        if prev_u != end_s:
            log.warning("no universe on %s, fallback to previous trading day %s", end_s, prev_u)
            symbols = _load_symbols(prev_u)
        if not symbols:
            log.error("no symbols after fallback: types=%s, end=%s", ",".join(sorted(selected)), end_s)
            return base

    if limit is not None and limit >= 0:
        symbols = symbols[:limit]
    log.info("selected symbols count=%d", len(symbols))
    if log.isEnabledFor(logging.DEBUG):
        log.debug("sample symbols: %s", [s[0] for s in symbols[:10]])

    fields = "date,code,open,high,low,close,volume,amount"

    index_rows: List[dict] = []  # 收集索引条目

    for code, _name in symbols:
        krs = bs.query_history_k_data_plus(
            code,
            fields,
            start_date=start_s,
            end_date=end_s,
            frequency="d",
            adjustflag="3",  # no adjustment
        )
        if krs.error_code != "0":
            log.error("kline query failed for %s: %s %s", code, krs.error_code, krs.error_msg)
            continue
        rows: List[list[str]] = []
        while krs.error_code == "0" and krs.next():
            rows.append(krs.get_row_data())
        df = pd.DataFrame(rows, columns=krs.fields)
        # 新增 name 列并重排列顺序
        df["name"] = _name
        desired = ["code", "name", "date", "open", "high", "low", "close", "volume", "amount"]
        # 保证存在所需列
        for col in ("code", "date", "open", "high", "low", "close", "volume", "amount"):
            if col not in df.columns:
                log.warning("missing column %s for %s", col, code)
        df = df[[c for c in desired if c in df.columns]]

        safe_name = _sanitize_name(_name)
        out_csv = base / f"{code.replace('.', '_')}_{safe_name}_{start_s.replace('-', '')}_{end_s.replace('-', '')}.csv"
        df.to_csv(out_csv, index=False, encoding="utf-8-sig")
        log.info("written %s rows=%d", out_csv, len(df))

        # 收集索引
        index_rows.append({"code": code, "name": _name, "filename": out_csv.name})

    # 写出索引文件
    if index_rows:
        idx_path = base / "Index.csv"
        pd.DataFrame(index_rows, columns=["code", "name", "filename"]).to_csv(idx_path, index=False, encoding="utf-8-sig")
        log.info("written index: %s (rows=%d)", idx_path, len(index_rows))

    log.info("export done to: %s", base)
    return base
