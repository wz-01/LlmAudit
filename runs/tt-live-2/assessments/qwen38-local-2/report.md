# 系统成熟度（真实集群证据）

train-ticket · five-v1 · local-vllm · combined

已执行 16 个 Chaos Mesh 故障场景，生效 16 个。固定计划，不使用实时 Judge 反馈。未生效场景 无

|维度|违例|运行违例|合规|未确认|未知|不适用|错误|适用覆盖|违例严重度|等级|
|---|---|---|---|---|---|---|---|---|---|---|
|resilience|16|12|217|37|48|173|9|233/327|{'high': 16}|未达 baseline 50|
|deployability|92|8|56|100|153|0|0|148/401|{'high': 59, 'medium': 32, 'low': 1}|未达 baseline 51|
|observability|90|0|25|27|8|50|0|115/150|{'high': 37, 'medium': 53}|未达 baseline 50|
|scalability|105|0|16|84|33|12|0|121/238|{'medium': 102, 'high': 3}|baseline 7，未达 baseline 43|
|consistency|0|0|0|0|6|144|0|0/6|{}|未达 baseline 2|
