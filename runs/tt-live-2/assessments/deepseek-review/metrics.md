# train-ticket · 真实集群只读证据 · 521 条 GT

本轮可评分 521 条。本系统全部已确认且适用的标签共 521 条，同范围完整基准共 887 条。

[逐条判定](gt_status.md) · 真实部署版本经 live_versions.yaml 登记后计分。

|范围|口径|可评分|TP|FP|FN|Precision|Recall|F1|误判合规|覆盖率|备注|
|---|---|---|---|---|---|---|---|---|---|---|---|
|总计|sesora-compatible|521|190|0|63|1.0|0.751|0.8578|0|0.6084||
|总计|labeled-only|521|190|0|63|1.0|0.751|0.8578|0|0.6084||
|train-ticket|sesora-compatible|521|190|0|63|1.0|0.751|0.8578|0|0.6084||
|train-ticket|labeled-only|521|190|0|63|1.0|0.751|0.8578|0|0.6084||
|consistency|sesora-compatible|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|
|consistency|labeled-only|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|
|deployability|sesora-compatible|153|54|0|1|1.0|0.9818|0.9908|0|0.6536||
|deployability|labeled-only|153|54|0|1|1.0|0.9818|0.9908|0|0.6536||
|observability|sesora-compatible|53|9|0|3|1.0|0.75|0.8571|0|0.9434||
|observability|labeled-only|53|9|0|3|1.0|0.75|0.8571|0|0.9434||
|resilience|sesora-compatible|169|29|0|59|1.0|0.3295|0.4957|0|0.1716||
|resilience|labeled-only|169|29|0|59|1.0|0.3295|0.4957|0|0.1716||
|scalability|sesora-compatible|146|98|0|0|1.0|1.0|1.0|0|0.9452||
|scalability|labeled-only|146|98|0|0|1.0|1.0|1.0|0|0.9452||

备注中的指标分母为零，数值按兼容口径显示为 0。
