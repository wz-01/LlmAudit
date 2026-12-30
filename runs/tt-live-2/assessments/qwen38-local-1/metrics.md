# train-ticket · 真实集群证据 · 521 条 GT

本轮可评分 521 条。本系统全部已确认且适用的标签共 521 条，同范围完整基准共 887 条。

[逐条判定](gt_status.md) · 真实部署版本经 live_versions.yaml 登记后计分。

|范围|口径|可评分|TP|FP|FN|Precision|Recall|F1|误判合规|覆盖率|备注|
|---|---|---|---|---|---|---|---|---|---|---|---|
|总计|sesora-compatible|521|145|158|108|0.4785|0.5731|0.5216|24|0.6276||
|总计|labeled-only|521|145|48|108|0.7513|0.5731|0.6502|24|0.6276||
|train-ticket|sesora-compatible|521|145|158|108|0.4785|0.5731|0.5216|24|0.6276||
|train-ticket|labeled-only|521|145|48|108|0.7513|0.5731|0.6502|24|0.6276||
|consistency|sesora-compatible|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|
|consistency|labeled-only|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|
|deployability|sesora-compatible|153|46|41|9|0.5287|0.8364|0.6479|1|0.3725||
|deployability|labeled-only|153|46|0|9|1.0|0.8364|0.9109|1|0.3725||
|observability|sesora-compatible|53|12|79|0|0.1319|1.0|0.233|0|0.8868||
|observability|labeled-only|53|12|13|0|0.48|1.0|0.6486|0|0.8868||
|resilience|sesora-compatible|169|11|5|77|0.6875|0.125|0.2115|22|0.6272||
|resilience|labeled-only|169|11|3|77|0.7857|0.125|0.2157|22|0.6272||
|scalability|sesora-compatible|146|76|33|22|0.6972|0.7755|0.7343|1|0.8014||
|scalability|labeled-only|146|76|32|22|0.7037|0.7755|0.7379|1|0.8014||

备注中的指标分母为零，数值按兼容口径显示为 0。
