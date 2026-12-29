# 系统成熟度（真实集群只读证据）

otel-demo-full · five-v1 · deepseek · combined

已执行 16 个 Chaos Mesh 故障场景，生效 14 个。固定计划，不使用实时 Judge 反馈。未生效场景 S10(INEFFECTIVE), S11(INEFFECTIVE)

|维度|违例|运行违例|合规|未确认|未知|不适用|错误|适用覆盖|违例严重度|等级|
|---|---|---|---|---|---|---|---|---|---|---|
|resilience|43|9|65|19|79|94|0|108/206|{'high': 39, 'medium': 2, 'critical': 2}|未达 baseline 30|
|deployability|63|0|28|17|93|40|0|91/201|{'high': 51, 'medium': 10, 'low': 2}|未达 baseline 31|
|observability|20|7|17|5|23|55|0|37/65|{'high': 10, 'medium': 10}|baseline 3，未达 baseline 17|
|scalability|66|0|16|3|13|52|0|82/98|{'medium': 64, 'high': 2}|baseline 14，未达 baseline 16|
|consistency|0|0|0|0|13|77|0|0/13|{}|未达 baseline 5|
