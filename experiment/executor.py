"""真实集群后端入口：创建运行目录并交给 live.inject_live。"""
from profiles import RUNS, system, identifier


def inject(run_id, sid, suite, plan_only=False, kubeconfig=None, write=False, limit=None,
           actions=None, load_url=None):
    config = system(sid)
    run = RUNS / identifier(run_id)
    run.mkdir(parents=True)
    (run / "private").mkdir()
    from .live import inject_live
    return inject_live(run, config, suite, kubeconfig, plan_only, write, limit, actions, load_url)
