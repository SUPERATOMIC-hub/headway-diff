# Headway Diff 公交时刻表对比

[English](README.md) · [对比报告示例](docs/review.md) · [参与开发](CONTRIBUTING.md)

同一车站改了时刻表，乘客要多等多久？本工具按运营日、线路、站点和方向对比两个版本，列出新增或消失的发车时刻、首末班变化和过长的发车间隔。使用 Python 3.10 或更高版本，无需安装第三方运行库。

![模拟时刻表对比。08:10 至 08:40 出现 30 分钟间隔。](docs/timeline.svg)

## 运行示例

在项目根目录打开终端。Windows 可以把下面的 `python` 换成 `py -3`。

```sh
python -m headway_diff examples/before.csv examples/after.csv --lang zh
python -m headway_diff examples/before.csv examples/after.csv --format html --lang zh -o report.html
```

用浏览器打开生成的 `report.html`，点开发车时刻明细即可逐项核对。输出文件已存在时，请换一个新文件名。

示例全部使用模拟数据。新表去掉了 08:20、08:30 和 09:00，增加了 08:45。

| 指标 | 旧表 | 新表 |
| --- | ---: | ---: |
| 发车班次 | 13 | 11 |
| 末班 | 09:00 | 08:50 |
| 最大间隔 | 10 分钟 | 30 分钟 |
| 预计候车时间 | 5 分钟 | 7.5 分钟 |

## 换成自己的数据

**CSV 文件**需要先筛选到同一运营日、线路、站点和方向。将两份数据保存成 UTF-8 编码、扩展名为 `.csv` 的文件。首行包含 `departure_time` 列，每行记录一次发车。保留重复时刻。只含表头表示当天没有班次。

```csv
departure_time
23:55:00
24:05:00
24:15:00
```

**GTFS 文件**可以使用 ZIP 压缩包或解压后的目录。数据表应位于根目录。请按实际数据替换日期和各项编号。

```sh
python -m headway_diff old.zip new.zip --date 2026-01-05 --route 17 --stop A --direction 0 --max-gap 20 --format html --lang zh -o result.html
```

- `--route` 取 `route_id`，`--stop` 取 `stop_id`。同一站点有多个方向时，用 `--direction` 选 0 或 1。如果源数据没有方向编号，请自行确认站点只有一个方向，并省略该参数。
- 先按日历选取班次，再处理临时增开和停运。同一运营日跨过午夜后，次日 00:05 应写作 24:05:00。
- 环线多次经过同一站会分别统计。禁止上车的记录会跳过。遇到按频率发车的模板、需预约的上车方式或选中站点缺少发车时刻时，会报错提示。仅使用可信的固定时刻表。
- 两版的线路和站点编号应保持一致，所选日期应在两份数据的覆盖范围内。共用相同编号的支线会合并统计。旧时刻消失也可能是调时或编号变化，不能直接认定发生实际取消。

## 指标和退出码

默认把超过 15 分钟的间隔列入报告，可用 `--max-gap` 调整。若新间隔内部存在旧表发车时刻，且新间隔长于与其有交集的所有旧表正间隔，才会标为间隔变长。已有长间隔附近的调时可能不触发此规则。

预计候车时间按各自首末班之间乘客均匀到站计算。将每段间隔的平方求和，再除以总时长的两倍。首末班重合时不估算。该结果无法反映实际客流集中到站、车辆晚点或满载情况。

默认成功返回 0。加 `--fail-on-regression` 后，若出现服务消失、首班推迟、末班提前、班次减少、超限间隔变长或同时发车增多，程序返回 1。两份表都没有班次、输入错误或执行错误返回 2。

## 用 ChatGPT 或 Codex 复核

```sh
python -m headway_diff examples/before.csv examples/after.csv --lang zh --format prompt
```

这条命令只在本地生成可复制的提示词，不需要密钥。提示词包含计数、时长和复核标记，不含原表、线路编号、文件路径和具体发车时刻。检查后可粘贴到 ChatGPT 或 Codex。

只有显式选择 `--format ai` 才会联网调用 GPT‑6.3 Astra。需要另外配置环境变量 `OPENAI_API_KEY`，具有相应模型权限，可能产生 API 费用。请勿把密钥写进源码或提交到仓库。模型解读仅供参考，复核规则始终由本地计算决定。

运行 `python -m unittest discover -s tests -v` 可离线执行全部测试。项目采用 [MIT 许可证](LICENSE)。
