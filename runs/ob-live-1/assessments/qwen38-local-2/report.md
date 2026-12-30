# 系统成熟度（真实集群证据）

online-boutique · five-v1 · local-vllm · combined

已执行 8 个 Chaos Mesh 故障场景，生效 8 个。固定计划，不使用实时 Judge 反馈。未生效场景 无

|维度|违例|运行违例|合规|未确认|未知|不适用|错误|适用覆盖|违例严重度|等级|
|---|---|---|---|---|---|---|---|---|---|---|
|resilience|3|3|38|21|32|26|0|41/94|{'high': 2, 'critical': 1}|未达 baseline 12|
|deployability|17|0|21|23|32|4|0|38/93|{'high': 11, 'medium': 6}|未达 baseline 13|
|observability|18|3|6|7|6|11|0|24/37|{'high': 7, 'medium': 11}|未达 baseline 11|
|scalability|17|0|20|10|6|7|0|37/53|{'medium': 17}|baseline 9，未达 baseline 3|
|consistency|0|0|6|0|3|27|0|6/9|{}|baseline 2，未达 baseline 1|
