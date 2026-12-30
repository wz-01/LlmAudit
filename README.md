# LlmAudit

LlmAudit 是一个**基于 LLM-as-a-Judge 的微服务成熟度评估**原型：先在真实 Kubernetes 集群上用 Chaos Mesh 注入受控故障并封存观测，再由大模型（DeepSeek）按契约对每个"服务 × 维度"给出成熟度判定，程序复核（Validator）只负责发现可疑结论并打回一次，最终结论以模型输出为准，最后与冻结的 Ground Truth（GT）逐条对照计分。

本目录只包含最新一版实验（评估号 `deepseek-review2`，模型 `deepseek-flash`）的代码与数据，已从开发仓库中移除模拟后端、变体套件、旧版判定方案和旧运行结果。另保留了上一版判定方案 `deepseek-review`（`task-review`：Validator 复算为准、issues 反馈修正 2 轮、双方缺证补证 1 轮）的代码实现与三系统实验结果，通过 `assess --judge-mode task-review` 启用；默认仍为 `task-judge-bounce`（`deepseek-review2`）。分支 `deepseek-review-r2e1-local` 在此基础之上支持本地 OpenAI 兼容端点（`CHAOSAUDIT_LLM_BASE_URL`），不设该变量时仍使用 DeepSeek 官方 API。

| 系统 | 运行 ID | 故障类型 | 场景数 / 生效数 |
|---|---|---|---|
| Online Boutique | `ob-live-1` | NetworkChaos 延迟 3000ms | 8 / 8 |
| otel-demo-full | `otel-live-1` | NetworkChaos 延迟 3000ms、丢包 60% | 16 / 14 |
| Train Ticket | `tt-live-2` | PodChaos pod-kill | 16 / 16 |

## 目录结构

```text
LlmAudit/
├── cli/                     命令行入口（preflight / inject / assess / recover）
├── profiles/                系统画像、契约、SLO、等级门槛、静态规则、集群写入边界
│   ├── contracts.yaml       30 条五维契约定义（含静态检查、验证动作、oracle 说明）
│   ├── levels.yaml          维度成熟度等级门槛（baseline / advanced）与打回次数
│   ├── live.yaml            集群身份、遥测入口、允许写入的三个命名空间
│   ├── rules.py             静态规则（第一层 Validator 的配置证据判定）
│   └── evidence.py          证据索引与依赖图
├── benchmarks/
│   ├── systems.yaml         三个系统的规范名与业务流
│   └── private/             冻结的 Ground Truth 与版本登记（计分器专用）
├── experiment/              真实集群实验端
│   ├── preflight.py         只读预检
│   ├── collect.py           配置快照与稳态观测采集
│   ├── live.py              计划生成（移植自 new-sesora 的候选生成与预算选择）
│   ├── inject_live.py       串行执行 Chaos Mesh 故障、三窗口观测、回收
│   ├── chaos.py             Chaos Mesh 对象生成、写入边界守卫与删除
│   ├── window.py            Prometheus / Jaeger 窗口指标
│   ├── recovery.py          运行锁、账本与恢复
│   └── sesora/              候选动作生成、安全控制、价值估计与停止策略
├── assessment/
│   ├── pipeline/            评估流水线：Initiator、Explorer、Validator、Report
│   │   ├── initiator.py     核验封存件，生成评估单元
│   │   ├── live.py          Explorer 取证 + 第一层 Validator 复算（oracle）
│   │   ├── review.py        Judge 调用、两层 Validator 复核与打回、最终结论
│   │   ├── report.py        维度成熟度报告
│   │   └── levels.py        等级门槛计分
│   ├── judge/               DeepSeek 任务级 Judge：提示词、脱敏、解析、重试
│   └── scoring/             独立计分：GT 对照、逐条明细与指标导出
├── tests/                   离线测试（不连接集群、不调用模型）
└── runs/                    最新一版实验的原始结果与观测切片
    ├── ob-live-1/
    ├── otel-live-1/
    └── tt-live-2/
```

