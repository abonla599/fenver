"""Local-only read-aloud state and actual menu wiring, simulated speech engine.

No device voice/audio, remote model, user content or account data involved.
"""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

STATIC = Path(__file__).resolve().parents[1] / "app/web/static"
APP = (STATIC / "app.js").read_text()


def run_node(tmp_path, javascript):
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    path = tmp_path / "read-aloud.cjs"
    path.write_text(javascript, encoding="utf-8")
    result = subprocess.run(["node", str(path)], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stderr


def test_read_aloud_local_only_unicode_bounds_and_late_callbacks(tmp_path):
    module = json.dumps(str(STATIC / "read-aloud.js"))
    run_node(tmp_path, "const {createReader,splitText,chooseLocalVoice}=require(" + module + ");\n" + r"""
const assert=require('node:assert/strict');
const remote={voiceURI:'remote',name:'Remote',lang:'zh-CN',localService:false,default:true};
const missing={voiceURI:'missing',name:'Missing',lang:'zh-CN'};
const english={voiceURI:'en',name:'English',lang:'en-US',localService:true};
const chinese={voiceURI:'zh',name:'Chinese',lang:'zh-CN',localService:true};
let voices=[remote,missing,english,chinese], spoken=[], cancelled=0, timers=new Map(), nextTimer=0;
const synth={getVoices:()=>voices,speak:u=>spoken.push(u),cancel(){cancelled++;spoken.at(-1)?.onerror?.()}};
class Utterance {constructor(text){this.text=text}}
const reader=createReader(synth,Utterance,{setTimer:(f)=>{timers.set(++nextTimer,f);return nextTimer},clearTimer:i=>timers.delete(i)});
let current=true, notices=[];
const notify=reason=>notices.push(reason);
assert.equal(chooseLocalVoice([remote,missing,english],'zh'),null);
assert.equal(chooseLocalVoice(voices,'zh'),chinese);
const content='这是合成测试🙂，'.repeat(50);
assert.equal(splitText(content).join(''),content);
assert(splitText(content).every(p=>[...p].length<=180&&!/^[\uDC00-\uDFFF]|[\uD800-\uDBFF]$/.test(p)));
assert.deepEqual(splitText('x'.repeat(32001)),[]);
assert.equal(reader.start('a',content,()=>current,notify),'started');
assert.equal(spoken.length,1);assert.equal(spoken[0].voice,chinese);
const first=spoken[0];first.onend();assert.equal(spoken.length,2);
first.onend();assert.equal(spoken.length,2);
const second=spoken[1];current=false;second.onend();
assert.equal(spoken.length,2);assert.equal(cancelled,1);assert.equal(notices.at(-1),'stopped');
current=true;voices=[remote,missing,english];
assert.equal(reader.start('b','中文',()=>current,notify),'no_local_voice');
assert.equal(spoken.length,2);
voices=[remote,missing,english,chinese];
assert.equal(reader.start('b',content,()=>current,notify),'started');
const third=spoken.at(-1);voices=[remote,english];
third.onend();assert.equal(notices.at(-1),'no_local_voice');assert.equal(spoken.length,3);
voices=[english,chinese];
assert.equal(reader.start('c','Hello, world.',()=>current,notify),'started');
assert.equal(spoken.at(-1).voice,english);
assert.equal(reader.start('c','Hello, world.',()=>current,notify),'stopped');
assert.equal(notices.at(-1),'stopped');
assert.equal(reader.start('d','中文',()=>current,notify),'started');
spoken.at(-1).onend();assert.equal(notices.at(-1),'finished');assert(!reader.active('d'));
assert.equal(reader.start('e','中文',()=>current,notify),'started');
const timed=spoken.at(-1);[...timers.values()][0]();assert.equal(notices.at(-1),'error');
timed.onend();assert.equal(notices.at(-1),'error');assert.equal(timers.size,0);
assert.equal(reader.start('f','中文',()=>false,notify),'unavailable');
assert.equal(reader.start('f',' ',()=>true,notify),'invalid');
""")


def test_message_read_aloud_action_binds_current_route_and_stop(tmp_path):
    body = APP.split("async function onTool(", 1)[1].split("\n// Editing is an explicit", 1)[0]
    actual = "async function onTool(" + body
    module = json.dumps(str(STATIC / "read-aloud.js"))
    run_node(tmp_path, "const {createReader}=require(" + module + ");\n" + r"""
const assert=require('node:assert/strict');
const m={role:'assistant',content:'合成回答。',transient:false}, state={messages:[m],streaming:false};
const voice={armed:false,active:false};
let current=true, statuses=[], spoken=[], cancelled=0;
const button={isConnected:true,textContent:'本机朗读'};
const stop={hidden:true,classList:{toggle(){}},onclick:null};
const $=id=>id==='readAloudStop'?stop:null;
const scope={owner:'fixture',sid:'session',epoch:1};
const composerScope=()=>scope, sameMessageScope=()=>current, sameComposerRoute=()=>current;
const document={visibilityState:'visible'};
const isServerEvent=row=>!!row.task_result_id;
const setStatus=(message,error)=>statuses.push({message,error});
const local={voiceURI:'local',name:'local',lang:'zh-CN',localService:true};
const synth={getVoices:()=>[local],speak:u=>spoken.push(u),cancel(){cancelled++}};
globalThis.FenverReadAloud=createReader(synth,class {constructor(text){this.text=text}});
""" + actual + r"""
(async()=>{
  await onTool('readLocal',0,button,m,scope);
  assert.equal(spoken.length,1);assert.equal(spoken[0].text,m.content);
  assert.equal(button.textContent,'停止朗读');assert.equal(stop.hidden,false);
  stop.onclick();assert.equal(stop.hidden,true);assert.equal(button.textContent,'本机朗读');
  assert.equal(cancelled,1);
  state.composerAuthBlocked=true;await onTool('readLocal',0,button,m,scope);
  assert.equal(spoken.length,1);state.composerAuthBlocked=false;
  voice.active=true;await onTool('readLocal',0,button,m,scope);
  assert.equal(spoken.length,1);voice.active=false;
  current=false;await onTool('readLocal',0,button,m,scope);
  assert.equal(spoken.length,1);current=true;
  m.task_result_id='synthetic';await onTool('readLocal',0,button,m,scope);
  assert.equal(spoken.length,1);delete m.task_result_id;
  m.transient=true;await onTool('readLocal',0,button,m,scope);
  assert.equal(spoken.length,1);m.transient=false;
  await onTool('readLocal',0,button,m,scope);
  assert.equal(spoken.length,2);spoken[1].onend();assert.equal(stop.hidden,true);
  assert.equal(button.textContent,'本机朗读');
})().catch(e=>{console.error(e);process.exit(1)})
""")


def test_read_aloud_shell_and_lifecycle_wiring():
    html = (STATIC / "index.html").read_text()
    sw = (STATIC / "sw.js").read_text()
    assert html.index('src="read-aloud.js"') < html.index('src="app.js"')
    assert '"read-aloud.js"' in sw
    assert 'id="readAloudStop" aria-label="停止本机朗读" hidden' in html
    assert "read.dataset.act = \"readLocal\"" in APP
    assert 'globalThis.FenverReadAloud?.stop();\n  closeMessageMenu();' in APP
    assert 'function resetMessageScope() {\n  globalThis.FenverReadAloud?.stop();' in APP
    assert 'function voiceStart(scope) {\n  if (!VOICE_SR || !voiceScopeCurrent(scope)) return false;\n  globalThis.FenverReadAloud?.stop();' in APP
    source = (STATIC / "read-aloud.js").read_text()
    assert 'root.document.visibilityState === "hidden"' in source
    assert 'root.addEventListener("pagehide", reader.stop)' in source
    assert "fetch(" not in source and "localStorage" not in source
