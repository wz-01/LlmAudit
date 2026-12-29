# train-ticket · 真实集群证据 · 521 条 GT

本轮可评分 521 条。本系统全部已确认且适用的标签共 521 条，同范围完整基准共 887 条。

[逐条判定](gt_status.md) · 真实部署版本经 live_versions.yaml 登记后计分。

|范围|口径|可评分|TP|FP|FN|Precision|Recall|F1|误判合规|覆盖率|备注|
|---|---|---|---|---|---|---|---|---|---|---|---|
|总计|sesora-compatible|521|189|120|64|0.6117|0.747|0.6726|19|0.7198||
|总计|labeled-only|521|189|52|64|0.7842|0.747|0.7652|19|0.7198||
|train-ticket|sesora-compatible|521|189|120|64|0.6117|0.747|0.6726|19|0.7198||
|train-ticket|labeled-only|521|189|52|64|0.7842|0.747|0.7652|19|0.7198||
|consistency|sesora-compatible|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|
|consistency|labeled-only|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|
|deployability|sesora-compatible|153|54|53|1|0.5047|0.9818|0.6667|0|0.719||
|deployability|labeled-only|153|54|7|1|0.8852|0.9818|0.931|0|0.719||
|observability|sesora-compatible|53|9|19|3|0.3214|0.75|0.45|0|0.8679||
|observability|labeled-only|53|9|0|3|1.0|0.75|0.8571|0|0.8679||
|resilience|sesora-compatible|169|28|8|60|0.7778|0.3182|0.4516|19|0.432||
|resilience|labeled-only|169|28|6|60|0.8235|0.3182|0.459|19|0.432||
|scalability|sesora-compatible|146|98|40|0|0.7101|1.0|0.8305|0|1.0||
|scalability|labeled-only|146|98|39|0|0.7153|1.0|0.834|0|1.0||

备注中的指标分母为零，数值按兼容口径显示为 0。
