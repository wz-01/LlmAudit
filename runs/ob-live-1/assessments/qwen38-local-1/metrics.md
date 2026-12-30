# online-boutique · 真实集群证据 · 151 条 GT

本轮可评分 142 条。本系统全部已确认且适用的标签共 145 条，同范围完整基准共 887 条。

[逐条判定](gt_status.md) · 真实部署版本经 live_versions.yaml 登记后计分。

|范围|口径|可评分|TP|FP|FN|Precision|Recall|F1|误判合规|覆盖率|备注|
|---|---|---|---|---|---|---|---|---|---|---|---|
|总计|sesora-compatible|142|29|26|31|0.5273|0.4833|0.5043|6|0.493||
|总计|labeled-only|142|29|11|31|0.725|0.4833|0.58|6|0.493||
|online-boutique|sesora-compatible|142|29|26|31|0.5273|0.4833|0.5043|6|0.493||
|online-boutique|labeled-only|142|29|11|31|0.725|0.4833|0.58|6|0.493||
|consistency|sesora-compatible|5|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1|
|consistency|labeled-only|5|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1|
|deployability|sesora-compatible|44|3|19|2|0.1364|0.6|0.2222|0|0.3409||
|deployability|labeled-only|44|3|10|2|0.2308|0.6|0.3333|0|0.3409||
|observability|sesora-compatible|16|6|6|3|0.5|0.6667|0.5714|0|0.75||
|observability|labeled-only|16|6|0|3|1.0|0.6667|0.8|0|0.75||
|resilience|sesora-compatible|43|4|1|19|0.8|0.1739|0.2857|6|0.3953||
|resilience|labeled-only|43|4|1|19|0.8|0.1739|0.2857|6|0.3953||
|scalability|sesora-compatible|34|16|0|7|1.0|0.6957|0.8205|0|0.7647||
|scalability|labeled-only|34|16|0|7|1.0|0.6957|0.8205|0|0.7647||
|traceability|sesora-compatible|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|
|traceability|labeled-only|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|

备注中的指标分母为零，数值按兼容口径显示为 0。
