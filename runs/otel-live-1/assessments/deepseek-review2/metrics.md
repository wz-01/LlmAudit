# otel-demo-full · 真实集群证据 · 246 条 GT

本轮可评分 224 条。本系统全部已确认且适用的标签共 227 条，同范围完整基准共 887 条。

[逐条判定](gt_status.md) · 真实部署版本经 live_versions.yaml 登记后计分。

|范围|口径|可评分|TP|FP|FN|Precision|Recall|F1|误判合规|覆盖率|备注|
|---|---|---|---|---|---|---|---|---|---|---|---|
|总计|sesora-compatible|224|122|70|13|0.6354|0.9037|0.7462|1|0.7455||
|总计|labeled-only|224|122|21|13|0.8531|0.9037|0.8777|1|0.7455||
|otel-demo-full|sesora-compatible|224|122|70|13|0.6354|0.9037|0.7462|1|0.7455||
|otel-demo-full|labeled-only|224|122|21|13|0.8531|0.9037|0.8777|1|0.7455||
|consistency|sesora-compatible|1|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1|
|consistency|labeled-only|1|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1|
|deployability|sesora-compatible|79|48|15|1|0.7619|0.9796|0.8571|0|0.6582||
|deployability|labeled-only|79|48|1|1|0.9796|0.9796|0.9796|0|0.6582||
|observability|sesora-compatible|19|3|17|2|0.15|0.6|0.24|1|0.9474||
|observability|labeled-only|19|3|1|2|0.75|0.6|0.6667|1|0.9474||
|resilience|sesora-compatible|63|11|32|10|0.2558|0.5238|0.3438|0|0.5556||
|resilience|labeled-only|63|11|18|10|0.3793|0.5238|0.44|0|0.5556||
|scalability|sesora-compatible|62|60|6|0|0.9091|1.0|0.9524|0|1.0||
|scalability|labeled-only|62|60|1|0|0.9836|1.0|0.9917|0|1.0||
|traceability|sesora-compatible|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|
|traceability|labeled-only|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|

备注中的指标分母为零，数值按兼容口径显示为 0。
