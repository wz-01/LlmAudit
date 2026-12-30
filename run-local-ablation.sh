#!/usr/bin/env bash
# LlmAudit 本地 vLLM 消融评估编排：3 系统 × 2 轮（方差），每轮结束自动
# 适配 + 双口径裁决 + FN 归因。前置：vLLM 已在 :8000 服务，启动命令：
#   cd cloud-native-active-assessment && MAX_MODEL_LEN=49152 ./start-eval.sh
# 模型参数与 CNAA 完全对齐（common/llm.py）：temperature=0.1、
# enable_thinking=true、不设 max_tokens；49152 上下文容纳思考段
# （实测思考 18k–20k+ token，波动大）。
set -u
WS=/home/xueht/new-sesora
LA=$WS/LlmAudit
CN=$WS/cloud-native-active-assessment
source /home/xueht/miniconda3/etc/profile.d/conda.sh
conda activate sesora
export NO_PROXY=192.168.5.51,127.0.0.1,localhost no_proxy=192.168.5.51,127.0.0.1,localhost
export CHAOSAUDIT_LLM_BASE_URL=http://127.0.0.1:8000/v1
export CHAOSAUDIT_LLM_API_KEY=local
export CHAOSAUDIT_JUDGE_WORKERS=8
unset DEEPSEEK_API_KEY KUBECONFIG 2>/dev/null || true

cd "$LA"
for round in 1 2; do
  for spec in "ob-live-1:online-boutique:boutique:live-agent-22" \
              "otel-live-1:otel-demo-full:otel_demo:otel-full-09" \
              "tt-live-2:train-ticket:train_ticket:train-ticket-10"; do
    run=${spec%%:*}; rest=${spec#*:}; sys=${rest%%:*}; rest=${rest#*:}; gt=${rest%%:*}; ours=${rest#*:}
    aid=qwen38-local-$round
    echo "[orch $(date '+%F %T')] === $run / $aid 开始 ==="
    if [ -d "runs/$run/assessments/$aid" ]; then
      echo "[orch] $aid 已存在，跳过评估"
    else
      python -m cli assess --run "$run" --profile five-v1 \
        --online-model qwen3.8-27b --assessment-id "$aid" --judge-mode task-review \
        > "runs/$run-assess-$aid.log" 2>&1
      if [ ! -f "runs/$run/assessments/$aid/findings.jsonl" ]; then
        echo "[orch] ERROR: $run/$aid 评估失败，见 runs/$run-assess-$aid.log"; continue
      fi
    fi
    cd "$CN"
    python evaluation/baselines/llmaudit_adapter.py \
      --llmaudit-report "$LA/runs/$run/assessments/$aid"
    python cli.py evaluate metrics --ours "runs/$ours" \
      --baseline "$LA/runs/$run/assessments/$aid" \
      --gt "benchmarks/ground_truth/${gt}_ground_truth.yaml" \
      > "runs/llmaudit-compare-${gt}-local${round}.json"
    python evaluation/baselines/llmaudit_fn_attribution.py \
      --llmaudit-report "$LA/runs/$run/assessments/$aid" \
      --gt "benchmarks/ground_truth/${gt}_ground_truth.yaml" \
      --ours "runs/$ours"
    cd "$LA"
    echo "[orch $(date '+%F %T')] === $run / $aid 完成 ==="
  done
done
echo "[orch $(date '+%F %T')] 全部完成"