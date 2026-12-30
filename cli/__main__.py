"""命令行入口：真实集群预检、故障注入与封存、在线判定、恢复。"""
import subprocess
from argparse import ArgumentParser
from importlib.util import find_spec

from profiles import SYSTEMS

SUITES = ("pilot-v1", "scale-v1", "consistency-v1", "observe-v1")


def build_parser():
    parser = ArgumentParser(prog="llmaudit")
    commands = parser.add_subparsers(dest="command", required=True)
    common = ArgumentParser(add_help=False)
    common.add_argument("--run", dest="run_id", required=True, help="唯一运行 ID")

    inject = commands.add_parser("inject", parents=[common], help="预检、采集封存观测并执行 Chaos Mesh 故障")
    inject.add_argument("--system", dest="sid", choices=SYSTEMS, required=True)
    inject.add_argument("--kubeconfig", help="也可设置 CHAOSAUDIT_KUBECONFIG")
    inject.add_argument("--execute", dest="write", action="store_true", help="按计划执行 Chaos Mesh 故障；省略时只读")
    inject.add_argument("--limit", type=int, help="最多执行的场景数")
    inject.add_argument("--actions", nargs="+", help="只执行这些动作类型")
    inject.add_argument("--load-url", help="为无负载发生器的系统启动只读查询负载")
    inject.add_argument("--suite", choices=SUITES, default="pilot-v1")
    inject.add_argument("--plan-only", action="store_true", help="仅输出计划，不占用系统锁")

    rec = commands.add_parser("recover", parents=[common], help="按账本清理 Chaos Mesh 对象并核对恢复")
    rec.add_argument("--kubeconfig")

    check = commands.add_parser("preflight", help="只读核对集群、Chaos Mesh 残留和遥测")
    check.add_argument("--system", dest="sid", choices=SYSTEMS, required=True)
    check.add_argument("--kubeconfig")

    assess = commands.add_parser("assess", parents=[common], help="读取封存证据，LLM-as-a-Judge 成熟度评估并对照 GT 计分")
    assess.add_argument("--profile", choices=("five-v1", "all-v1"), default="five-v1")
    assess.add_argument("--online-model", default="deepseek-flash")
    assess.add_argument("--assessment-id", help="省略时自动生成，不覆盖旧报告")
    assess.add_argument("--static-only", action="store_true", help="只使用配置证据")
    assess.add_argument("--judge-mode", choices=("task-judge-bounce", "task-review"), default="task-judge-bounce",
                        help="task-judge-bounce：打回一次、Judge 终判；task-review：Validator 复算为准、issues 修正与补证")
    return parser


def main():
    parser = build_parser()
    args = vars(parser.parse_args())
    name = args.pop("command")
    try:
        if name == "preflight":
            from experiment.preflight import run
            if not run(**args)["ok"]:
                parser.exit(2, "预检存在阻断项\n")
        elif name == "inject":
            from experiment.executor import inject
            inject(**args)
        elif name == "assess":
            from assessment.pipeline import assess
            assess(**args)
        else:
            from experiment.recovery import recover
            if not recover(**args):
                parser.error("存在恢复冲突，详见 recovery.json")
            print("恢复已完成")
    except FileExistsError as exc:
        parser.error(f"运行 ID、评估 ID 已存在或系统已锁定，请检查 {exc.filename}")
    except (ValueError, KeyError, OSError, RuntimeError, PermissionError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
