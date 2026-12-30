# 系统成熟度（真实集群证据）

online-boutique · five-v1 · local-vllm · combined

已执行 8 个 Chaos Mesh 故障场景，生效 8 个。固定计划，不使用实时 Judge 反馈。未生效场景 无

|维度|违例|运行违例|合规|未确认|未知|不适用|错误|适用覆盖|违例严重度|等级|
|---|---|---|---|---|---|---|---|---|---|---|
|resilience|5|2|41|16|32|26|0|46/94|{'high': 4, 'medium': 1}|未达 baseline 12|
|deployability|22|0|22|24|25|4|0|44/93|{'high': 11, 'medium': 11}|未达 baseline 13|
|observability|12|3|7|14|4|11|0|19/37|{'high': 5, 'medium': 7}|未达 baseline 11|
|scalability|16|0|20|10|7|7|0|36/53|{'medium': 16}|baseline 9，未达 baseline 3|
|consistency|0|0|0|0|9|27|0|0/9|{}|未达 baseline 3|