每个 `runs/<run>/` 的组成：

```text
runs/<run>/
├── public/                  封存观测（评估端只读这里）
│   ├── manifest.json        系统、版本、场景、证据索引、配置摘要
│   ├── evidence.jsonl       微服务观测切片（每条证据一行）
│   └── seal.json            sha256 封存摘要
├── private/                 实验端原始记录
│   ├── plan.json            候选、选中场景、跳过原因
│   ├── results.json         每个场景的原始窗口测量
│   ├── execution.jsonl      执行日志
│   ├── ledger.jsonl         对象创建/删除账本
│   ├── objects/             写入集群的 Chaos Mesh 对象本地副本
│   ├── preflight.json       预检结果
│   └── baseline_unready.json 注入前未就绪的工作负载
├── recovery.json            恢复核对结果
└── assessments/deepseek-review2/   最新一版判定结果与计分
```

## 复现命令

### 环境

- Python 3.10+，仅依赖 PyYAML 6+；
- 可用的 kubeconfig，集群内安装 Chaos Mesh（NetworkChaos、PodChaos）；
- 遥测：`otel-demo-full` 命名空间下的 Prometheus 与 Jaeger（地址见 `profiles/live.yaml`，换集群时需同步修改其中的 `cluster.uid`、`cluster.server` 和遥测路径）；
- 环境变量 `DEEPSEEK_API_KEY`（只从环境读取，不落盘）。

```bash
cd LlmAudit
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .

export DEEPSEEK_API_KEY=你的密钥
export CHAOSAUDIT_KUBECONFIG=/绝对路径/kubeconfig
# 可选：评估并发数（默认 8）；运行目录（默认当前目录下的 runs/）
export CHAOSAUDIT_JUDGE_WORKERS=6
# export CHAOSAUDIT_RUNS=/绝对路径/runs
```

### 单个系统的完整流程

```bash
# 1. 只读预检：集群身份、Chaos Mesh 残留、工作负载就绪、遥测
llmaudit preflight --system online-boutique

# 2. 采集配置与稳态观测，生成计划并执行故障注入（省略 --execute 时只读，不写集群）
llmaudit inject --system online-boutique --suite pilot-v1 --run ob-live-1 --execute

# 3. LLM-as-a-Judge 评估并对照 GT 计分（计分在独立子进程中完成，不继承密钥）
llmaudit assess --run ob-live-1 --profile five-v1 --online-model deepseek-flash --assessment-id deepseek-review2

# 4. 按账本删除本轮 Chaos Mesh 对象并核对恢复
llmaudit recover --run ob-live-1
```

三个系统的复现命令（实验时使用的参数）：

```bash
# Online Boutique
llmaudit preflight --system online-boutique
llmaudit inject --system online-boutique --suite pilot-v1 --run ob-live-1 --execute
llmaudit assess --run ob-live-1 --profile five-v1 --online-model deepseek-flash --assessment-id deepseek-review2
llmaudit recover --run ob-live-1

# otel-demo-full
llmaudit preflight --system otel-demo-full
llmaudit inject --system otel-demo-full --suite pilot-v1 --run otel-live-1 --execute
llmaudit assess --run otel-live-1 --profile five-v1 --online-model deepseek-flash --assessment-id deepseek-review2
llmaudit recover --run otel-live-1

# Train Ticket
llmaudit preflight --system train-ticket
llmaudit inject --system train-ticket --suite pilot-v1 --run tt-live-2 --execute
llmaudit assess --run tt-live-2 --profile five-v1 --online-model deepseek-flash --assessment-id deepseek-review2
llmaudit recover --run tt-live-2
```

写集群的硬性边界（见 `experiment/chaos.py`、`profiles/live.yaml`）：只允许写 `online-boutique`、`otel-demo-full`、`train-ticket` 三个命名空间；`mode: one`；NetworkChaos 时长不超过 180 秒；每个对象写入前先存本地副本并记账，实验结束后用 `recover` 核对并恢复。

本地 OpenAI 兼容端点（如 vLLM / MLX / Ollama / LM Studio）：

