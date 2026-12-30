# online-boutique · 真实集群只读证据 · 151 条 GT

本轮可评分 142 条。本系统全部已确认且适用的标签共 145 条，同范围完整基准共 887 条。

[逐条判定](gt_status.md) · 真实部署版本经 live_versions.yaml 登记后计分。

|范围|口径|可评分|TP|FP|FN|Precision|Recall|F1|误判合规|覆盖率|备注|
|---|---|---|---|---|---|---|---|---|---|---|---|
|总计|sesora-compatible|142|46|1|14|0.9787|0.7667|0.8598|0|0.6901||
|总计|labeled-only|142|46|0|14|1.0|0.7667|0.8679|0|0.6901||
|online-boutique|sesora-compatible|142|46|1|14|0.9787|0.7667|0.8598|0|0.6901||
|online-boutique|labeled-only|142|46|0|14|1.0|0.7667|0.8679|0|0.6901||
|consistency|sesora-compatible|5|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1|
|consistency|labeled-only|5|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1|
|deployability|sesora-compatible|44|2|0|3|1.0|0.4|0.5714|0|0.5455||
|deployability|labeled-only|44|2|0|3|1.0|0.4|0.5714|0|0.5455||
|observability|sesora-compatible|16|4|1|5|0.8|0.4444|0.5714|0|0.6875||
|observability|labeled-only|16|4|0|5|1.0|0.4444|0.6154|0|0.6875||
|resilience|sesora-compatible|43|18|0|5|1.0|0.7826|0.878|0|0.7209||
|resilience|labeled-only|43|18|0|5|1.0|0.7826|0.878|0|0.7209||
|scalability|sesora-compatible|34|22|0|1|1.0|0.9565|0.9778|0|0.9412||
|scalability|labeled-only|34|22|0|1|1.0|0.9565|0.9778|0|0.9412||
|traceability|sesora-compatible|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|
|traceability|labeled-only|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|

备注中的指标分母为零，数值按兼容口径显示为 0。
