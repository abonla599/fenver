"""Local editable copy, never mutate canonical conversation or send network requests."""
from pathlib import Path
import shutil
import subprocess
import pytest

APP = (Path(__file__).resolve().parents[1] / "app/web/static/app.js").read_text()

def test_local_copy_editor_contract():
    assert 'editCopy.dataset.act = "editAnswerCopy"' in APP
    assert 'state.answerCopyDraft = null;' in APP[APP.index("function resetMessageScope("):APP.index("function messageScope(")]
    assert 'state.answerCopyDraft' in APP[APP.index("function webBuildBusy("):APP.index("function watchWebBuild(")]

def test_local_copy_editor_isolated_state(tmp_path):
    node=shutil.which("node")
    if not node: pytest.skip("Node unavailable")
    helper=APP[APP.index("function canDownloadAnswer("):APP.index("function scrollBottom(")]
    script="""
const assert=require('node:assert/strict');
const m={role:'assistant',content:'# 原始中文🙂',message_ref:'r',message_id:'i'};
const scope={sid:'one',owner:'owner',epoch:2,authGen:0,origin:'local'};
const state={messages:[m],streaming:false,composerAuthBlocked:false,switching:false};
let valid=true, downloads=[], notices=[], closed=0, revoked=[];
const window={}, SHELL={present:false};
const sameMessageScope=()=>valid, sameComposerScope=()=>valid, sameComposerRoute=()=>valid;
const composerScope=()=>scope, isServerEvent=m=>!!m.task_result_id;
const closeMessageMenu=()=>{closed++}, setStatus=(...a)=>notices.push(a);
function elem(tag){
 return {tagName:tag.toUpperCase(),children:[],isConnected:true,value:'',download:'',
  append(...v){this.children.push(...v);v.forEach(x=>x.parent=this)},
  appendChild(v){this.append(v)},setAttribute(){},focus(){this.focused=true},
  remove(){this.isConnected=false;if(this.parent)this.parent.children=this.parent.children.filter(x=>x!==this)},
  querySelector(sel){return this.children.find(x=>x.className===sel.slice(1))||null},
  click(){downloads.push(this.href)}};
}
const document={visibilityState:'visible',createElement:elem,body:elem('body')};
const URL={createObjectURL(blob){downloads.push(blob);return 'blob:test'},revokeObjectURL:url=>revoked.push(url)};
const setTimeout=()=>{};
""" + helper + """
(async()=>{
 const row=elem('div');
 assert(beginAnswerCopyEdit(row,0,m,scope));
 const first=state.answerCopyDraft;
 assert(first);assert.equal(first.text,m.content);
 let panel=row.children.at(-1), box=panel.children.find(x=>x.tagName==='TEXTAREA');
 let save=panel.children.find(x=>x.textContent==='下载文稿'); const oldSave=save;
 box.value='# 编辑后的文稿\\n测试🙂';box.oninput();
 assert.equal(first.text,box.value);assert.equal(m.content,'# 原始中文🙂');
 // Re-render an identical canonical row without losing local edits.
 state.messages=[{...m}];const replacement=elem('div');
 mountAnswerCopyEditor(replacement,0,state.messages[0]);
 panel=replacement.children.at(-1);box=panel.children.find(x=>x.tagName==='TEXTAREA');
 save=panel.children.find(x=>x.textContent==='下载文稿');
 assert.equal(box.value,first.text);
 oldSave.onclick();assert.equal(downloads.length,0);
 // Old DOM and stale account cannot download.
 row.isConnected=false;valid=false;save.onclick();valid=true;
 assert.equal(downloads.length,0);
 state.streaming=true;save.onclick();state.streaming=false;
 assert.equal(downloads.length,0);
 box.value='\\uD800';save.onclick();assert.equal(downloads.length,0);
 box.value='x'.repeat(200001);save.onclick();assert.equal(downloads.length,0);
 box.value='# 修改🙂';save.onclick();
 assert.equal(await downloads[0].text(),'# 修改🙂');
 assert.equal(state.messages[0].content,m.content);assert.equal(first.text,'# 修改🙂');
 const dismiss=panel.children.find(x=>x.textContent==='取消编辑');
 dismiss.onclick();assert.equal(state.answerCopyDraft,null);
 assert.equal(replacement.children.length,0);
 // no user message, task event, cross-session, hidden tab.
 for(const patch of [{role:'user'},{task_result_id:'t'},{ref_unverified:true}]){
   state.messages=[{...m,...patch}];assert(!beginAnswerCopyEdit(elem('div'),0,state.messages[0],scope));
 }
 valid=false;state.messages=[m];assert(!beginAnswerCopyEdit(elem('div'),0,m,scope));valid=true;
 document.visibilityState='hidden';assert(!beginAnswerCopyEdit(elem('div'),0,m,scope));
})().catch(e=>{console.error(e);process.exit(1)});
"""
    p=tmp_path/"copy-editor.cjs";p.write_text(script,encoding="utf-8")
    r=subprocess.run([node,str(p)],capture_output=True,text=True,timeout=15)
    assert r.returncode==0,r.stderr
