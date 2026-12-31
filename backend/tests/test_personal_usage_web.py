"""Deterministic local owner-scope/display tests; full HTTP/browser cases are separate."""
import ast
from pathlib import Path
from types import SimpleNamespace
import re
import shutil
import subprocess
import unittest

from fastapi import HTTPException, Request, Response
from app.core import usage_readout

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "app/web/static"


class PersonalUsageContract(unittest.TestCase):
    def test_actual_route_function_scope_and_legacy_contract(self):
        """Evaluate the exact route body with a synthetic ledger; no app import or disk ledger."""
        source=ROOT/"app/core/auth_router.py"
        parsed=ast.parse(source.read_text())
        func=next(n for n in parsed.body if isinstance(n,ast.FunctionDef) and n.name=="my_usage")
        func.decorator_list=[]
        observed=[]
        ledger=SimpleNamespace(FIELDS=("calls","total_tokens","unknown_usage"),
            personal_snapshot_for_user=lambda owner,day:observed.append((owner,day)) or ([], [], None))
        ns=dict(Request=Request,Response=Response,Principal=object,CurrentPrincipal=None,
            HTTPException=HTTPException,_DAY_RE=re.compile(r"^\d{4}-\d{2}-\d{2}$"),
            _today=lambda:"2026-12-31",usage=ledger,usage_readout=usage_readout,
            _my_provider_name=lambda name:name)
        exec(compile(ast.Module(body=[func],type_ignores=[]),str(source),"exec"),ns)
        route=ns["my_usage"]
        def request(values):
            return Request({"type":"http","headers":[
                (b"x-fenver-expected-owner",value.encode()) for value in values]})
        principal=SimpleNamespace(user_id="current")
        for values in (["old"],["current","current"],["current","other"]):
            with self.assertRaises(HTTPException) as failure:
                route(request(values),Response(),principal=principal)
            self.assertEqual(failure.exception.status_code,409)
        self.assertEqual(observed,[])
        response=Response()
        data=route(request(["current"]),response,principal=principal)
        self.assertEqual(response.headers["X-Fenver-Usage-Owner"],"current")
        self.assertEqual(response.headers["Cache-Control"],"no-store")
        self.assertEqual(observed,[("current","2026-12-31")])
        legacy=Response()
        old=route(request([]),legacy,principal=principal)
        self.assertEqual(data,old)
        self.assertNotIn("X-Fenver-Usage-Owner",legacy.headers)

    @unittest.skipUnless(shutil.which("node"),"Node unavailable")
    def test_actual_page_lifecycle_and_lower_bound(self):
        js=(STATIC/"personal-usage-page.js").read_text()
        driver=r"""
const assert=require("node:assert/strict");
const element=()=>({children:[],value:"",textContent:"",disabled:false,
  replaceChildren(){this.children=[]},append(...items){this.children.push(...items)}});
const els={};const $=id=>els[id]||(els[id]=element());
global.document={createElement:()=>element()};
let owner="a",generation=1,origin="https://fixture.invalid",shown=true;
let pending=[], aborts=0, calls=[];
const API={personalUsage(o,d,signal){calls.push([o,d]);signal.addEventListener("abort",()=>aborts++);
  return new Promise((resolve,reject)=>pending.push({resolve,reject}));}};
const page=createPersonalUsagePage({$,API,scope:()=>owner?{owner,generation,origin}:null,visible:()=>shown});
page.bind();
function response(day="2026-12-31",unknown=1,count=1) {
 const row={provider:{id:"p",name:"<b>not markup</b>"},paid_by:"operator",
   calls:count,total_tokens:8*count,unknown_usage:unknown,tokens_are_floor:unknown>0};
 return {day,days:["2026-12-30","2026-12-31"],rows:count?[row]:[],
   totals:{calls:count,total_tokens:8*count,unknown_usage:unknown,tokens_are_floor:unknown>0}};
}
(async()=>{
 let p=page.show();pending.shift().resolve(response());await p;
 assert.equal($("personalUsageTokens").textContent,"至少 8");
 assert.equal($("personalUsageRows").children[0].children[0].textContent,"<b>not markup</b>");
 assert.equal($("personalUsageStatus").textContent.includes("下限"),true);
 assert.match($("personalUsageRows").children[0].children[1].textContent,/最近一次/);
 assert.equal($("personalUsageOutcomes").textContent,"未返回明细");
 assert.equal($("personalUsageTokenDetails").textContent,"未返回明细");
 const history = response();
 history.daily_history=Array.from({length:7},(_,i)=>({day:`2026-12-${25+i}`,calls:0,total_tokens:0,unknown_usage:0}));
 Object.assign(history.daily_history[6],{calls:1,total_tokens:8,unknown_usage:1});
 p=page.refresh();pending.shift().resolve(history);await p;
 assert.equal($("personalUsageHistory").children.length,8);
 assert.match($("personalUsageHistory").children[7].textContent,/至少 8 Token/);
 history.daily_history[6].total_tokens=9;
 p=page.refresh();pending.shift().resolve(history);await p;
 assert.equal($("personalUsageHistory").children.length,0);
 assert.equal($("personalUsageTokens").textContent,"至少 8");

 let extended=response("2026-12-31",1,2);
 Object.assign(extended.rows[0],{ok:1,failed:1,prompt_tokens:12,completion_tokens:4});
 Object.assign(extended.totals,{ok:1,failed:1,prompt_tokens:12,completion_tokens:4});
 p=page.refresh();pending.shift().resolve(extended);await p;
 assert.equal($("personalUsageOutcomes").textContent,"成功 1 / 失败 1");
 assert.equal($("personalUsageTokenDetails").textContent,"至少 12 / 至少 4");
 extended.totals.failed=0;extended.totals.prompt_tokens=99;
 p=page.refresh();pending.shift().resolve(extended);await p;
 assert.equal($("personalUsageOutcomes").textContent,"未能核对");
 assert.equal($("personalUsageTokenDetails").textContent,"未能核对");
 assert.equal($("personalUsageCalls").textContent,"2");
 $("personalUsageDay").value="2026-12-30";
 p=$("personalUsageDay").onchange();pending.shift().resolve(response("2026-12-30",0,0));await p;
 assert.equal($("personalUsageTokens").textContent,"0");
 assert.match($("personalUsageStatus").textContent,/没有记录/);
 p=page.refresh();pending.shift().resolve(response("2026-12-31",0,0));await p;
 assert.equal($("personalUsageTokens").textContent,"—"); // stale date
 p=page.show();const old=pending.shift();owner="b";generation++;
 const newer=page.show();pending.shift().resolve(response("2026-12-31",0,0));await newer;
 old.resolve(response());await p;
 assert.equal($("personalUsageTokens").textContent,"0");
 assert.deepEqual(calls.at(-1),["b",""]);
 p=page.show();const hidden=pending.shift();shown=false;page.reset();hidden.resolve(response());await p;
 assert.equal($("personalUsageTokens").textContent,"—");
 assert.equal($("personalUsageRows").children.length,0);assert.equal($("personalUsageHistory").children.length,0);assert.ok(aborts>=2);
 shown=true;p=page.show();pending.shift().reject(Error("network"));await p;
 assert.equal($("personalUsageTokens").textContent,"—");
 assert.match($("personalUsageStatus").textContent,/无法核对/);
 p=page.show();let bad=response();bad.totals.total_tokens=99;pending.shift().resolve(bad);await p;
 assert.equal($("personalUsageTokens").textContent,"—");
 owner="";const before=calls.length;await page.show();assert.equal(calls.length,before);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        result=subprocess.run(["node","-e",js+driver],capture_output=True,text=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr)

    @unittest.skipUnless(shutil.which("node"),"Node unavailable")
    def test_actual_api_receipt_guard_no_legacy_or_cross_account_retry(self):
        source=(STATIC/"api.js").read_text()
        start=source.index("  async function request(")
        end=source.index("\n  async function ",start+10)
        function=source[start:end]
        # Only this exact request function and isolated synthetic fetch for GET.
        driver=r"""
