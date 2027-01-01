"""Single answer local document export: bounded canonical content, no server or model."""
from pathlib import Path
import shutil
import subprocess

import pytest

APP = (Path(__file__).resolve().parents[1] / "app/web/static/app.js").read_text()

def test_answer_download_local_payload_and_scope(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable")
    helper = APP[APP.index("function canDownloadAnswer("):APP.index("function scrollBottom(")]
    action = APP[APP.index("async function onTool("):APP.index("// Editing is an explicit")]
    script = """
const assert = require('node:assert/strict');
const m={role:'assistant',content:'# 模拟报告\\n\\n第一段🙂\\n第二段',message_ref:'ref',message_id:'id'};
const state={messages:[m],streaming:false,composerAuthBlocked:false,switching:false};
const scope={sid:'s',owner:'o',epoch:1};
const window={}; const SHELL={present:false};
let current=true, ready=true, clickFails=false, urls=[], revoked=[], clicks=[], removed=0, notices=[], timers=[];
const sameMessageScope=()=>current, composerScope=()=>scope, sameComposerScope=()=>ready;
const isServerEvent=r=>!!r.task_result_id;
const setStatus=(text,error)=>notices.push({text,error});
const document={visibilityState:'visible',body:{appendChild(){}},createElement:()=>({
    download:'',click(){if(clickFails)throw Error('fixture');clicks.push({url:this.href,name:this.download})},remove(){removed++}
})};
const URL={createObjectURL(blob){urls.push(blob);return 'blob:test-'+urls.length},revokeObjectURL(url){revoked.push(url)}};
const setTimeout=(cb)=>{timers.push(cb)};
const btn={isConnected:true};
""" + helper + action + """
(async()=>{
 assert(canDownloadAnswer(m));
 await onTool('downloadAnswer',0,btn,m,scope);
 assert.equal(clicks.length,1);
 assert.equal(clicks[0].name,'Fenver-回答.md');
 assert.equal(await urls[0].text(),m.content);
 assert.equal(urls[0].type,'text/markdown;charset=utf-8');
 assert.equal(removed,1);
 assert.equal(revoked.length,0); timers.shift()(); assert.deepEqual(revoked,['blob:test-1']);
 for(const bad of [{role:'user'},{transient:true},{ref_unverified:true},{task_result_id:'task'},
    {message_ref:null},{message_id:null},{content:' '},{content:'x'.repeat(200001)},{content:'\\uD800'}]){
   const original={...m};Object.assign(m,bad);
   assert(!canDownloadAnswer(m),JSON.stringify(bad).slice(0,100));await onTool('downloadAnswer',0,btn,m,scope);
   for(const k of Object.keys(m))delete m[k];Object.assign(m,original);
 }
 for(const [key,value] of [['streaming',true],['composerAuthBlocked',true],['switching',true]]){
   state[key]=value;await onTool('downloadAnswer',0,btn,m,scope);state[key]=false;
 }
 current=false;await onTool('downloadAnswer',0,btn,m,scope);current=true;
 ready=false;await onTool('downloadAnswer',0,btn,m,scope);ready=true;
 await onTool('downloadAnswer',0,btn,m,null);await onTool('downloadAnswer',0,btn,null,scope);
 btn.isConnected=false;await onTool('downloadAnswer',0,btn,m,scope);btn.isConnected=true;
 SHELL.present=true;assert(!canDownloadAnswer(m));await onTool('downloadAnswer',0,btn,m,scope);SHELL.present=false;
 window.AssistantShell={};assert(!canDownloadAnswer(m));await onTool('downloadAnswer',0,btn,m,scope);delete window.AssistantShell;
 assert.equal(clicks.length,1);assert.equal(urls.length,1);
 document.visibilityState='hidden';await onTool('downloadAnswer',0,btn,m,scope);document.visibilityState='visible';
 assert.equal(clicks.length,1);
 clickFails=true;await onTool('downloadAnswer',0,btn,m,scope);
 assert.equal(clicks.length,1);assert.equal(urls.length,2);
 assert.deepEqual(revoked,['blob:test-1','blob:test-2']);
 assert.equal(notices.at(-1).error,true);assert.equal(timers.length,0);
})().catch(e=>{console.error(e);process.exit(1)});
"""
    p=tmp_path/"answer-download.cjs";p.write_text(script,encoding="utf-8")
    result=subprocess.run([node,str(p)],capture_output=True,text=True,timeout=15)
    assert result.returncode==0,result.stderr

def test_answer_download_is_optional_existing_message_menu_action():
    assert 'download.dataset.act = "downloadAnswer"' in APP
    assert 'if (complete && canDownloadAnswer(m))' in APP
    assert 'tools.appendChild(download)' in APP
    assert 'if (act === "downloadAnswer")' in APP