```bash
export CHAOSAUDIT_LLM_BASE_URL=http://127.0.0.1:8000/v1
export CHAOSAUDIT_LLM_API_KEY=local          # 可省略，默认 local
export CHAOSAUDIT_LLM_TEMPERATURE=0.1        # 本地默认 0.1；DeepSeek 固定 0
export CHAOSAUDIT_LLM_ENABLE_THINKING=true   # 写入 chat_template_kwargs.enable_thinking
export CHAOSAUDIT_LLM_TIMEOUT=1200           # 本地默认 1200s；DeepSeek 180s
# 可选：CHAOSAUDIT_LLM_MAX_TOKENS=...
unset DEEPSEEK_API_KEY KUBECONFIG

python -m cli assess --run ob-live-1 --profile five-v1 \
  --online-model qwen3.8-27b --assessment-id qwen38-local --judge-mode task-review
```

设置 `CHAOSAUDIT_LLM_BASE_URL` 后 `assessment.json` 的 `provider` 记为 `local-vllm` 并写入 `llm_endpoint`；`task-review` 与 `task-judge-bounce` 两种模式均可用。

### 用已有封存证据重新计分（离线，不需要密钥）

`runs/` 中的观测与判定已封存，可直接重新对照 GT 计分：

```bash
python -m assessment.scoring runs/ob-live-1/assessments/deepseek-review2
python -m assessment.scoring runs/otel-live-1/assessments/deepseek-review2
python -m assessment.scoring runs/tt-live-2/assessments/deepseek-review2
```

### 测试

```bash
python -m unittest discover -s tests -v
```

24 项测试全部通过，覆盖只读守卫、命名空间归属、静态规则、真实证据 oracle、脱敏、打回一次与最终结论取模型输出、GT 对照与计分。

## LLM-as-a-Judge 成熟度评估流程

评估以**"服务 × 维度"**为一个任务：一个任务包含该服务在该维度下的全部适用契约（例如 `frontend · resilience` 的 10 条契约）。流程分为四个步骤。

### 第一步：Initiator（生成任务）

代码：`assessment/pipeline/initiator.py`、`assessment/pipeline/__init__.py`

- 校验 `public/manifest.json` 与 `public/evidence.jsonl` 的封存摘要（sha256）、配置指纹和证据索引；
- 按 `profiles/scope.yaml` 的 `five-v1` 维度（resilience、deployability、observability、scalability、consistency）和 `profiles/contracts.yaml` 生成"契约 × 目标"单元（`units.jsonl`），目标包括服务、命名空间和仓库；
- 去掉静态规则已判为 `NOT_APPLICABLE` 的单元，其余按 `(target, dimension)` 分组成任务。

### 第二步：Explorer（收集证据）

代码：`assessment/pipeline/live.py`（`LiveExplorer.explore`）

对任务内每个单元，从封存证据中收集三类证据，并记录在 `exploration.json`：

1. 静态规则引用的证据（`profiles/rules.py::evaluate` 返回的 `used`）；
2. 契约 `static_evidence` 声明的证据类型（命名空间级证据按目标所在命名空间取）；
3. 相关实验窗口：`observe_target` 为本服务，且 `fault_target` 为本服务或直接下游，动作类型在契约 `verification.actions` 内的 `experiment_window`。

发给模型前，`assessment/judge/__init__.py::sanitize` 会做脱敏：只保留白名单内的数字、布尔和枚举；资源量只保留 CPU 核数与内存 MiB；服务名只区分"本服务 / 下游 D1、D2…"，不上传 Pod 名、镜像、地址、环境变量和日志原文。

### 第三步：Judge（LLM 判定）

代码：`assessment/judge/__init__.py::online_task`、`assessment/pipeline/review.py::Reviewer.review`

