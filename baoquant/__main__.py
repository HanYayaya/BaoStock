from __future__ import annotations

from .config import load_env, get_credentials
from .baostock_client import BaoStockClient

# 新增：命令解析与日志
import argparse
import logging
from .commands import export_stocks as cmd_export_stocks
from .commands import export_daily as cmd_export_daily
from .commands import export_market_daily as cmd_export_market_daily


def main() -> None:
    load_env()

    parser = argparse.ArgumentParser(prog="baoquant", description="BaoStock minimal CLI")
    parser.add_argument("-v", "--verbose", action="store_true", help="启用调试日志输出")
    subparsers = parser.add_subparsers(dest="command")

    # export-stocks 子命令：新增 --types 与 --overwrite
    p_export = subparsers.add_parser("export-stocks", help="导出A股股票列表为CSV")
    p_export.add_argument("--date", dest="date", default=None, help="日期，YYYY-MM-DD 或 YYYYMMDD，默认今天")
    p_export.add_argument("--market", dest="market", default="all", choices=["all", "sh", "sz", "bj"], help="市场，默认 all (全部A股：沪深+北交所)")
    p_export.add_argument("--types", dest="types", default="stock", help="类型：stock,index,fund,bond,all；可逗号分隔，默认 stock")
    p_export.add_argument("--overwrite", dest="overwrite", action="store_true", help="若目标文件已存在则覆盖写入")

    # 新增：导出单只股票近一年日线
    p_daily = subparsers.add_parser("export-daily", help="导出单只股票近一年日线CSV")
    p_daily.add_argument("code", help="股票代码，如 sh.600000 / sz.000001 / bj.xxxxxx")
    p_daily.add_argument("--adj", dest="adj", default="qfq", choices=["qfq", "hfq", "none"], help="复权类型，默认 qfq (前复权)")
    p_daily.add_argument("--outdir", dest="outdir", default=None, help="自定义输出目录，默认 ./output/export_daily")

    # 新增：导出市场内近一年日线（按类型筛选）
    p_mkt = subparsers.add_parser("export-market-daily", help="导出市场内近一年的日线数据（按类型筛选）")
    p_mkt.add_argument("--types", dest="types", default="stock", help="类型：stock,index,fund,bond,all；可逗号分隔，默认 stock")
    p_mkt.add_argument("--start", dest="start", default=None, help="起始日期 YYYY-MM-DD 或 YYYYMMDD，默认近250个交易日")
    p_mkt.add_argument("--end", dest="end", default=None, help="结束日期 YYYY-MM-DD 或 YYYYMMDD，默认今天")
    p_mkt.add_argument("--limit", dest="limit", type=int, default=None, help="仅导出前N个标的（测试用途）")
    p_mkt.add_argument("--outdir", dest="outdir", default=None, help="自定义输出目录，默认 ./output/export_market_daily")

    args = parser.parse_args()

    # 初始化日志
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
        datefmt="%H:%M:%S",
    )
    log = logging.getLogger(__name__)
    log.debug("CLI args: %s", args)

    user, pwd = get_credentials()
    with BaoStockClient(user, pwd, auto_login=True) as _client:
        log.info("Command: %s", args.command or "self-check")
        if args.command == "export-stocks":
            out = cmd_export_stocks.run(args.date, args.market, types=args.types, overwrite=args.overwrite)
            log.info("Export finished: %s", out)
            print(f"Done: {out}")
            return
        if args.command == "export-daily":
            out = cmd_export_daily.run(code=args.code, adj=args.adj, outdir=args.outdir)
            log.info("Export finished: %s", out)
            print(f"Done: {out}")
            return
        if args.command == "export-market-daily":
            outdir = cmd_export_market_daily.run(types=args.types, start=args.start, end=args.end, limit=args.limit, outdir=args.outdir)
            log.info("Export finished: %s", outdir)
            print(f"Done: {outdir}")
            return
        # 默认行为：连接自检
        ok = _client.ping()
        log.info("Ping result: %s", ok)
        print("BaoStock login OK" if ok else "BaoStock login OK (ping skipped)")


if __name__ == "__main__":
    main()
