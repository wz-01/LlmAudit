# otel-demo-full · 真实集群证据 · 246 条 GT

本轮可评分 224 条。本系统全部已确认且适用的标签共 227 条，同范围完整基准共 887 条。

[逐条判定](gt_status.md) · 真实部署版本经 live_versions.yaml 登记后计分。

|范围|口径|可评分|TP|FP|FN|Precision|Recall|F1|误判合规|覆盖率|备注|
|---|---|---|---|---|---|---|---|---|---|---|---|
|总计|sesora-compatible|224|96|61|39|0.6115|0.7111|0.6575|1|0.5893||
|总计|labeled-only|224|96|19|39|0.8348|0.7111|0.768|1|0.5893||
|otel-demo-full|sesora-compatible|224|96|61|39|0.6115|0.7111|0.6575|1|0.5893||
|otel-demo-full|labeled-only|224|96|19|39|0.8348|0.7111|0.768|1|0.5893||
|consistency|sesora-compatible|1|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1|
|consistency|labeled-only|1|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1|
|deployability|sesora-compatible|79|31|7|18|0.8158|0.6327|0.7126|1|0.4051||
|deployability|labeled-only|79|31|0|18|1.0|0.6327|0.775|1|0.4051||
|observability|sesora-compatible|19|4|24|1|0.1429|0.8|0.2424|0|0.9474||
|observability|labeled-only|19|4|3|1|0.5714|0.8|0.6667|0|0.9474||
|resilience|sesora-compatible|63|7|24|14|0.2258|0.3333|0.2692|0|0.4127||
|resilience|labeled-only|63|7|15|14|0.3182|0.3333|0.3256|0|0.4127||
|scalability|sesora-compatible|62|54|6|6|0.9|0.9|0.9|0|0.9032||
|scalability|labeled-only|62|54|1|6|0.9818|0.9|0.9391|0|0.9032||
|traceability|sesora-compatible|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|
|traceability|labeled-only|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|

备注中的指标分母为零，数值按兼容口径显示为 0。