- 模型：`deepseek-flash`，`temperature=0`，JSON 输出模式；网络异常重试 3 次；
- 提示词 `PROMPT_TASK` 要求：只根据给出的契约、SLO 和真实集群事实判断；每个契约恰好返回一项；给出 `state`、`evidence_ids`、`counter_evidence`、`basis`、`gaps`；并按 `profiles/levels.yaml` 的门槛给出维度等级 `level_id`；
- 状态取值：`VIOLATED`（违约）、`COMPLIANT`（合规）、`RISK_UNCONFIRMED`（有静态风险信号但运行时未证实）、`INCONCLUSIVE`（证据不足）；
- 等级按门槛累积：`baseline` 要求本维度适用的 critical/high 契约全部 `COMPLIANT`；`advanced` 另要求 medium/low 契约全部 `COMPLIANT`。等级不参与 GT 计分，只写入成熟度报告。

### 第四步：Validator（两层复核，最多打回一次）

代码：`assessment/pipeline/review.py`、`assessment/pipeline/live.py`

> 以上为默认的 `task-judge-bounce`（`deepseek-review2`）。`--judge-mode task-review`（`deepseek-review`，代码在 `assessment/pipeline/review_loop.py`）下，Validator 复算为准：issues 逐契约指出不成立之处与应核对的证据 ID，交回 Judge 按 `max_repair: 2` 修正（已通过契约锁定）；双方均缺证的契约由 Explorer 补证一轮（`max_reexplore: 1`，本服务其余证据与以本服务为故障或观测对象的全部窗口），补证后仍未通过则退回补证前结论；预算用尽仍未通过的契约记 `INCONCLUSIVE`（`review=rejected`）。

- `profiles/rules.py::evaluate` 根据配置证据给出静态结论；
- `live.py::oracle` / `validate` / `expect` 根据实验窗口（基线、故障期、恢复期）和 SLO 给出动态结论；
- 合并得到 `validator_state`（写入 `findings.jsonl`）。它只用于判断模型结论是否可疑，**不参与最终判决，也不进入最终计分**。

**第二层：复核与打回**

- 格式检查 `format_issues`：契约不多不少、状态合法、引用的证据 ID 存在、支撑证据与反证不重复、`level_id` 取值有效；
- 一致性检查 `mismatch`：仅当第一层复算有确定结论（`VIOLATED` 或 `COMPLIANT`）且与模型结论不同；
- 两类问题任一出现即**打回一次**（`profiles/levels.yaml` 的 `max_bounce: 1`）。打回消息只说明"上轮结论与程序复核结果不一致，可能存在问题，请重新核对契约与全部证据，给出完整的新答案"，**不指出方向、契约或证据**；第一层无确定结论（`INCONCLUSIVE` / `RISK_UNCONFIRMED`）时不打回，直接采纳模型结论。

**最终结论**

- 优先采用第二次合规回答；第二次仍不合规则退回第一次的合规回答；两次都不合规记 `ERROR`；
- 最终状态与等级均取模型输出，写入 `findings.jsonl` 的 `predicted_state` 和 `level_id`，**直接用于对照 GT 计分**；
- 复核过程逐轮记录在 `review.jsonl`；每条判定同时保留 `validator_state`、`model_first_state`、`bounced`、`review`（`consistent` / `revised` / `unchanged`）、`changed_from_first` 等字段，便于分析打回效果。

### Report 与计分

- `report.py` 生成 `report.md`：按维度统计违例、运行违例、合规、未确认、未知、不适用、错误、适用覆盖率、违例严重度和各服务等级分布；
- 预测封存后，`assess` 启动独立子进程 `python -m assessment.scoring <folder>`（剔除 `DEEPSEEK_API_KEY` 和 `KUBECONFIG`），对照 `benchmarks/private/` 中冻结的 GT 生成 `gt_status.*` 和 `metrics.*`。

## 核心结果文件怎么看

### 实验端（原始观测与切片）

