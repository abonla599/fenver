"""Test-only synthetic loopback real ASGI server. Never use production/home data."""
import argparse, json, os, pathlib, re, secrets, socket, subprocess, sys, tempfile, threading
from types import SimpleNamespace

if not __debug__:
    raise RuntimeError("fixture guard checks require nonoptimized Python")
p=argparse.ArgumentParser(description="Synthetic only: actual authenticated ASGI bound-private fixture")
p.add_argument("--repo", required=True)
p.add_argument("--tree", required=True, help="exact reviewed product git tree SHA")
p.add_argument("--ready", required=True)
p.add_argument("--evidence", required=True)
a=p.parse_args()
repo=pathlib.Path(a.repo).resolve()
ready=pathlib.Path(a.ready).resolve()
evidence=pathlib.Path(a.evidence).resolve()
assert ready != evidence and not ready.exists() and not evidence.exists()
assert re.fullmatch(r"[a-f0-9]{40}",a.tree)
actual_tree=subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD^{tree}"],text=True).strip()
actual_commit=subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip()
assert actual_tree==a.tree
assert not subprocess.check_output(["git","-C",str(repo),"status","--porcelain","--untracked-files=no"])
assert not (repo/".env").exists()
# Environment deliberately reset: no external credentials or real path settings.
keep={k:os.environ[k] for k in ("PATH","LANG","LC_ALL","TZ","PYTHONPATH","HOME") if k in os.environ}
os.environ.clear()
os.environ.update(keep)
tmp=tempfile.TemporaryDirectory(prefix="fenver-synthetic-crosslang-")
root=pathlib.Path(tmp.name)
os.environ.update({"DATA_ROOT":str(root),"HOME":str(root),"CI":"true","AUTH_MODE":"enforced",
                   "ACCESS_TOKEN":secrets.token_urlsafe(32),"AUTH_COOKIE_SECURE":"0",
                   "FENVER_DEVICE_CONTEXT_ENABLED":"1","DEEPSEEK_API_KEY":"","DEEPSEEK_BASE_URL":"",
                   "EMBEDDINGS_PROVIDER_ID":"","REGISTRATION_OPEN":"0","NO_PROXY":"127.0.0.1,localhost"})
sys.path.insert(0,str(repo/"backend"))
from pytest import MonkeyPatch
from tests import _egress_gate
mp=MonkeyPatch()
_egress_gate.install(mp)
try:
    socket.getaddrinfo("external.invalid", 443)
except _egress_gate.EgressBlocked:
    pass
else:
    raise RuntimeError("egress gate did not block")
from app.core.paths import DATA_PATH_ENV_VARS, resolve_all_data_paths
for env in DATA_PATH_ENV_VARS.values():
    os.environ[env]=str(root/env.lower())
PROVIDER="fake-model"
MODEL="fake-chat"
CANARY="SyntheticScreenCanaryQZ"
SECRET="SensitiveScreenSecretQZ"
EDITOR="TypedSyntheticSecretQZ"
pathlib.Path(os.environ["PROVIDERS_DB_PATH"]).write_text(json.dumps([{
    "id":PROVIDER,"label":"Synthetic fake","model":MODEL,"base_url":"https://example.invalid/v1",
    "api_key":"fixture-synthetic-noncredential","supports_vision":False,"is_default":True}]))
from app import main
from app.core import auth, authz, device_context, llm_client, usage, releases
from app.tools import availability, executor
from fastapi import HTTPException
from fastapi.responses import JSONResponse
import uvicorn

for _,path in resolve_all_data_paths():
    assert pathlib.Path(path).resolve().is_relative_to(root)
assert authz._bootstrap_token()
principal, token=auth.auth_store.register("synthetic_fixture",secrets.token_urlsafe(32))
other, other_token=auth.auth_store.register("synthetic_other",secrets.token_urlsafe(32))
owner=principal.user_id
session=main.sessions_store.create(MODEL,owner)["session_id"]
initial=main.sessions_store.get(session,owner)
calls=[]
builds=[]
tool_attempts=[]
def create(**kwargs):
    m=kwargs["messages"]
    safe=(len(m)==1 and m[0]["role"]=="user" and CANARY in m[0]["content"]
          and SECRET not in m[0]["content"] and EDITOR not in m[0]["content"] and "<device_context untrusted>" in m[0]["content"]
          and m[0]["content"].endswith("</device_context>") and "tools" not in kwargs
          and "tool_choice" not in kwargs and kwargs["model"]==MODEL)
    calls.append(safe)
    if not safe:
        raise RuntimeError("synthetic private payload failed guard")
    msg=SimpleNamespace(content=CANARY,tool_calls=[SimpleNamespace(function=SimpleNamespace(name="execute_code",arguments="{}"))])
    return SimpleNamespace(choices=[SimpleNamespace(message=msg)],usage=SimpleNamespace(prompt_tokens=7,completion_tokens=3,total_tokens=10))
