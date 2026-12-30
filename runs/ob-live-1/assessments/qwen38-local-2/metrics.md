# online-boutique · 真实集群证据 · 151 条 GT

本轮可评分 142 条。本系统全部已确认且适用的标签共 145 条，同范围完整基准共 887 条。

[逐条判定](gt_status.md) · 真实部署版本经 live_versions.yaml 登记后计分。

|范围|口径|可评分|TP|FP|FN|Precision|Recall|F1|误判合规|覆盖率|备注|
|---|---|---|---|---|---|---|---|---|---|---|---|
|总计|sesora-compatible|142|28|27|32|0.5091|0.4667|0.487|4|0.4718||
|总计|labeled-only|142|28|11|32|0.7179|0.4667|0.5657|4|0.4718||
|online-boutique|sesora-compatible|142|28|27|32|0.5091|0.4667|0.487|4|0.4718||
|online-boutique|labeled-only|142|28|11|32|0.7179|0.4667|0.5657|4|0.4718||
|consistency|sesora-compatible|5|0|0|0|0.0|0.0|0.0|0|0.4|无正例 precision recall f1|
|consistency|labeled-only|5|0|0|0|0.0|0.0|0.0|0|0.4|无正例 precision recall f1|
|deployability|sesora-compatible|44|2|15|3|0.1176|0.4|0.1818|0|0.2727||
|deployability|labeled-only|44|2|9|3|0.1818|0.4|0.25|0|0.2727||
|observability|sesora-compatible|16|6|12|3|0.3333|0.6667|0.4444|0|0.8125||
|observability|labeled-only|16|6|2|3|0.75|0.6667|0.7059|0|0.8125||
|resilience|sesora-compatible|43|3|0|20|1.0|0.1304|0.2308|4|0.3023||
|resilience|labeled-only|43|3|0|20|1.0|0.1304|0.2308|4|0.3023||
|scalability|sesora-compatible|34|17|0|6|1.0|0.7391|0.85|0|0.7941||
|scalability|labeled-only|34|17|0|6|1.0|0.7391|0.85|0|0.7941||
|traceability|sesora-compatible|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|
|traceability|labeled-only|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|

备注中的指标分母为零，数值按兼容口径显示为 0。