| 文件 | 内容 | 关键字段 |
|---|---|---|
| `runs/<run>/public/manifest.json` | 封存观测的索引与元数据 | `system_id`、`system_version`（如 `live-0ae43b9dfa19`）、`backend`（`live`）、`suite`、`scenarios`（每个场景的 `scenario_id`、`action_type`、`fault_target`、`observe_target`、`status`）、`evidence_ids`、`config_hash` |
| `runs/<run>/public/evidence.jsonl` | **微服务观测切片**，每条证据一行 | `evidence_id`（E1…）、`subject`（服务名或 `namespace/...`）、`kind`（证据类型）、`value`（结构化取值）、`source`（`k8s_api` / `prometheus` / `jaeger` / `metrics_server` / `chaos_mesh`）、`scenario_id`、`window`（`snapshot` 或 `experiment`）、`samples`、`quality`、`location`、`raw_ref` |
| `runs/<run>/private/plan.json` | 注入前的固定计划 | `selected`（选中场景及参数）、`skipped`（跳过原因）、`budget` |
| `runs/<run>/private/results.json` | 每个场景的原始测量 | `baseline` / `during` / `recovery` 三段窗口的请求数、错误率、P99、调用边命中、恢复时间等 |
| `runs/<run>/private/objects/` | 写入集群的 Chaos Mesh 对象副本 | 每个场景一份 YAML 和创建/最终 JSON |
| `runs/<run>/private/execution.jsonl`、`ledger.jsonl` | 执行日志与对象创建/删除账本 | 状态、时间、对象 UID |
| `runs/<run>/recovery.json` | 恢复核对结果 | `ok`、`objects`（应为 `absent`）、`residual`、`active_rules`、`new_unready`、`writes`、`health` |

`evidence.jsonl` 中的 `experiment_window` 是一条实验窗口证据，`value` 内含 `status`（`EFFECTIVE` / `INEFFECTIVE` / …）、`fault_target`、`observe_target`、`action_type` 以及 `baseline` / `during` / `recovery` 三段测量。静态配置证据的 `window` 为 `snapshot`，`scenario_id` 为 `config`。

### 评估端（`runs/<run>/assessments/deepseek-review2/`）

| 文件 | 内容 |
|---|---|
| `assessment.json` | 评估元数据：`context`（`run_id`、`assessment_id`、`system_id`、`system_version`）、`model`（`deepseek-flash`）、`provider`、`profile`、`suite`、`judge_mode`（`task-judge-bounce`）、`mode`、`config_hash`、`public_hash`、`prompt_hash` |
| `units.jsonl` | 评估单元清单：`unit_id`、`contract_id`、`target`、`target_kind`、`dimension`、`severity`、`requires` |
| `findings.jsonl` | **每条判定的最终结果与过程字段**（见下表） |
| `review.jsonl` | 每个任务每轮的复核记录：`target`、`dimension`、`round`、`format_issues`、`mismatch`（与第一层不一致的契约）、`states`（本轮各契约状态）、`level_id`、`error` |
| `exploration.json` | 每个单元收集到的证据 ID：`static` / `declared` / `windows` |
| `history.jsonl` | 每个单元的判定状态、最终状态与证据 ID |
| `report.md` | 维度成熟度报告：违例数、运行违例数、合规、未确认、未知、不适用、错误、适用覆盖、违例严重度、等级分布 |
| `gt_status.md` / `.csv` / `.jsonl` | GT 逐条对照明细（见下表） |
| `metrics.md` / `metrics.json` | 检测指标总表（见下表） |
| `unmatched_predictions.csv` | 未匹配到 GT 的预测（`disposition` 为 `compatible_fp` 或 `excluded`） |
| `usage.json` | 模型调用次数与 token 用量：`calls`、`prompt_tokens`、`completion_tokens` |
| `seal.json` | `units.jsonl`、`findings.jsonl`、`assessment.json` 的 sha256 封存摘要 |

#### `findings.jsonl` 字段

