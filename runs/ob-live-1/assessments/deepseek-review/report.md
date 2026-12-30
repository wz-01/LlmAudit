# 系统成熟度（真实集群只读证据）

online-boutique · five-v1 · deepseek · combined

已执行 8 个 Chaos Mesh 故障场景，生效 8 个。固定计划，不使用实时 Judge 反馈。未生效场景 无

|维度|违例|运行违例|合规|未确认|未知|不适用|错误|适用覆盖|违例严重度|等级|
|---|---|---|---|---|---|---|---|---|---|---|
|resilience|18|4|17|9|50|26|0|35/94|{'high': 16, 'critical': 2}|未达 baseline 12|
|deployability|2|0|31|11|49|4|0|33/93|{'high': 2}|未达 baseline 13|
|observability|5|1|13|10|9|11|0|18/37|{'high': 1, 'medium': 4}|baseline 5，未达 baseline 6|
|scalability|22|0|21|2|8|7|0|43/53|{'medium': 22}|baseline 10，未达 baseline 2|
|consistency|0|0|0|0|9|27|0|0/9|{}|未达 baseline 3|