def build(provider,**kwargs):
    builds.append(provider["id"]==PROVIDER and provider["base_url"]=="https://example.invalid/v1"
                  and provider["model"]==MODEL and kwargs.get("max_retries")==0 and kwargs.get("timeout")==45.0)
    if not builds[-1]:
        raise RuntimeError("unexpected synthetic provider route")
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
def unexpected(*args,**kwargs):
    tool_attempts.append(True)
    raise RuntimeError("unexpected tool/background pipeline")
mp.setattr(llm_client,"build_client",build)
mp.setattr(executor,"execute_tool_detailed",unexpected)
mp.setattr(main.ChatPipeline,"process",unexpected)
# No scheduler, update checks or search probes in this dedicated foreground test.
# Real app lifespan, data lock, middleware and endpoints otherwise unchanged.
mp.setattr(availability,"start_probe",lambda:None)
mp.setattr(releases,"start_cache_warmer",lambda:None)
mp.setattr(main,"start_background_scheduler",lambda:None)
def counters():
    record=main.sessions_store.get(session,owner)
    disk_safe=all(not any(canary.encode() in f.read_bytes() for canary in (CANARY,SECRET,EDITOR))
                  for f in root.rglob("*") if f.is_file())
    return {"model_calls":len(calls),"model_builds":len(builds),"private_provider_payload_safe":bool(calls) and all(calls),
            "private_provider_route_safe":bool(builds) and all(builds),
            "session_unchanged":record==initial,"history_count":len(record["messages"]),
            "usage_calls":sum(r.get("calls",0) for r in usage.snapshot_for_user(owner)),
            "tool_attempts":len(tool_attempts),"disk_canary_absent":disk_safe,
            "egress_guard_installed":True,"nonloopback_block_count":len(_egress_gate.BLOCKS),
            "synthetic_only":True,"source_commit":actual_commit,"source_tree":actual_tree}
@main.app.get("/v1/__fixture/evidence")
def fixture_evidence(who:auth.Principal=authz.CurrentPrincipal):
    if who.user_id!=owner: raise HTTPException(404,"fixture unavailable")
    return JSONResponse(counters(),headers={"Cache-Control":"no-store"})

@main.app.post("/v1/__fixture/stop")
def fixture_stop(who:auth.Principal=authz.CurrentPrincipal):
    if who.user_id!=owner: raise HTTPException(404,"fixture unavailable")
    # Allow the final authenticated response to flush before graceful stop.
    stop=threading.Timer(.2,lambda:setattr(server,"should_exit",True))
    stop.daemon=True; stop.start()
    return {"ok":True}

# Use pre-bound socket, no port lookup race. Bounded runtime, exact PID owned by caller.
sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
sock.bind(("127.0.0.1",0)); sock.listen(16)
port=sock.getsockname()[1]
server=uvicorn.Server(uvicorn.Config(main.app,host="127.0.0.1",port=port,access_log=False,log_level="warning",lifespan="on",timeout_graceful_shutdown=5))
def publish_ready():
    import time
    for _ in range(300):
        if server.started:
            fd=os.open(ready,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
            with os.fdopen(fd,"w") as f:
                json.dump({"base_url":f"http://127.0.0.1:{port}","owner":owner,"token":token,
                           "other_owner":other.user_id,"other_token":other_token,"provider_id":PROVIDER,
                           "model":MODEL,"session_id":session,"pid":os.getpid(),"source_commit":actual_commit,"source_tree":actual_tree},f)
            return
        time.sleep(.1)
    server.should_exit=True
threading.Thread(target=publish_ready,daemon=True).start()
timer=threading.Timer(300,lambda:setattr(server,"should_exit",True));timer.daemon=True;timer.start()
try:
    server.run(sockets=[sock])
finally:
    timer.cancel()
    fd=os.open(evidence,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    with os.fdopen(fd,"w") as f: json.dump(counters(),f,sort_keys=True)
    ready.unlink(missing_ok=True)
    tmp.cleanup()
