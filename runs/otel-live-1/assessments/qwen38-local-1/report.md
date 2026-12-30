# 系统成熟度（真实集群证据）

otel-demo-full · five-v1 · local-vllm · combined

已执行 16 个 Chaos Mesh 故障场景，生效 14 个。固定计划，不使用实时 Judge 反馈。未生效场景 S10(INEFFECTIVE), S11(INEFFECTIVE)

|维度|违例|运行违例|合规|未确认|未知|不适用|错误|适用覆盖|违例严重度|等级|
|---|---|---|---|---|---|---|---|---|---|---|
|resilience|30|7|54|32|81|94|9|84/206|{'high': 27, 'medium': 2, 'critical': 1}|未达 baseline 30|
|deployability|46|0|33|30|92|40|0|79/201|{'high': 40, 'medium': 6}|未达 baseline 31|
|observability|36|7|9|17|3|55|0|45/65|{'high': 15, 'medium': 21}|baseline 1，未达 baseline 19|
|scalability|57|0|11|20|10|52|0|68/98|{'medium': 57}|baseline 10，未达 baseline 20|
|consistency|0|0|3|0|10|77|0|3/13|{}|baseline 1，未达 baseline 4|
