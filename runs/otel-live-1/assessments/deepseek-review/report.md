# 系统成熟度（真实集群只读证据）

otel-demo-full · five-v1 · deepseek · combined

已执行 16 个 Chaos Mesh 故障场景，生效 14 个。固定计划，不使用实时 Judge 反馈。未生效场景 S10(INEFFECTIVE), S11(INEFFECTIVE)

|维度|违例|运行违例|合规|未确认|未知|不适用|错误|适用覆盖|违例严重度|等级|
|---|---|---|---|---|---|---|---|---|---|---|
|resilience|18|6|14|51|123|94|0|32/206|{'high': 14, 'medium': 2, 'critical': 2}|未达 baseline 30|
|deployability|49|0|21|22|109|40|0|70/201|{'high': 49}|未达 baseline 31|
|observability|8|6|22|11|24|55|0|30/65|{'high': 5, 'medium': 3}|baseline 6，未达 baseline 14|
|scalability|61|0|21|10|6|52|0|82/98|{'medium': 60, 'high': 1}|baseline 15，未达 baseline 15|
|consistency|0|0|0|0|13|77|0|0/13|{}|未达 baseline 5|
