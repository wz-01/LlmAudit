# 系统成熟度（真实集群证据）

otel-demo-full · five-v1 · local-vllm · combined

已执行 16 个 Chaos Mesh 故障场景，生效 14 个。固定计划，不使用实时 Judge 反馈。未生效场景 S10(INEFFECTIVE), S11(INEFFECTIVE)

|维度|违例|运行违例|合规|未确认|未知|不适用|错误|适用覆盖|违例严重度|等级|
|---|---|---|---|---|---|---|---|---|---|---|
|resilience|31|8|50|18|80|94|27|81/206|{'high': 27, 'medium': 2, 'critical': 2}|未达 baseline 30|
|deployability|38|0|32|38|93|40|0|70/201|{'high': 33, 'medium': 4, 'low': 1}|baseline 1，未达 baseline 30|
|observability|28|6|12|18|7|55|0|40/65|{'high': 13, 'medium': 15}|baseline 1，未达 baseline 19|
|scalability|60|0|13|21|4|52|0|73/98|{'medium': 58, 'high': 2}|baseline 12，未达 baseline 18|
|consistency|0|0|0|0|13|77|0|0/13|{}|未达 baseline 5|
