# 基于 BaoStock 的股票数据快速获取工具

## 目录结构

```
BaoStock/
├─ baoquant/
│  ├─ __init__.py
│  ├─ __main__.py
│  ├─ config.py
│  ├─ baostock_client.py
│  └─ commands/
│     ├─ __init__.py
│     ├─ export_stocks.py
│     ├─ export_daily.py
│     └─ export_market_daily.py
├─ .env.example
├─ .gitignore
├─ requirements.txt
└─ README.md
```

## 环境要求
- Python 3.9+（推荐 3.10/3.11）
- 可联网环境

## 安装
1) 可选：创建虚拟环境
```
python -m venv .venv
# Windows
.venv\\Scripts\\activate
# macOS/Linux
source .venv/bin/activate
```

2) 安装依赖
```
pip install -r requirements.txt
```

3) 配置环境变量（可选）
- 复制 .env.example 为 .env，并填写：
```
BAOSTOCK_USERNAME=
BAOSTOCK_PASSWORD=
```
- 若不填写，程序将尝试匿名登录。

## 快速自检
在项目根目录执行：
```
python -m baoquant
```
若看到 “BaoStock login OK” 则说明基础环境就绪。

## 命令：导出A股股票列表
将指定日期、市场的股票列表导出到 CSV，并在生成前清空该命令的输出目录。

- 导出今天全部A股（沪深+北交所）：
```
python -m baoquant export-stocks
```
- 指定日期：
```
python -m baoquant export-stocks --date 2024-10-01
# 或
python -m baoquant export-stocks --date 20241001
```
- 指定市场（all/sh/sz/bj，默认 all=全部A股：沪深+北交所）：
```
python -m baoquant export-stocks --market sh
```

输出位置：output/export_stocks/，文件名形如：
```
stocks_YYYYMMDD_{market}.csv
```
提示：若未指定日期且当天非交易日或数据未发布，程序会自动回退至最近交易日再导出。

## 命令：导出单只股票近一年日线
将单只股票近一年日线导出为 CSV，若文件已存在则覆盖。支持复权类型与自定义输出目录。

- 导出前复权（默认）：
```
python -m baoquant export-daily sh.600000
```
- 指定复权类型（qfq/hfq/none）：
```
python -m baoquant export-daily sz.000001 --adj hfq
```
- 指定输出目录：
```
python -m baoquant export-daily sh.600000 --outdir d:\\data\\kline
```

默认输出位置：output/export_daily/，文件名形如：
```
sh_600000_YYYYMMDD_YYYYMMDD_{adj}.csv
```

## 命令：导出市场内近一年的日线（按类型）
按类型筛选（stock/index/fund/bond/all），在指定时间区间导出标的的日线数据；导出前清空输出目录；可限制导出数量用于测试。

- 默认（近250个交易日、类型stock、输出到 output/export_market_daily）：
```
python -m baoquant export-market-daily
```
- 指定类型（可逗号分隔）：
```
python -m baoquant export-market-daily --types stock,index
```
- 指定时间区间：
```
python -m baoquant export-market-daily --start 20240101 --end 20241001
```
- 限制导出数量（测试）：
```
python -m baoquant export-market-daily --limit 50
```
- 指定输出目录：
```
python -m baoquant export-market-daily --outdir d:\\data\\market_daily
```

输出位置：output/export_market_daily/（或自定义），文件名形如：
```
{code}_{start}_{end}.csv
```

## 调试与日志
- 为查看详细执行过程，加上 -v 开关：
```
python -m baoquant -v export-stocks --market all
```
- 日志会打印：解析后的日期、调用的接口、返回/过滤的行数、自动回退日期（如发生）、输出文件路径等信息。

## 注意
- BaoStock 的接口可能更新，请参考其官方文档。
- 在中国大陆环境可配置 pip 源镜像以提升安装速度。