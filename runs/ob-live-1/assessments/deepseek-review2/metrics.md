# online-boutique · 真实集群证据 · 151 条 GT

本轮可评分 142 条。本系统全部已确认且适用的标签共 145 条，同范围完整基准共 887 条。

[逐条判定](gt_status.md) · 真实部署版本经 live_versions.yaml 登记后计分。

|范围|口径|可评分|TP|FP|FN|Precision|Recall|F1|误判合规|覆盖率|备注|
|---|---|---|---|---|---|---|---|---|---|---|---|
|总计|sesora-compatible|142|45|32|15|0.5844|0.75|0.6569|1|0.6901||
|总计|labeled-only|142|45|17|15|0.7258|0.75|0.7377|1|0.6901||
|online-boutique|sesora-compatible|142|45|32|15|0.5844|0.75|0.6569|1|0.6901||
|online-boutique|labeled-only|142|45|17|15|0.7258|0.75|0.7377|1|0.6901||
|consistency|sesora-compatible|5|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1|
|consistency|labeled-only|5|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1|
|deployability|sesora-compatible|44|2|16|3|0.1111|0.4|0.1739|0|0.6136||
|deployability|labeled-only|44|2|13|3|0.1333|0.4|0.2|0|0.6136||
|observability|sesora-compatible|16|5|5|4|0.5|0.5556|0.5263|0|0.75||
|observability|labeled-only|16|5|0|4|1.0|0.5556|0.7143|0|0.75||
|resilience|sesora-compatible|43|16|11|7|0.5926|0.6957|0.64|1|0.6279||
|resilience|labeled-only|43|16|4|7|0.8|0.6957|0.7442|1|0.6279||
|scalability|sesora-compatible|34|22|0|1|1.0|0.9565|0.9778|0|0.9412||
|scalability|labeled-only|34|22|0|1|1.0|0.9565|0.9778|0|0.9412||
|traceability|sesora-compatible|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|
|traceability|labeled-only|0|0|0|0|0.0|0.0|0.0|0|0.0|无正例 precision recall f1 coverage_of_gt|

备注中的指标分母为零，数值按兼容口径显示为 0。
