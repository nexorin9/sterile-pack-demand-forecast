# 手术室无菌包需求预测器

## 项目简介

手术室无菌包需求预测器 — 基于次日手术排程和历史 CSSD 消耗数据，预测各科室所需无菌包数量，输出 Ledger 式预测清单和打印机回执，供供应室和手术室双向确认，减少紧急调用和过期浪费。

## 功能特性

- **智能预测**：基于指数平滑算法，结合历史消耗数据预测次日无菌包需求
- **Ledger 清单**：科室×包类型对照表，含预测量、95% 置信区间、库存预警
- **打印机回执**：支持 80mm 热敏打印机回执和 A5 PDF 双格式
- **历史对比**：预测量与上周同期实际消耗对比分析
- **置信区间可视化**：Chart.js 图表展示预测不确定性
- **CLI + Web 双入口**：命令行批处理和浏览器交互两种使用方式

## 技术栈

- Python 3.10+
- pandas / statsmodels（数据分析与时间序列预测）
- Click（CLI 框架）
- Flask + Jinja2（Web 界面）
- ReportLab（PDF 生成）
- Chart.js（可视化）

## 安装

### 环境要求

- Python 3.10 或更高版本
- Windows/Linux/macOS 均可运行

### 安装步骤

1. 克隆项目后，进入项目目录：
```bash
cd sterile-pack-demand-forecast
```

2. （推荐）创建虚拟环境：
```bash
python -m venv venv
# Windows 激活：
venv\Scripts\activate
# Linux/macOS 激活：
source venv/bin/activate
```

3. 安装依赖：
```bash
pip install -r requirements.txt
```

4. 验证安装：
```bash
python -c "import pandas, statsmodels, click, flask; print('依赖安装成功')"
```

## CLI 用法

### predict 命令 — 执行预测

```bash
python -m src.cli predict \
  --schedule data/surgery_schedule.csv \
  --history data/cssd_history.csv \
  --output output/
```

**参数说明：**
- `--schedule / -s`：手术排程 CSV 文件路径（必需）
- `--history / -H`：CSSD 历史消耗 CSV 文件路径（必需）
- `--output / -o`：输出目录路径，预测结果将保存到此目录（必需）
- `--threshold / -t`：库存预警阈值，默认为 0.8（可选）

**输出文件：**
- `predictions_detailed.csv`：每条预测的详细信息（科室、包类型、预测量、置信区间等）
- `ledger.csv`：Ledger 格式的预测清单（与 CLI 输出一致）

### receipt 命令 — 生成回执

```bash
python -m src.cli receipt \
  --date 2026-04-14 \
  --schedule data/surgery_schedule.csv \
  --history data/cssd_history.csv \
  --output output/receipt_2026-04-14.pdf
```

**参数说明：**
- `--date / -d`：预测日期，格式为 YYYY-MM-DD（必需）
- `--schedule / -s`：手术排程 CSV 文件路径（必需）
- `--history / -H`：CSSD 历史消耗 CSV 文件路径（必需）
- `--output / -o`：输出 PDF 文件路径（必需）
- `--threshold / -t`：库存预警阈值，默认为 0.8（可选）

**输出文件：**
- PDF 格式的回执单，包含预测清单和双方签字栏

### 查看帮助

```bash
# 查看 CLI 主帮助
python -m src.cli --help

# 查看 predict 命令帮助
python -m src.cli predict --help

# 查看 receipt 命令帮助
python -m src.cli receipt --help
```

## Web 界面

### 启动 Web 服务器

```bash
python -m src.app
```

服务器启动后，访问 http://127.0.0.1:5000/

### Web 功能说明

**预测首页（/）**
1. 上传手术排程 CSV 文件
2. 上传 CSSD 历史消耗 CSV 文件
3. 调整预测阈值（默认 0.8，即库存预警线为 80%）
4. 点击「执行预测」按钮
5. 查看预测结果表格，可按科室筛选
6. 点击「生成回执 PDF」下载 PDF 回执

**回执预览页（/receipt/YYYY-MM-DD）**
- 查看指定日期的预测回执
- 支持打印（浏览器打印功能）
- 支持下载 PDF

### API 接口

| 接口 | 方法 | 说明 |
|------|------|------|
| `/` | GET | 预测首页 |
| `/predict` | POST | 执行预测，返回 JSON |
| `/receipt/<date>` | GET | 回执预览页面 |
| `/receipt/<date>/pdf` | GET | 下载回执 PDF |

## 输入数据格式

### 手术排程 CSV（surgery_schedule.csv）

| 字段 | 类型 | 说明 | 示例 |
|------|------|------|------|
| 日期 | 日期 | 手术日期，格式 YYYY-MM-DD | 2026-04-14 |
| 科室 | 文本 | 科室名称 | 骨科、普外科、泌尿外科 |
| 手术室 | 文本 | 手术室编号 | OR1、OR2、OR3 |
| 手术类型 | 文本 | 手术类型（按专科分类） | 骨折内固定、阑尾切除、膀胱镜检查 |
| 主刀 | 文本 | 主刀医生姓名 | 张主任、李医生 |
| 预计时长 | 数值 | 预计手术时长（小时） | 2.5、1.5、3.0 |
| 备注 | 文本 | 备注信息（可为空） | 腹腔镜、备血 |