| 字段 | 含义 | 是否最终结果 |
|---|---|---|
| `predicted_state` | **最终判定状态**（`VIOLATED` / `COMPLIANT` / `RISK_UNCONFIRMED` / `INCONCLUSIVE` / `NOT_APPLICABLE`），来自 Judge 的最终有效输出 | **是** |
| `reason` | 最终判定的依据（模型给出的 `basis`） | **是** |
| `evidence_ids`、`counter_evidence`、`gaps` | 最终判定引用的支撑证据、反证和缺口 | **是** |
| `level_id` / `judge_level` | 该服务在该维度的成熟度等级（`baseline` / `advanced` / `null`），来自模型 | **是**（成熟度报告用） |
| `judgement_status` | `JUDGED` 或 `ERROR` | 是 |
| `scenario_ids` | 最终判定引用的实验窗口所属场景 | 是 |
| `validator_state`、`validator_reason` | 第一层程序复算的状态与依据；仅作打回依据 | 否（分析用） |
| `model_first_state` | 模型首轮（打回前）的状态 | 否（分析用） |
| `bounced`、`rounds`、`final_round`、`stop` | 是否打回、轮数、最终采用第几轮、停止原因（`complete` / `bounced` / `error`） | 否（分析用） |
| `review` | `consistent`（未打回，直接采纳）/ `revised`（打回后修改）/ `unchanged`（打回后未改）/ `not_applicable` | 否（分析用） |
| `changed_from_first` | 打回后是否改变首轮结论 | 否（分析用） |
| `model_state`、`model_reason` | 最终采用的模型结论与理由（与 `predicted_state` / `reason` 相同） | 同最终结果 |
| `unit_id`、`contract_id`、`target`、`dimension`、`severity`、`finding_ref` | 单元与契约标识 | 索引 |

注意：`validator_state` 与 `model_first_state` **不是**最终结论，分析打回机制时才使用；对外报告和计分只认 `predicted_state` 和 `level_id`。

#### `gt_status.jsonl` 字段

| 字段 | 含义 |
|---|---|
| `contract_id`、`target`、`dimension`、`expected_state` | GT 条目：契约、目标、维度、GT 期望状态 |
| `predicted_state`、`judgement_status`、`reason`、`evidence_ids` | 我们的预测（来自 `findings.jsonl`） |
| `score_status` | `SCORED`（计分）、`OUT_OF_SCOPE`（范围外）、`VERSION_MISMATCH`（版本不符）、`PENDING_REVIEW`（待审核）、`GT_NOT_APPLICABLE`（GT 标为不适用） |
| `comparison` | `TP` / `FP` / `FN` / `TN` / `UNDECIDED`（GT 合规但预测不确定）/ `EXCLUDED` |
| `false_compliant` | GT 为 `VIOLATED` 而预测为 `COMPLIANT`（误判合规，最严重的错误） |
| `covered` | 是否给出确定结论（`VIOLATED` 或 `COMPLIANT`） |
| `rationale`、`verification` | GT 的理由与验证来源 |
| `finding_ref` | 指向 `findings.jsonl` 对应行的链接 |

#### `metrics.md` / `metrics.json` 字段

每行是一个范围（`总计`、系统、维度）× 一种口径（`labeled-only`、`sesora-compatible`）：

- `scored`：参与计分的 GT 条数；
- `tp`、`fp`、`fn`、`tn`、`undecided`；
- `precision`、`recall`、`f1`；
- `false_compliant`：误判合规数；
- `coverage_of_gt`：可评分 GT 中给出确定结论的比例；
- `unlabelled_claims`、`na_claims`、`missed_by_state`、`denominators`、`undefined` 等辅助字段。

两种口径只差在一类预测怎么算：模型判为 `VIOLATED`、但 GT 没有标注这一条的预测。`sesora-compatible` 把这类预测计为 FP（与 new-sesora 原计分一致），`labeled-only` 只统计 GT 已标注条目上的 FP。两种口径下 TP、FN、Recall、误判合规相同。**主表建议看 `labeled-only`，`sesora-compatible` 作为与原方法对比的对照口径。**

`总计` 行是微平均：先把各维度 TP、FP、FN 相加再算 P / R / F1，不是各维度 F1 的平均。

### 哪些文件可以作为最终结果

