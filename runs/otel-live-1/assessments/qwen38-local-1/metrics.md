# otel-demo-full · 真实集群证据 · 246 条 GT

本轮可评分 224 条。本系统全部已确认且适用的标签共 227 条，同范围完整基准共 887 条。

[逐条判定](gt_status.md) · 真实部署版本经 live_versions.yaml 登记后计分。

|范围|口径|可评分|TP|FP|FN|Precision|Recall|F1|误判合规|覆盖率|备注|
|---|---|---|---|---|---|---|---|---|---|---|---|
|总计|sesora-compatible|224|102|65|33|0.6108|0.7556|0.6755|0|0.6071||
|总计|labeled-only|224|102|18|33|0.85|0.7556|0.8|0|0.6071||
|otel-demo-full|sesora-compatible|224|102|65|33|0.6108|0.7556|0.6755|0|0.6071||
|otel-demo-full|labeled-only|224|102|18|33|0.85|0.7556|0.8|0|0.6071||
|consistency|sesora-compatible|1|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1|
|consistency|labeled-only|1|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1|
|deployability|sesora-compatible|79|38|8|11|0.8261|0.7755|0.8|0|0.481||
|deployability|labeled-only|79|38|0|11|1.0|0.7755|0.8736|0|0.481||
|observability|sesora-compatible|19|4|32|1|0.1111|0.8|0.1951|0|0.8947||
|observability|labeled-only|19|4|5|1|0.4444|0.8|0.5714|0|0.8947||
|resilience|sesora-compatible|63|6|22|15|0.2143|0.2857|0.2449|0|0.3968||
|resilience|labeled-only|63|6|12|15|0.3333|0.2857|0.3077|0|0.3968||
|scalability|sesora-compatible|62|54|3|6|0.9474|0.9|0.9231|0|0.9032||
|scalability|labeled-only|62|54|1|6|0.9818|0.9|0.9391|0|0.9032||
|traceability|sesora-compatible|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|
|traceability|labeled-only|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|

备注中的指标分母为零，数值按兼容口径显示为 0。
