# 系统成熟度（真实集群只读证据）

train-ticket · five-v1 · deepseek · combined

已执行 16 个 Chaos Mesh 故障场景，生效 16 个。固定计划，不使用实时 Judge 反馈。未生效场景 无

|维度|违例|运行违例|合规|未确认|未知|不适用|错误|适用覆盖|违例严重度|等级|
|---|---|---|---|---|---|---|---|---|---|---|
|resilience|36|15|114|45|132|173|0|150/327|{'high': 36}|未达 baseline 50|
|deployability|107|5|95|45|154|0|0|202/401|{'high': 68, 'medium': 34, 'low': 5}|未达 baseline 51|
|observability|28|0|43|20|59|50|0|71/150|{'high': 14, 'medium': 14}|advanced 2，baseline 2，未达 baseline 46|
|scalability|138|0|35|46|19|12|0|173/238|{'medium': 137, 'high': 1}|baseline 26，未达 baseline 24|
|consistency|0|0|0|0|6|144|0|0/6|{}|未达 baseline 2|
