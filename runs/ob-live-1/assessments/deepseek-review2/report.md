# 系统成熟度（真实集群只读证据）

online-boutique · five-v1 · deepseek · combined

已执行 8 个 Chaos Mesh 故障场景，生效 8 个。固定计划，不使用实时 Judge 反馈。未生效场景 无

|维度|违例|运行违例|合规|未确认|未知|不适用|错误|适用覆盖|违例严重度|等级|
|---|---|---|---|---|---|---|---|---|---|---|
|resilience|27|4|33|14|20|26|0|60/94|{'high': 25, 'critical': 2}|未达 baseline 12|
|deployability|18|0|28|12|35|4|0|46/93|{'high': 12, 'medium': 5, 'low': 1}|baseline 1，未达 baseline 12|
|observability|10|2|10|2|15|11|0|20/37|{'high': 5, 'medium': 5}|未达 baseline 11|
|scalability|22|0|21|3|7|7|0|43/53|{'medium': 22}|baseline 10，未达 baseline 2|
|consistency|0|0|0|0|9|27|0|0/9|{}|未达 baseline 3|
