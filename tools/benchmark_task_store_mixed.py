"""Synthetic task-store contention benchmark (offline clean source checkout only).

No app.main, HTTP, orchestrator, providers, models or network. Real storage and
TaskService; pure task-center functions are compiled from the checkout's AST.
All writes go to a freshly allocated TemporaryDirectory, which is cleaned up.
See docs/v042-f2-task-store-benchmark.md for workload and interpretation.
"""
import argparse
import ast
from concurrent.futures import ThreadPoolExecutor
from copy import copy
from datetime import datetime, timedelta
import json
import math
import os
from pathlib import Path
import platform
import statistics
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

repo = Path(__file__).resolve().parents[1]
backend = repo / "backend"


def require_isolated_checkout():
    # Reject explicit runtime overrides, not just the task file. Never read
    # existing configurations to decide if they are safe.
    configured = [
        key for key, value in os.environ.items()
        if value and (
            key in {"DATA_ROOT", "UPLOAD_DIR", "APK_CACHE_DIR", "RELEASE_MANIFEST_PATH"}
            or key.endswith(("_DB_PATH", "_LOG_PATH"))
            or key in {"FEEDBACK_FILE", "USER_FEEDBACK_FILE", "PREFERENCE_FILE"}
        )
    ]
    if configured:
        raise SystemExit("Refusing configured runtime paths: " + ", ".join(sorted(configured)))
    # This project's normal development machine is also its production host.
    # A clean offline clone is mandatory; don't run next to runtime artifacts.
    for root in (repo, Path.cwd().resolve(), Path(tempfile.gettempdir()).resolve()):
        for location in (root, *root.parents):
            for marker in ("dist/run_backend", ".data-root.lock", "data/.data-root.lock"):
                if (location / marker).exists():
                    raise SystemExit("Refusing a runtime/production checkout or temp location")
            if (location / "backend/app/main.py").exists():
                if any((location / marker).exists() for marker in (
                    "data", "chroma_db", ".env", "tasks.json", "version.txt"
                )):
                    raise SystemExit("Refusing a checkout with runtime data or configuration")
    if not __debug__:
        raise SystemExit("Run without -O so integrity assertions remain enabled")



def summary(values):
    a=sorted(values)
    return {"n":len(a),"p50_ms":round(statistics.median(a),3),"p95_ms":round(a[math.ceil(len(a)*.95)-1],3),"max_ms":round(a[-1],3)}

def timed(f):
    start=time.perf_counter_ns()
    result=f()
    return result,(time.perf_counter_ns()-start)/1e6

def read_functions(path,names,ns):
    tree=ast.parse(path.read_text(encoding="utf-8"))
    selected=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert {n.name for n in selected} == set(names)
    exec(compile(ast.Module(body=selected,type_ignores=[]),str(path),"exec"),ns)
    return [ns[n] for n in names]

