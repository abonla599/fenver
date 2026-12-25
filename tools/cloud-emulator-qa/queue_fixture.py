#!/usr/bin/env python3
"""Disposable CI-only TLS fixture, actual Fenver auth/session/stream routes.

No production data, no real paid provider, no DNS/nonloopback requests. Host
controls only two synthetic provider completion gates. Product APIs persist every turn.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time

FIRST_RELAY = ("qafirst", "qathird", "qasecondedited")
PAUSE_HOLD = "qapausehold"
PAUSE_NEXT = "qapausenext" + "0123456789" * 7
EXPECTED = ("qafirst", "qasecond", "qathird", "qasecondedited", PAUSE_HOLD, PAUSE_NEXT)
PROVIDER = "fake-model"
MODEL = "fake-chat"

def main_fixture():
    p = argparse.ArgumentParser()
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--cert", type=Path, required=True)
    p.add_argument("--key", type=Path, required=True)
    a = p.parse_args()
    if not __debug__ or os.environ.get("GITHUB_ACTIONS") != "true" or os.environ.get("RUNNER_OS") != "Linux":
        raise RuntimeError("CI fixture may run only in a disposable Linux Actions runner")
    repo, work = a.repo.resolve(), a.work.resolve()
    if not work.is_dir() or work == repo or repo in work.parents or work in repo.parents:
        raise RuntimeError("Fixture directory must be outside the checkout")
    if (repo / ".env").exists():
        raise RuntimeError("Refusing checkout with .env")
    for cert in (a.cert.resolve(), a.key.resolve()):
        if not cert.is_relative_to(work) or not cert.is_file():
            raise RuntimeError("TLS inputs must be inside fixture directory")
    ready = work / "ready.json"
    if ready.exists():
        raise RuntimeError("Fixture ready file already exists")
    commit = subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"], text=True).strip()
    tree = subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD^{tree}"], text=True).strip()
    if subprocess.check_output(["git","-C",str(repo),"status","--porcelain","--untracked-files=no"]):
        raise RuntimeError("Expected clean committed candidate source")
    keep = {k:os.environ[k] for k in ("PATH","LANG","LC_ALL","TZ") if k in os.environ}
    os.environ.clear()
    os.environ.update(keep)

    with tempfile.TemporaryDirectory(prefix="isolated-data-", dir=work) as d:
        root = Path(d)
        os.environ.update({
            "DATA_ROOT":str(root), "HOME":str(root), "USERPROFILE":str(root),
            "TMPDIR":str(root), "XDG_CACHE_HOME":str(root), "HF_HOME":str(root),
            "CI":"true","AUTH_MODE":"enforced", "ACCESS_TOKEN":secrets.token_urlsafe(32),
            "USE_FAKE_STORE":"true","AUTH_COOKIE_SECURE":"1","REGISTRATION_OPEN":"0",
            "PYTHON_DOTENV_DISABLED":"1","HF_HUB_OFFLINE":"1","TRANSFORMERS_OFFLINE":"1",
            "FENVER_DEVICE_CONTEXT_ENABLED":"0","DEEPSEEK_API_KEY":"","DEEPSEEK_BASE_URL":"",
            "EMBEDDINGS_PROVIDER_ID":"","DOCKER_HOST":"disabled://fenver-queue-fixture",
            "NO_PROXY":"127.0.0.1,localhost",
        })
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
            raise RuntimeError("Egress self-test failed")
        def audit(event, _args):
            if event in ("subprocess.Popen","os.system","os.exec","os.posix_spawn"):
                raise RuntimeError("Subprocess forbidden in fixture")
        sys.addaudithook(audit)

        from app.core.paths import DATA_PATH_ENV_VARS,resolve_all_data_paths
        for env in DATA_PATH_ENV_VARS.values():
            os.environ[env]=str(root/env.lower())
        Path(os.environ["PROVIDERS_DB_PATH"]).write_text(json.dumps([{
            "id":PROVIDER,"label":"Synthetic fixture","model":MODEL,
            "base_url":"https://example.invalid/v1","api_key":"fixture-"+secrets.token_hex(16),
            "supports_vision":False,"is_default":True,
        }]))
        from app import main
        from app.core import auth,authz,llm_client,releases,stream_events as se,streaming
        from app.tools import availability,executor
        from fastapi import HTTPException
        from fastapi.responses import JSONResponse
        import uvicorn

        for _,path in resolve_all_data_paths():
            if not Path(path).resolve().is_relative_to(root):
                raise RuntimeError("Fixture data path escaped isolation")
        if not authz._bootstrap_token():
            raise RuntimeError("Fixture auth not enforced")
        username = "qaclouduser"
        password = "Qa" + secrets.token_hex(18)
        principal, token = auth.auth_store.register(username,password)
        owner = principal.user_id
        release_first = threading.Event()
        release_pause = threading.Event()
        calls = []
        blocked = []
        http_events = []
        model_checks = []
        lock = threading.Lock()
        def forbid(*_a, **_kw):
            with lock:
                blocked.append(True)
            raise RuntimeError("Real provider, tool, or nonstream pipeline forbidden")
        mp.setattr(llm_client,"build_client",forbid)
        mp.setattr(main.ChatPipeline,"process",forbid)
        mp.setattr(executor,"execute_tool_detailed",forbid)
        mp.setattr(main,"USE_PIPELINE",False)
        mp.setattr(availability,"start_probe",lambda:None)
        mp.setattr(releases,"start_cache_warmer",lambda:None)
        mp.setattr(main,"start_background_scheduler",lambda:None)

        def fake_events(model,messages,provider_id=None,temperature=0.7,max_tokens=4096,
                        tools=None,max_tool_turns=5,user_id=None,cancel_event=None,
                        on_upstream_start=None,before_round=None,usage_out=None,thinking_index=None):
            text = messages[-1].get("content")
            checks={"model":model==MODEL,"provider":provider_id==PROVIDER,
                    "owner":user_id==owner,"expected_prompt":text in EXPECTED}
            with lock:
                model_checks.append(checks)
            if not all(checks.values()):
                raise RuntimeError("Unexpected synthetic route or chat payload")
            if before_round is not None and not before_round():
                with lock:
                    model_checks.append({"admitted":False})
                raise streaming.StreamCancelled()
            with lock:
                calls.append(text)
            yield se.content_frame("Synthetic ")
            if text in ("qafirst", PAUSE_HOLD):
                gate = release_first if text == "qafirst" else release_pause
                deadline=time.monotonic()+120
                while not gate.wait(.1):
                    if cancel_event is not None and cancel_event.is_set():
                        raise streaming.StreamCancelled()
                    if time.monotonic()>deadline:
                        raise RuntimeError("Synthetic provider completion gate timed out")
            if cancel_event is not None and cancel_event.is_set():
                raise streaming.StreamCancelled()
            time.sleep(.2)
            yield se.content_frame("reply " + text)

        def fake_text(*args, **kwargs):
            for frame in fake_events(*args, **kwargs):
                if frame.get("type")==se.FRAME_CONTENT:
                    yield frame.get("text","")
        mp.setattr(streaming,"stream_chat_events",fake_events)
        mp.setattr(streaming,"stream_chat",fake_text)

        @main.app.middleware("http")
        async def marker(request,call_next):
            path=request.url.path
            tracked=path in {"/v1/chat/stream","/v1/chat","/v1/sessions","/v1/models"}
            try:
                response=await call_next(request)
            except Exception:
                if tracked:
                    with lock:
                        http_events.append({"route":path,"method":request.method,"status":500})
                raise
            if tracked:
                with lock:
                    http_events.append({"route":path,"method":request.method,"status":response.status_code})
            response.headers["X-Fenver-Environment"]="staging"
            return response

        @main.app.post("/v1/__fixture/release")
        def release(who:auth.Principal=authz.CurrentPrincipal):
            if who.user_id!=owner:
                raise HTTPException(404,"fixture unavailable")
            with lock:
                if calls != ["qafirst"] or release_first.is_set():
                    raise HTTPException(409,"fixture state")
            release_first.set()
            return {"ok":True}

        @main.app.post("/v1/__fixture/release_pause")
        def release_paused_lane(who:auth.Principal=authz.CurrentPrincipal):
            if who.user_id!=owner:
                raise HTTPException(404,"fixture unavailable")
            with lock:
                if calls != [*FIRST_RELAY, PAUSE_HOLD] or not release_first.is_set() or release_pause.is_set():
                    raise HTTPException(409,"fixture state")
            release_pause.set()
            return {"ok":True}

        @main.app.get("/v1/__fixture/evidence")
        def evidence(who:auth.Principal=authz.CurrentPrincipal):
            if who.user_id!=owner:
                raise HTTPException(404,"fixture unavailable")
            # Read actual canonical session history, not the fake model's intended order.
            sessions=[]
            for summary in main.sessions_store.list_summaries(owner):
                doc=main.sessions_store.get(summary["session_id"],owner)
                sessions.append([{"role":m["role"],"content":m["content"],
                                  "message_id":m.get("message_id")} for m in doc["messages"]])
            with lock:
                result={"source_commit":commit,"source_tree":tree,
                        "synthetic_only":True,"calls":list(calls),"sessions":sessions,
                        "forbidden_calls":len(blocked),"egress_blocks":len(_egress_gate.BLOCKS),
                        "first_released":release_first.is_set(),
                        "pause_released":release_pause.is_set(),
                        "http_events":list(http_events[-32:]),"model_checks":list(model_checks[-12:])}
            return JSONResponse(result,headers={"Cache-Control":"no-store"})

        # Exact prebound loopback port, no proxy trust or public bind.
        sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
        sock.bind(("127.0.0.1",18000));sock.listen(16)
        server=uvicorn.Server(uvicorn.Config(main.app,host="127.0.0.1",port=18000,
            access_log=False,log_level="warning",lifespan="on",workers=1,proxy_headers=False,
            ssl_certfile=str(a.cert.resolve()),ssl_keyfile=str(a.key.resolve()),
            timeout_graceful_shutdown=5))
        def publish():
            for _ in range(300):
                if server.started:
                    fd=os.open(ready,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
                    with os.fdopen(fd,"w") as f:
                        json.dump({"username":username,"password":password,"token":token},f)
                    return
                time.sleep(.1)
            server.should_exit=True
        threading.Thread(target=publish,daemon=True).start()
        timer=threading.Timer(300,lambda:setattr(server,"should_exit",True))
        timer.daemon=True;timer.start()
        try:
            server.run(sockets=[sock])
        finally:
            timer.cancel(); release_first.set(); release_pause.set(); ready.unlink(missing_ok=True)
            if not server.started:
                raise RuntimeError("Fixture never started")

if __name__=="__main__":
    main_fixture()
