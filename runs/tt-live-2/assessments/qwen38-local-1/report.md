# 系统成熟度（真实集群证据）

train-ticket · five-v1 · local-vllm · combined

已执行 16 个 Chaos Mesh 故障场景，生效 16 个。固定计划，不使用实时 Judge 反馈。未生效场景 无

|维度|违例|运行违例|合规|未确认|未知|不适用|错误|适用覆盖|违例严重度|等级|
|---|---|---|---|---|---|---|---|---|---|---|
|resilience|16|11|241|44|26|173|0|257/327|{'high': 16}|未达 baseline 50|
|deployability|87|9|65|92|157|0|0|152/401|{'high': 53, 'medium': 31, 'low': 3}|未达 baseline 51|
|observability|91|0|22|27|10|50|0|113/150|{'high': 37, 'medium': 54}|未达 baseline 50|
|scalability|109|0|14|74|41|12|0|123/238|{'medium': 108, 'high': 1}|baseline 5，未达 baseline 45|
|consistency|0|0|0|0|6|144|0|0/6|{}|未达 baseline 2|
