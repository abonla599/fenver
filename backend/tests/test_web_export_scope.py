"""Synthetic Web export scope regression. No network or real conversation data."""
from pathlib import Path
import shutil
import subprocess

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"


def run_node(source, driver):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    result = subprocess.run([node, "-e", source + "\n" + driver],
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr


def test_export_only_navigates_for_current_owner_session_and_valid_receipt():
    app = (STATIC / "app.js").read_text()
    source = app[app.index("async function exportCurrent("):
                 app.index("/** iOS Safari", app.index("async function exportCurrent("))]
    run_node(source, r"""
const assert=require("node:assert/strict");
const pref={sessionId:"a",userId:"owner-a"};
const state={me:{user_id:"owner-a"},messages:[{content:"synthetic"}],
 composerAuthGeneration:0,composerAuthBlocked:false,switching:false};
const location={origin:"https://fixture.invalid",href:"unchanged"};
let epoch=0,notes=[],calls=[],pending=[];
const composerScope=()=>({owner:pref.userId,sid:pref.sessionId,epoch,origin:location.origin,authGen:state.composerAuthGeneration});
const sameComposerRoute=s=>!!s&&s.owner===state.me?.user_id&&s.owner===pref.userId&&s.sid===pref.sessionId&&s.epoch===epoch&&s.origin===location.origin&&s.authGen===state.composerAuthGeneration;
const setStatus=(...args)=>notes.push(args);
const API={exportTicket(...args){calls.push(args);return new Promise((resolve,reject)=>pending.push({resolve,reject}));}};
const valid="/v1/exports/"+"A".repeat(22);
(async()=>{
 let p=exportCurrent();
 state.me={user_id:"owner-b"};pref.userId="owner-b";state.composerAuthGeneration++;epoch++;
 pending.shift().resolve({path:valid});await p;
 assert.equal(location.href,"unchanged","an old account download cannot navigate the new view");
 assert.deepEqual(calls[0],["a","owner-a"]);
 p=exportCurrent();pref.sessionId="b";epoch++;pref.sessionId="a";epoch++;
 pending.shift().resolve({path:valid});await p;assert.equal(location.href,"unchanged");
 for(const path of ["", "https://fixture.invalid/v1/exports/"+ "A".repeat(22),valid+"\n",valid+"/extra"]){
  p=exportCurrent();pending.shift().resolve({path});await p;assert.equal(location.href,"unchanged");
 }
 p=exportCurrent();pending.shift().resolve({path:valid});await p;assert.equal(location.href,valid);
 location.href="unchanged";p=exportCurrent();epoch++;const n=notes.length;
 pending.shift().reject(Error("old failure"));await p;assert.equal(notes.length,n);
 pref.sessionId="";const before=calls.length;await exportCurrent();assert.equal(calls.length,before);
})().catch(e=>{console.error(e);process.exitCode=1});
""")


def test_export_issue_api_does_not_replay_or_accept_unbound_response():
    app = (STATIC / "api.js").read_text()
    start = app.index("  async function request(")
    source = app[start:app.index("\n  async function ", start+10)]
    run_node(source, r"""
const assert=require("node:assert/strict");
const authHeaders=()=>({}),csrfHeaders=()=>({"X-CSRF":"1"});
const NetMinder={note(){},ok(){}};
const noteSessionExpiry=()=>{},sessionTick=()=>{};
const parseError=async res=>Object.assign(new Error("failed"),{status:res.status});
let calls=[],mode="ok",heals=0;
const HEAL_EXEMPT_PATHS=new Set();
const reauthOnce=()=>{heals++;throw Error("unexpected reauth")};
const askAdminReauth=()=>{heals++;throw Error("unexpected reauth")};
global.fetch=async(path,opts)=>{
 calls.push({path,opts});
 const headers={"Cache-Control":mode==="cached"?"public, no-store":"no-store",
   "X-Fenver-Export-Owner":mode==="old"?null:mode==="other"?"b":"a"};
 return {status:mode==="401"?401:mode==="428"?428:200,ok:!["401","428"].includes(mode),
   headers:{get:k=>headers[k]??null},json:async()=>({path:"/v1/exports/"+"A".repeat(22)})};
};
(async()=>{
 const route="/v1/sessions/fixture/export-ticket";
 await request(route,{method:"POST",expectedOwner:"a"});
 assert.equal(calls[0].opts.headers["X-Fenver-Expected-Owner"],"a");
 assert.equal(calls[0].opts.cache,"no-store");assert.equal(calls[0].opts.redirect,"error");
 assert.equal(calls[0].opts.credentials,"same-origin");
 for(const bad of ["old","other","cached","401","428"]){
  mode=bad;const n=calls.length;
  await assert.rejects(request(route,{method:"POST",expectedOwner:"a"}));
  assert.equal(calls.length,n+1);
 }
 const n=calls.length;await assert.rejects(request(route,{method:"POST"}));
 assert.equal(calls.length,n);assert.equal(heals,0);
})().catch(e=>{console.error(e);process.exitCode=1});
""")


def test_exact_export_routes_owner_receipt_no_store_and_one_time_redemption():
    """Run the actual route functions against a synthetic in-memory owner."""
    import ast
    from dataclasses import dataclass
    from types import SimpleNamespace

    from fastapi import Depends, FastAPI, HTTPException, Request, Response
    from fastapi.testclient import TestClient
    from app.session.export_store import (EXPORT_PATH_PREFIX, TICKET_TTL_SECONDS,
        ExportTicketStore, content_disposition, session_markdown)

    source = STATIC.parents[1] / "main.py"
    parsed = ast.parse(source.read_text(encoding="utf-8"))
    funcs = [n for n in parsed.body if isinstance(n, ast.FunctionDef) and n.name in
             {"create_export_ticket", "redeem_export_ticket"}]
    assert len(funcs) == 2
    constants = [n for n in parsed.body if isinstance(n, ast.Assign) and
                 any(isinstance(t, ast.Name) and t.id in
                     {"_EXPORT_PRIVATE_HEADERS", "EXPORT_TICKET_INVALID_DETAIL"} for t in n.targets)]
    assert len(constants) == 2
    app = FastAPI()
    issued = ExportTicketStore()

    @dataclass
    class Principal:
        user_id: str

    def require_owner(sid, principal):
        if sid != "synthetic" or principal.user_id != "owner-a":
            raise HTTPException(status_code=404, detail="会话不存在")

    session = {"title": "fixture", "messages": [{"role": "user", "content": "fixture text"}]}
    ns = dict(app=app, Request=Request, Response=Response, HTTPException=HTTPException,
        Principal=Principal, CurrentPrincipal=Depends(lambda: Principal("owner-a")),
        _require_session_owner=require_owner, export_ticket_store=issued,
        EXPORT_PATH_PREFIX=EXPORT_PATH_PREFIX, TICKET_TTL_SECONDS=TICKET_TTL_SECONDS,
        sessions_store=SimpleNamespace(get=lambda sid, owner: session
            if sid == "synthetic" and owner == "owner-a" else None),
        content_disposition=content_disposition, session_markdown=session_markdown)
    exec(compile(ast.Module(body=constants + funcs, type_ignores=[]), str(source), "exec"), ns)
    with TestClient(app) as client:
        path = "/v1/sessions/synthetic/export-ticket"
        for headers in [{"X-Fenver-Expected-Owner": "owner-b"},
                        [("X-Fenver-Expected-Owner", "owner-a"), ("X-Fenver-Expected-Owner", "owner-a")]]:
            refused = client.post(path, headers=headers)
            assert refused.status_code == 409
            assert "no-store" in refused.headers["cache-control"]
        assert issued.pending_count() == 0
        legacy = client.post(path)
        assert legacy.status_code == 200 and "X-Fenver-Export-Owner" not in legacy.headers
        assert "no-store" in legacy.headers["cache-control"]
        current = client.post(path, headers={"X-Fenver-Expected-Owner": "owner-a"})
        assert current.status_code == 200 and current.headers["X-Fenver-Export-Owner"] == "owner-a"
        assert "no-store" in current.headers["cache-control"]
        assert set(current.json()) == {"path", "expires_in"}
        first = client.get(current.json()["path"])
        assert first.status_code == 200 and first.text == session_markdown(session)
        assert "no-store" in first.headers["cache-control"]
        second = client.get(current.json()["path"])
        assert second.status_code == 404 and "no-store" in second.headers["cache-control"]
        assert second.json() == {"detail": "导出链接无效或已过期"}