const assert=require("node:assert/strict");
const authHeaders=()=>({}),csrfHeaders=()=>({});
const NetMinder={note(){},ok(){}};
const noteSessionExpiry=()=>{},sessionTick=()=>{};
const parseError=async res=>Object.assign(new Error("failed"),{status:res.status});
let calls=[], mode="ok";
global.fetch=async(path,opts)=>{
 calls.push({path,opts});
 const headers={"Cache-Control":mode==="cached"?"max-age=300":mode==="mixed"?"no-store, public":"no-store",
  "X-Fenver-Usage-Owner":mode==="other"?"b":mode==="old"?null:"a"};
 return {status:mode==="401"?401:200,ok:mode!=="401",
   headers:{get:k=>headers[k]??null},json:async()=>({totals:{calls:23}})};
};
(async()=>{
 const result=await request("/v1/me/usage",{expectedOwner:"a"});
 assert.equal(result.totals.calls,23);
 assert.equal(calls[0].opts.headers["X-Fenver-Expected-Owner"],"a");
 assert.equal(calls[0].opts.cache,"no-store");
 assert.equal(calls[0].opts.redirect,"error");
 assert.equal(calls[0].opts.credentials,"same-origin");
 for(const bad of ["old","cached","mixed","other","401"]){
  mode=bad;const n=calls.length;
  await assert.rejects(request("/v1/me/usage?day=2026-12-31",{expectedOwner:"a"}));
  assert.equal(calls.length,n+1);
 }
 const n=calls.length;await assert.rejects(request("/v1/me/usage",{}));
 assert.equal(calls.length,n);
})().catch(e=>{console.error(e);process.exitCode=1});
"""
        result=subprocess.run(["node","-e",function+driver],capture_output=True,text=True,timeout=15)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_asset_and_optional_entry_contract(self):
        html=(STATIC/"index.html").read_text()
        js=(STATIC/"app.js").read_text()
        worker=(STATIC/"sw.js").read_text()
        self.assertIn('class="set-row hidden" id="rowPersonalUsage"',html)
        self.assertIn('src="personal-usage-page.js"',html)
        self.assertIn('"personal-usage-page.js"',worker)
        self.assertIn("typeof createPersonalUsagePage",js)
        self.assertIn("personalUsagePage?.reset()",js)
        self.assertIn("state.composerAuthGeneration",js)
