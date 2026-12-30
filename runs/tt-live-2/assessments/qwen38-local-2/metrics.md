# train-ticket · 真实集群证据 · 521 条 GT

本轮可评分 521 条。本系统全部已确认且适用的标签共 521 条，同范围完整基准共 887 条。

[逐条判定](gt_status.md) · 真实部署版本经 live_versions.yaml 登记后计分。

|范围|口径|可评分|TP|FP|FN|Precision|Recall|F1|误判合规|覆盖率|备注|
|---|---|---|---|---|---|---|---|---|---|---|---|
|总计|sesora-compatible|521|147|156|106|0.4851|0.581|0.5288|19|0.6065||
|总计|labeled-only|521|147|45|106|0.7656|0.581|0.6607|19|0.6065||
|train-ticket|sesora-compatible|521|147|156|106|0.4851|0.581|0.5288|19|0.6065||
|train-ticket|labeled-only|521|147|45|106|0.7656|0.581|0.6607|19|0.6065||
|consistency|sesora-compatible|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|
|consistency|labeled-only|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|
|deployability|sesora-compatible|153|48|44|7|0.5217|0.8727|0.6531|0|0.366||
|deployability|labeled-only|153|48|2|7|0.96|0.8727|0.9143|0|0.366||
|observability|sesora-compatible|53|12|78|0|0.1333|1.0|0.2353|0|0.9434||
|observability|labeled-only|53|12|13|0|0.48|1.0|0.6486|0|0.9434||
|resilience|sesora-compatible|169|13|3|75|0.8125|0.1477|0.25|19|0.5858||
|resilience|labeled-only|169|13|2|75|0.8667|0.1477|0.2524|19|0.5858||
|scalability|sesora-compatible|146|74|31|24|0.7048|0.7551|0.7291|0|0.7603||
|scalability|labeled-only|146|74|28|24|0.7255|0.7551|0.74|0|0.7603||

备注中的指标分母为零，数值按兼容口径显示为 0。