**示例数据：**
```csv
日期,科室,手术室,手术类型,主刀,预计时长,备注
2026-04-14,骨科,OR1,骨折内固定术,张主任,2.5,备血
2026-04-14,普外科,OR2,腹腔镜阑尾切除,李医生,1.5,腹腔镜
2026-04-14,泌尿外科,OR3,膀胱镜检查,王主任,1.0,
```

### CSSD 历史消耗 CSV（cssd_history.csv）

| 字段 | 类型 | 说明 | 示例 |
|------|------|------|------|
| 日期 | 日期 | 消耗日期，格式 YYYY-MM-DD | 2026-04-13 |
| 科室 | 文本 | 科室名称 | 骨科、普外科 |
| 手术类型 | 文本 | 关联手术类型 | 骨折内固定、阑尾切除 |
| 无菌包类型 | 文本 | 包类型名称 | 手术器械包、骨科专用器械包 |
| 消耗数量 | 整数 | 消耗数量 | 5、12、8 |

**示例数据：**
```csv
日期,科室,手术类型,无菌包类型,消耗数量
2026-04-13,骨科,骨折内固定术,手术器械包,8
2026-04-13,骨科,骨折内固定术,骨科专用器械包,12
2026-04-13,普外科,阑尾切除术,腹腔镜器械包,5
```

## 项目结构

```
sterile-pack-demand-forecast/
├── README.md
├── .gitignore
├── requirements.txt
├── buymeacoffee.png
├── data/
│   ├── surgery_schedule.csv   # 示例手术排程（26条记录）
│   └── cssd_history.csv       # 示例历史消耗（1180条记录，90天）
├── templates/
│   ├── base.html              # Bootstrap 基础布局
│   ├── index.html              # 预测首页
│   ├── receipt.html            # 回执预览页
│   └── small_chart.html        # Chart.js 置信区间图表
├── src/
│   ├── __init__.py
│   ├── cli.py                  # Click CLI 入口
│   ├── app.py                  # Flask Web 服务器
│   ├── config.py               # 配置参数
│   ├── surgery_parser.py       # 手术排程解析
│   ├── cssd_history.py          # CSSD 历史数据加载
│   ├── consumption_rate.py      # 消耗率计算
│   ├── forecast_engine.py       # 时间序列预测引擎
│   ├── ledger_output.py        # Ledger 表格格式化
│   ├── receipt_formatter.py     # 打印机回执格式化
│   ├── pdf_receipt.py          # PDF 回执生成
│   └── validators.py           # 数据验证
└── tests/
    ├── __init__.py
    ├── test_parsers.py         # 解析模块单元测试
    ├── test_forecast_engine.py  # 预测引擎单元测试
    ├── test_output.py           # 输出格式化单元测试
    └── test_integration.py      # 集成测试
```

## 示例输出

### CLI Ledger 输出示例

执行预测后，CLI 会输出格式化的预测清单：

```
供应室无菌包需求预测 Ledger
预测日期：2026-04-14
生成时间：2026-04-13 18:30

【骨科】
包类型                    预测量    95%CI        库存  占用率  预警
------------------------------------------------------------------------
手术器械包                  8.5    [6.2, 10.8]   9   94.4%   ⚠️
骨科专用器械包             12.0    [9.5, 14.5]  15   80.0%   ⚠️
关节镜器械包                3.2    [2.0,  4.4]   8   40.0%

【普外科】
包类型                    预测量    95%CI        库存  占用率  预警
------------------------------------------------------------------------
手术器械包                  6.8    [4.5,  9.1]  12   56.7%
腹腔镜器械包                4.5    [3.0,  6.0]  10   45.0%
...

------------------------------------------------------------------------
汇总：总预测条目 176 条，涉及 8 个科室，总预测量 823.18
⚠️ 预警：骨科/手术器械包 (94.4%)、骨科/骨科专用器械包 (80.0%)、...
```

### PDF 回执示例

PDF 回执包含：
- 页眉：供应室无菌包需求预测单 + 预测日期
- 按科室分组的预测表格（序号、科室、包类型、预测量、置信区间、确认栏）
- 每个科室后的双方签字确认栏（供应室确认人、手术室确认人）
- 页脚：备注说明

---

## 配置

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| DEFAULT_THRESHOLD | 0.8 | 库存预警阈值（80%） |
| CI_LEVEL | 0.95 | 置信区间水平 |
| HISTORY_DAYS | 90 | 历史数据天数 |
| DEFAULT_SMOOTHING_FACTOR | 0.3 | 指数平滑 alpha 值 |

## 适用场景

- 医院供应室（CSSD）无菌包备货计划
- 手术室与供应室双向确认
- 减少紧急调用和过期浪费
- 科室消耗统计与成本核算

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
