# 系统成熟度（真实集群只读证据）

train-ticket · five-v1 · deepseek · combined

已执行 16 个 Chaos Mesh 故障场景，生效 16 个。固定计划，不使用实时 Judge 反馈。未生效场景 无

|维度|违例|运行违例|合规|未确认|未知|不适用|错误|适用覆盖|违例严重度|等级|
|---|---|---|---|---|---|---|---|---|---|---|
|resilience|29|16|0|57|241|173|0|29/327|{'high': 29}|未达 baseline 50|
|deployability|54|0|93|68|186|0|0|147/401|{'high': 54}|未达 baseline 51|
|observability|9|0|82|11|48|50|0|91/150|{'medium': 9}|baseline 41，未达 baseline 9|
|scalability|98|0|86|13|41|12|0|184/238|{'medium': 98}|baseline 46，未达 baseline 4|
|consistency|0|0|0|3|3|144|0|0/6|{}|未达 baseline 2|