| 用途 | 看哪里 |
|---|---|
| 单个服务单个契约的最终判定 | `findings.jsonl` 的 `predicted_state`、`reason`、`evidence_ids` |
| 服务维度的成熟度等级 | `findings.jsonl` 的 `level_id`，汇总见 `report.md` |
| 整体检测指标（P / R / F1 / 误判合规 / 覆盖率） | `metrics.md`（主看 `总计` 行的 `labeled-only`，对照 `sesora-compatible`） |
| 逐条判对判错的明细 | `gt_status.md`（阅读）、`gt_status.csv`（筛选）、`gt_status.jsonl`（机器分析） |
| 原始观测与切片 | `public/evidence.jsonl`、`public/manifest.json`；原始场景测量在 `private/results.json` |
| 打回过程分析 | `review.jsonl`、`findings.jsonl` 的 `validator_state` / `model_first_state` / `bounced` / `review` |

## 本版结果速览

三系统微平均（`metrics.md` 的 `总计` 行，可评分 GT 共 887 条）：

| 口径 | TP | FP | FN | Precision | Recall | F1 | 误判合规 | 覆盖率 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| labeled-only | 356 | 90 | 92 | 0.7982 | 0.7946 | 0.7964 | 21 | 0.7215 |
| sesora-compatible | 356 | 222 | 92 | 0.6159 | 0.7946 | 0.6940 | 21 | 0.7215 |

分系统（labeled-only）：

| 系统 | 可评分 | TP | FP | FN | Precision | Recall | F1 | 误判合规 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| online-boutique | 142 | 45 | 17 | 15 | 0.7258 | 0.7500 | 0.7377 | 1 |
| otel-demo-full | 224 | 122 | 21 | 13 | 0.8531 | 0.9037 | 0.8777 | 1 |
| train-ticket | 521 | 189 | 52 | 64 | 0.7842 | 0.7470 | 0.7652 | 19 |

说明：覆盖率总计为三系统可评分 GT 中给出确定结论的比例，分系统见各自 `metrics.md`。

## 数据说明与注意事项

- `runs/` 中只保留最新一版评估 `deepseek-review2` 以及上一版 `deepseek-review`（`task-review`）的公开观测、实验端原始记录和判定结果；其余旧版评估（`deepseek-flash`、`deepseek-flash-v2`、`replay`）和旧运行（pilot、plan、`tt-live-1`）未包含。`deepseek-review` 结果由开发仓库原样复制，其中 `config_hash` 为原开发仓库指纹。
- 本目录从开发仓库精简而来，删除了模拟后端和变体套件，配置指纹 `fingerprint(config)` 不再包含变体配置。因此复制过来的 `runs/*/public/manifest.json` 与 `assessments/deepseek-review2/assessment.json` 中的 `config_hash` 按新指纹重算，并相应更新了 `seal.json`；`evidence.jsonl`、`findings.jsonl`、`units.jsonl` 等观测与判定内容未改动，重新计分得到的 `gt_status.jsonl`、`metrics.json` 与原始一致（`gt_status.md`、`metrics.md` 的标题由"真实集群只读证据"改为"真实集群证据"）。
- `profiles/live.yaml` 中登记的集群身份（`cluster.uid`、`cluster.server`）和遥测地址属于实验环境配置；在别的集群复现时请先修改。`runs/*/public/manifest.json` 中的 `cluster_uid` 和 `private/preflight.json` 中的集群地址是当时实验的记录。
- 本仓库不包含 kubeconfig、任何密钥或环境变量值；`DEEPSEEK_API_KEY` 只在运行时从环境读取，计分子进程不继承该变量。
- 真实集群实验只写入了 `online-boutique`、`otel-demo-full`、`train-ticket` 三个命名空间，实验结束后均已恢复（各 run 的 `recovery.json` 为 `ok: true`）。
- 许可与来源：RepoAudit 衍生部分遵循非商业许可，new-sesora 规则与契约、chaos-eater 示例清单的许可声明见 `LICENSE`、`NOTICE` 和 `licenses/`。