def setup(store,path,n):
    fixtures={}
    start=datetime(2026,1,1)
    for i in range(n):
        t=store.Task(f"合成目标{i}",["步骤一","步骤二","步骤三"],user_id=f"synthetic-user-{i%10}",provider_id="synthetic")
        t.task_id=f"synthetic-task-{i}"
        t.created_at=(start+timedelta(seconds=i)).isoformat()
        t.request_id=f"synthetic-request-{i}"
        t.attempt_id=f"synthetic-attempt-{i}"
        t.set_status(store.TaskStatus.RUNNING,persist=False)
        if i<4:
            pass
        elif (i//10)%10==1:
            t.current_subtask=1
            t.results=["甲"*128]
            t.wait_for_user("纯合成问题",{"kind":"answer"})
        else:
            t.set_status(store.TaskStatus.COMPLETED,persist=False,current_subtask=3,
                         results=["甲"*128,"乙"*128,"丙"*128],final_answer="合成结果"*64)
        fixtures[t.task_id]=t.to_dict()
    store.write_json_atomic(str(path),{"tasks":fixtures})
    count,ms=timed(store.restore)
    assert count==n
    return ms

def run(store,service,directory,n,samples=40):
    path=directory/f"tasks-{n}.json"
    os.environ["TASKS_DB_PATH"]=str(path)
    restored_ms=setup(store,path,n)
    task=store.get_task("synthetic-task-0")
    store.checkpoint(task,results=["warmup"],current_subtask=1,interrupted_by_restart=False)
    owner="synthetic-user-0"
    assert len(store.tasks_of(owner))==n//10
    def page(offset=0,status=None,admin=False):
        return service.list_tasks(user_id=owner,is_admin=admin,mine=not admin,status=status,offset=offset,limit=20)
    for offset in (0,20):
        p=page(offset); assert len(p["tasks"])==max(0,min(20,n//10-offset))
        assert all(x["user_id"]==owner for x in p["tasks"])
        assert p["total"]==n//10
    p0=page()
    assert p0["waiting_total"]>0
    assert page(status="waiting_user")["total"]==p0["waiting_total"]
    detail=service.detail(task.task_id,user_id=owner,is_admin=False)
    assert detail["task_id"] == task.task_id
    assert service.detail(task.task_id,user_id="synthetic-user-9",is_admin=False) is None
    # Actual write function and filesystem fsync; instrument only during single-thread phase.
    import app.core.atomic_write as atom
    real_dump,real_fsync=atom.json.dump,atom.os.fsync
    dump_times,fsync_times=[],[]
    def dumped(*a,**kw):
        started=time.perf_counter_ns()
        try:return real_dump(*a,**kw)
        finally:dump_times.append((time.perf_counter_ns()-started)/1e6)
    def synced(fd):
        started=time.perf_counter_ns()
        try:return real_fsync(fd)
        finally:fsync_times.append((time.perf_counter_ns()-started)/1e6)
    writes=[]; cpu_times=[]
    atom.json.dump=dumped; atom.os.fsync=synced
    try:
        for i in range(samples):
            start=time.process_time_ns()
            _,elapsed=timed(lambda:store.checkpoint(task,results=["合成步骤"*64+str(i)],current_subtask=1))
            cpu_times.append((time.process_time_ns()-start)/1e6)
            writes.append(elapsed)
    finally:
        atom.json.dump=real_dump; atom.os.fsync=real_fsync
    reads={}
    funcs={"owner_scan":lambda:store.tasks_of(owner),
           "detail_view":lambda:service.detail(task.task_id,user_id=owner,is_admin=False),
           "page_20":lambda:page(),"filtered_page_20":lambda:page(status="completed"),
           "offset_page_20":lambda:page(20),"admin_page_20":lambda:page(admin=True)}
    for name,func in funcs.items():
        func()
        reads[name]=summary([timed(func)[1] for _ in range(80)])
    # Four writer tasks and two reader threads, each same process. No caps or artificial sleeps inside store.
    # 10ms writer think time, 20ms reader think time simulate a bounded concurrent burst;
    # latency includes real shared RLock wait. Four workers matches existing TaskPool cap.
    barrier=threading.Barrier(6)
    def writer(k):
        t=store.get_task(f"synthetic-task-{k}"); timings=[]
        barrier.wait(timeout=10)
        for j in range(12):
            _,ms=timed(lambda:store.checkpoint(t,results=[f"concurrent-{k}-{j}"],current_subtask=1))
            timings.append(ms)
            time.sleep(.010)
        return timings
    def reader(k):
        timings=[]; user=f"synthetic-user-{k}"
        barrier.wait(timeout=10)
        for j in range(30):
            out,ms=timed(lambda:service.list_tasks(user_id=user,is_admin=False,mine=True,status=None,offset=0,limit=20))
            assert all(row["user_id"]==user for row in out["tasks"])
            assert out["total"]==n//10
            timings.append(ms)
            time.sleep(.020)
        return timings
    start=time.perf_counter()
    with ThreadPoolExecutor(max_workers=6) as pool:
        wf=[pool.submit(writer,i) for i in range(4)]
        rf=[pool.submit(reader,i) for i in (0,1)]
        w=[x for f in wf for x in f.result()]
        r=[x for f in rf for x in f.result()]
    wall=time.perf_counter()-start
    finalsize=path.stat().st_size
    assert store.restore()==n
    for k in range(4):
        t=store.get_task(f"synthetic-task-{k}")
        assert t.results==[f"concurrent-{k}-11"] and t.current_subtask==1
    assert len(json.loads(path.read_text(encoding="utf-8"))["tasks"])==n
    return {"records":n,"record_bytes":finalsize,"owners":10,"restore_ms":round(restored_ms,3),
            "checkpoint":summary(writes),"checkpoint_cpu":summary(cpu_times),
            "json_dump":summary(dump_times),"fsync":summary(fsync_times),
            "uncontended_reads":reads,
            "mixed":{"writers":4,"readers":2,"write_latency":summary(w),"page_latency":summary(r),
                     "elapsed_s":round(wall,3),"write_ops_per_s_total_window":round(len(w)/wall,2),
                     "verified_all_rows_and_final_checkpoints":True}}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--counts", type=int, nargs="+", default=[100, 1000])
    parser.add_argument("--samples", type=int, default=40)
    args = parser.parse_args()
    if (not 1 <= len(args.counts) <= 3
            or len(set(args.counts)) != len(args.counts)
            or any(count < 100 or count > 10000 or count % 100 for count in args.counts)
            or not 1 <= args.samples <= 40):
        parser.error("Choose up to 3 distinct counts, multiples of 100 in 100–10000; 1–40 samples")
    require_isolated_checkout()
    sys.dont_write_bytecode = True
    with tempfile.TemporaryDirectory(prefix="fenver-f2-mixed-") as temp:
        directory=Path(temp).resolve()
        os.environ.update(DATA_ROOT=str(directory),TASKS_DB_PATH=str(directory/"tasks.json"),
                          SESSION_DB_PATH=str(directory/"sessions.json"),CONFIG_DB_PATH=str(directory/"config.json"))
        sys.path.insert(0,str(backend))
        from app.agents import task_store as store
        from app.task_service import TaskService
        ns={"store":store,"copy":copy,"TaskStatus":store.TaskStatus}
        snapshot,list_snapshot,recovery_key,approval_view=read_functions(
            repo/"backend/app/task_center.py",["snapshot","list_snapshot","recovery_key","approval_view"],ns)
        is_approval,=read_functions(repo/"backend/app/agents/task_approval.py",["is_approval"],ns)
        service=TaskService(storage=store,center=SimpleNamespace(snapshot=snapshot,list_snapshot=list_snapshot,
            recovery_key=recovery_key,approval_view=approval_view,is_approval=is_approval))
        # Approval view isn't invoked on any approval task; fixture contains no tools or approvals.
        result={"platform":platform.platform(),"scope":"synthetic isolated process, actual store + TaskService actual query projection and extracted task-center pure read functions; no HTTP/TLS/UI/model",
                "python":sys.version.split()[0],"fixture":"10 owners, completed-heavy + ~10% waiting, four running; UTF-8 synthetic outputs",
                "results":[]}
        for n in args.counts:
            row=run(store,service,directory,n,args.samples)
            result["results"].append(row)
        print(json.dumps(result,ensure_ascii=True,indent=2),flush=True)


if __name__ == "__main__":
    main()
