# otel-demo-full · 真实集群只读证据 · 246 条 GT

本轮可评分 224 条。本系统全部已确认且适用的标签共 227 条，同范围完整基准共 887 条。

[逐条判定](gt_status.md) · 真实部署版本经 live_versions.yaml 登记后计分。

|范围|口径|可评分|TP|FP|FN|Precision|Recall|F1|误判合规|覆盖率|备注|
|---|---|---|---|---|---|---|---|---|---|---|---|
|总计|sesora-compatible|224|127|9|8|0.9338|0.9407|0.9373|0|0.6875||
|总计|labeled-only|224|127|1|8|0.9922|0.9407|0.9658|0|0.6875||
|otel-demo-full|sesora-compatible|224|127|9|8|0.9338|0.9407|0.9373|0|0.6875||
|otel-demo-full|labeled-only|224|127|1|8|0.9922|0.9407|0.9658|0|0.6875||
|consistency|sesora-compatible|1|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1|
|consistency|labeled-only|1|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1|
|deployability|sesora-compatible|79|49|0|0|1.0|1.0|1.0|0|0.6203||
|deployability|labeled-only|79|49|0|0|1.0|1.0|1.0|0|0.6203||
|observability|sesora-compatible|19|3|5|2|0.375|0.6|0.4615|0|0.8421||
|observability|labeled-only|19|3|0|2|1.0|0.6|0.75|0|0.8421||
|resilience|sesora-compatible|63|15|3|6|0.8333|0.7143|0.7692|0|0.4286||
|resilience|labeled-only|63|15|1|6|0.9375|0.7143|0.8108|0|0.4286||
|scalability|sesora-compatible|62|60|1|0|0.9836|1.0|0.9917|0|1.0||
|scalability|labeled-only|62|60|0|0|1.0|1.0|1.0|0|1.0||
|traceability|sesora-compatible|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|
|traceability|labeled-only|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|

备注中的指标分母为零，数值按兼容口径显示为 0。
