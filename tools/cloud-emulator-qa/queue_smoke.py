#!/usr/bin/env python3
"""Genuine UI-driven staging queue using only the isolated synthetic fixture."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import ssl
import subprocess
import time
from urllib.request import Request, urlopen
from xml.etree.ElementTree import ParseError
from staging_gate_smoke import adb, ui, node_matches, wait_label, evidence, EXPECTED, SERIAL, run

FIRST="qafirst"
SECOND="qasecond"
THIRD="qathird"
EDITED="qasecondedited"
HANDLE="长按拖动调整发送顺序"
EDIT="编辑排队消息"
QUEUE="加入接力队列"

def bounds(node):
    m = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]",node.get("bounds",""))
    if not m:
        raise RuntimeError("Unusable UI bounds")
    x1,y1,x2,y2=map(int,m.groups())
    if x2<=x1 or y2<=y1:
        raise RuntimeError("Empty UI bounds")
    return (x1+x2)//2,(y1+y2)//2

def tap(node):
    x,y=bounds(node)
    adb("shell","input","tap",str(x),str(y))

def single(root,label):
    matches=node_matches(root,label)
    if len(matches)!=1:
        raise RuntimeError(f"Expected unique UI label {label!r}, found {len(matches)}")
    return matches[0]

def choose_clickable(root, label):
    matches=node_matches(root,label)
    # Heading and button can share a label. Resolve only the actual control.
    clickable=[m for m in matches if m.get("clickable")=="true"]
    if len(clickable)==1:
        return clickable[0]
    if len(matches)==1:
        return matches[0]
    raise RuntimeError(f"Ambiguous UI control {label!r}")

def click(label):
    root,_,_=wait_label(label)
    tap(choose_clickable(root,label))

def click_login_submit():
    # AuthHeading and AuthGo both display 登录. The actual submit action
    # is the lower primary control, immediately above the navigation links.
    root,_=snapshot_for(["登录","忘记密码","立即注册"])
    matches=[n for n in node_matches(root,"登录") if n.get("enabled")=="true"]
    nav_y=min(bounds(single(root,"忘记密码"))[1],bounds(single(root,"立即注册"))[1])
    button_matches=[n for n in matches if n.get("class")=="android.widget.Button"
                    and bounds(n)[1]<nav_y]
    if button_matches:
        by_bounds={n.get("bounds"):n for n in button_matches}
        if len(by_bounds)==1:
            tap(next(iter(by_bounds.values())))
            return
    # Some Compose versions export the primary control's label without
    # the Android Button class. The form layout still distinguishes it
    # from the heading. Require an unambiguous lower location.
    below_heading=[n for n in matches if bounds(n)[1]<nav_y]
    by_bounds={n.get("bounds"):n for n in below_heading}
    ranked=sorted(by_bounds.values(),key=lambda n:bounds(n)[1],reverse=True)
    if len(ranked)>=2 and bounds(ranked[0])[1]>bounds(ranked[1])[1]:
        tap(ranked[0])
        return
    diagnostics=[{k:n.get(k) for k in ("class","clickable","enabled","bounds")}
                 for n in matches]
    raise RuntimeError("Login submit control not unique: "+json.dumps(diagnostics))

def type_text(value):
    # Restricted to synthetic alphanumeric credentials and test data.
    if not re.fullmatch(r"[A-Za-z0-9]+", value):
        raise RuntimeError("Unexpected fixture input")
    try:
        adb("shell","input","text",value)
    except subprocess.SubprocessError:
        # Do not leak generated test credentials into errors/logs.
        raise RuntimeError("ADB text entry failed") from None

def snapshot_for(labels,seconds=35):
    deadline=time.monotonic()+seconds
    while time.monotonic()<deadline:
        try:
            root,xml=ui()
        except (subprocess.SubprocessError,ValueError,ParseError):
            time.sleep(1);continue
        if all(node_matches(root,label) for label in labels):
            return root,xml
        time.sleep(1)
    raise RuntimeError("Expected synthetic UI controls not visible")

def hide_ime():
    # Do not press global back unless the keyboard is actually visible.
    state=adb("shell","dumpsys","input_method")
    if re.search(r"(?:mInputShown|mIsInputViewShown)=true",state):
        adb("shell","input","keyevent","KEYCODE_BACK")
        time.sleep(.7)

def composer_editors(root):
    return [n for n in root.iter("node") if n.get("class")=="android.widget.EditText"
            and n.get("enabled")=="true"]

def composer_diagnostics(root):
    # The auth form is gone before this is called. Report only control shape
    # and synthetic input presence, not arbitrary text/content descriptions.
    editors=composer_editors(root)
    return {"editors":[{"focused":n.get("focused"),"bounds":n.get("bounds"),
                        "synthetic_text":n.get("text","") in (FIRST,SECOND,THIRD,EDITED),
                        "length":len(n.get("text",""))} for n in editors],
            "composer_placeholder":bool(node_matches(root,"问问 Fenver")),
            "send":bool(node_matches(root,"发送消息")),
            "queue":bool(node_matches(root,QUEUE))}

def placeholder_intersection(root):
    # A Compose text label and its merged semantics node may both match the
    # same placeholder during the collapse transition. Click only a shared
    # physical area; disjoint/transitioning nodes must settle first.
    rectangles=[]
    for node in node_matches(root,"问问 Fenver"):
        m=re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]",node.get("bounds",""))
        if m:
            rect=tuple(map(int,m.groups()))
            if rect[2]>rect[0] and rect[3]>rect[1]:
                rectangles.append(rect)
    if not rectangles:
        return None
    x1=max(r[0] for r in rectangles); y1=max(r[1] for r in rectangles)
    x2=min(r[2] for r in rectangles); y2=min(r[3] for r in rectangles)
    return ((x1+x2)//2,(y1+y2)//2) if x2>x1 and y2>y1 else None

def focused_composer():
    # Prefer the actual editable field when already mounted; otherwise tap
    # the stable collapsed placeholder and wait for real focus.
    deadline=time.monotonic()+25
    tapped_placeholder=False
    editor_attempts=0
    last_editor_tap=0
    while time.monotonic()<deadline:
        root,_=ui()
        editors=composer_editors(root)
        if any(n.get("focused")=="true" for n in editors):
            return
        if len(editors)==1 and editor_attempts<2 and time.monotonic()-last_editor_tap>2:
            tap(editors[0])
            editor_attempts+=1; last_editor_tap=time.monotonic()
        elif not editors and not tapped_placeholder:
            point=placeholder_intersection(root)
            if point:
                adb("shell","input","tap",str(point[0]),str(point[1]))
                tapped_placeholder=True
        time.sleep(.6)
    raise RuntimeError("Composer did not focus: "+json.dumps(composer_diagnostics(root),ensure_ascii=False))

def add_message(text, send_label):
    focused_composer()
    time.sleep(.4)
    type_text(text)
    # Wait for actual editor content and enabled action; report bounded
    # diagnostic shape if the input or send-lane transition fails.
    deadline=time.monotonic()+35
    while time.monotonic()<deadline:
        root,_=ui()
        editor_has_text=any(n.get("text")==text for n in composer_editors(root))
        if editor_has_text and node_matches(root,send_label):
            button=choose_clickable(root,send_label)
            if button.get("enabled")=="true":
                tap(button)
                return
        time.sleep(.6)
    raise RuntimeError("Composer send unavailable: "+json.dumps(composer_diagnostics(root),ensure_ascii=False))

def admission_diagnostics(state):
    # Only fixture-safe route/status, synthetic identifiers and boolean shape;
    # never output credentials, headers, authorization or arbitrary UI text.
    rows=state.get("sessions",[])
    return {"calls":state.get("calls",[]),"session_count":len(rows),
            "session_shapes":[[{"role":m.get("role"),"content_length":len(m.get("content","")),
                               "expected_prompt":m.get("content") in (FIRST,SECOND,THIRD,EDITED)}
                               for m in session] for session in rows],
            "http_events":state.get("http_events",[]),
            "model_checks":state.get("model_checks",[]),
            "forbidden_calls":state.get("forbidden_calls"),
            "egress_blocks":state.get("egress_blocks")}

def row_control(root, label, row_text):
    row_y=bounds(single(root,row_text))[1]
    controls=node_matches(root,label)
    if not controls:
        raise RuntimeError(f"Missing row control {label!r}")
    scores=sorted((abs(bounds(n)[1]-row_y),i,n) for i,n in enumerate(controls))
    if len(scores)>1 and scores[0][0]==scores[1][0]:
        raise RuntimeError("Row control ambiguous")
    if scores[0][0]>35:
        raise RuntimeError("Row control not aligned with its text")
    return scores[0][2]

def ordered(root, first, second):
    return bounds(single(root,first))[1]<bounds(single(root,second))[1]

def long_drag(src,dst):
    x,y=bounds(src)
    tx,ty=bounds(dst)
    # Real touch sequence: DOWN, long hold, successive MOVE events, UP.
    steps=[f"cmd input motionevent DOWN {x} {y}","sleep 0.8"]
    for i in range(1,9):
        nx=round(x+(tx-x)*i/8);ny=round(y+(ty-y)*i/8)
        steps.extend([f"cmd input motionevent MOVE {nx} {ny}","sleep 0.1"])
    steps.append(f"cmd input motionevent UP {tx} {ty}")
    adb("shell"," && ".join(steps),seconds=20)

def call_fixture(token, ca, path, method="GET"):
    request=Request("https://127.0.0.1:18000/v1/__fixture/"+path,
                    headers={"Authorization":"Bearer "+token}, method=method,
                    data=b"" if method=="POST" else None)
    context=ssl.create_default_context(cafile=str(ca))
    with urlopen(request,context=context,timeout=8) as response:
        if response.status!=200 or response.headers.get_all("X-Fenver-Environment")!=["staging"]:
            raise RuntimeError("Fixture marker missing")
        return json.load(response)

def final_reply_ui(out: Path, expected: str):
    deadline=time.monotonic()+35
    moved=False
    root,xml=ui()
    normalize=lambda value: " ".join((value or "").split())
    while time.monotonic()<deadline:
        root,xml=ui()
        # Compose/Markdown can combine a wrapped reply into a longer semantic
        # label. Require the actual reply in one visible semantic node.
        visible=[normalize(n.get("text") or n.get("content-desc")) for n in root.iter("node")]
        if any(expected in item for item in visible):
            return root,xml
        arrows=node_matches(root,"回到底部")
        if arrows and not moved:
            tap(choose_clickable(root,"回到底部"))
            moved=True
        time.sleep(1)
    evidence(out,"07_final_reply_visibility_failure",xml)
    raise RuntimeError("Persisted final reply is not visible after bottom navigation")

def persisted_ok(state):
    expected=[FIRST,THIRD,EDITED]
    if state.get("calls")!=expected or state.get("forbidden_calls")!=0 or state.get("first_released") is not True:
        return False
    if state.get("egress_blocks")!=1:
        return False
    if len(state.get("sessions",[]))!=1:
        return False
    rows=state["sessions"][0]
    if len(rows)!=6:
        return False
    ids=[]
    for i,text in enumerate(expected):
        user,reply=rows[2*i],rows[2*i+1]
        if user["role"]!="user" or user["content"]!=text:
            return False
        if reply["role"]!="assistant" or reply["content"]!="Synthetic reply "+text:
            return False
        if not reply["message_id"]:
            return False
        ids.append(reply["message_id"])
    return len(set(ids))==3

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--ready",type=Path,required=True)
    p.add_argument("--ca",type=Path,required=True)
    p.add_argument("--evidence",type=Path,required=True)
    a=p.parse_args()
    if os.environ.get("ANDROID_SERIAL")!=SERIAL or adb("shell","getprop","ro.kernel.qemu").strip()!="1":
        raise RuntimeError("Refusing non-designated emulator")
    config=json.loads(a.ready.read_text())
    token=config["token"]
    if not re.fullmatch(r"[A-Za-z0-9_-]{30,150}",token):
        raise RuntimeError("Invalid fixture token")
    a.evidence.mkdir(parents=True,exist_ok=True)
    initial=call_fixture(token,a.ca,"evidence")
    if initial["calls"] or initial["sessions"] or not initial["synthetic_only"] or initial["first_released"]:
        raise RuntimeError("Fixture not empty")
    if initial["source_commit"]!=run(["git","rev-parse","HEAD"]).strip() or initial["source_tree"]!=run(["git","rev-parse","HEAD^{tree}"]).strip():
        raise RuntimeError("Fixture candidate mismatch")
    activity=adb("shell","cmd","package","resolve-activity","--brief","-a","android.intent.action.MAIN","-c","android.intent.category.LAUNCHER",EXPECTED).strip().splitlines()[-1]
    if not activity.startswith(EXPECTED+"/"):
        raise RuntimeError("Not isolated staging activity")
    adb("shell","am","force-stop",EXPECTED)
    if "Status: ok" not in adb("shell","am","start","-W","-n",activity):
        raise RuntimeError("Staging app launch failed")
    click("连接测试环境")
    # Actual account login. No screenshot or XML artifact is taken in the auth form.
    click("请输入用户名")
    type_text(config["username"])
    click("请输入密码")
    type_text(config["password"])
    hide_ime()
    click_login_submit()
    wait_label("问问 Fenver",60)
    wait_label("Fenver，切换模型：Synthetic fixture",60)

    add_message(FIRST,"发送消息")
    deadline=time.monotonic()+30
    while time.monotonic()<deadline:
        first=call_fixture(token,a.ca,"evidence")
        if first["calls"]==[FIRST] and not first["first_released"]:
            break
        time.sleep(.5)
    else:
        print("Synthetic first-turn admission: "+json.dumps(admission_diagnostics(first),ensure_ascii=False),flush=True)
        # Capture UI only after login has completed, on the synthetic home/chat.
        # No raw auth-screen XML or credentials are uploaded.
        root,xml=ui()
        if node_matches(root,"问问 Fenver") or node_matches(root,"发送消息"):
            evidence(a.evidence,"03_first_turn_not_admitted",xml)
        raise RuntimeError("First stream not admitted")
    add_message(SECOND,QUEUE)
    add_message(THIRD,QUEUE)
    hide_ime()
    root,xml=snapshot_for([SECOND,THIRD,HANDLE,EDIT])
    if not ordered(root,SECOND,THIRD) or len(node_matches(root,HANDLE))!=2:
        raise RuntimeError("Initial FIFO UI mismatch")
    evidence(a.evidence,"03_fifo_enqueued",xml)
    # Drag third row ahead of second using the real handle and a hold+move gesture.
    long_drag(row_control(root,HANDLE,THIRD),row_control(root,HANDLE,SECOND))
    deadline=time.monotonic()+15
    while time.monotonic()<deadline:
        root,xml=snapshot_for([SECOND,THIRD,HANDLE],seconds=8)
        if ordered(root,THIRD,SECOND):
            break
        time.sleep(.5)
    else:
        raise RuntimeError("Long-press drag did not reorder queue")
    evidence(a.evidence,"04_reordered",xml)

    tap(row_control(root,EDIT,SECOND))
    # The old queue item must leave the queue and reappear in the existing editor.
    root,xml=snapshot_for([THIRD,SECOND,HANDLE,QUEUE])
    if len(node_matches(root,HANDLE))!=1:
        raise RuntimeError("Edit did not remove exact queued item")
    returned=node_matches(root,SECOND)
    if len(returned)!=1 or returned[0].get("class")!="android.widget.EditText":
        raise RuntimeError("Queued text did not move into composer")
    evidence(a.evidence,"05_return_to_composer",xml)
    type_text("edited")
    click(QUEUE)
    hide_ime()
    root,xml=snapshot_for([THIRD,EDITED,HANDLE])
    if not ordered(root,THIRD,EDITED) or len(node_matches(root,HANDLE))!=2:
        raise RuntimeError("Resubmitted edit did not join tail")
    evidence(a.evidence,"06_edited_requeued",xml)
    held=call_fixture(token,a.ca,"evidence")
    if held["calls"]!=[FIRST] or held["first_released"]:
        raise RuntimeError("Queue sent prematurely")

    # This only lets the first synthetic provider finish. No user/UI resume,
    # priority send or additional send gesture occurs after this boundary.
    if call_fixture(token,a.ca,"release","POST")!={"ok":True}:
        raise RuntimeError("Could not let first turn finish")
    deadline=time.monotonic()+80
    state={}
    try:
        while time.monotonic()<deadline:
            state=call_fixture(token,a.ca,"evidence")
            if persisted_ok(state):
                # Canonical persistence proves dispatch and response ordering.
                # The user may be viewing an older message: navigate to the
                # bottom only, never send/resume, before checking the final UI.
                root,xml=final_reply_ui(a.evidence,"Synthetic reply "+EDITED)
                if node_matches(root,HANDLE) or node_matches(root,"继续发送"):
                    raise RuntimeError("Queue remained pending after successful history")
                evidence(a.evidence,"07_auto_relay_complete",xml)
                (a.evidence/"queue_result.json").write_text(json.dumps({
                    **state,"queue_ui_tested":True,"drag_reorder":True,
                    "edit_returns_to_composer":True,"natural_auto_relay":True,
                    "physical_device_tested":False,
                },ensure_ascii=False,indent=2))
                print("Verified synthetic emulator queue, drag, edit and auto relay")
                return
            time.sleep(1)
        raise RuntimeError("Natural relay did not produce exact persisted history")
    finally:
        # Diagnostic evidence contains only fixture data and does not imply pass.
        (a.evidence/"queue_canonical_observed.json").write_text(json.dumps(state,ensure_ascii=False,indent=2))
        if not persisted_ok(state):
            try:
                _,xml=ui();evidence(a.evidence,"08_queue_failure",xml)
            except (RuntimeError,subprocess.SubprocessError):
                pass

if __name__=="__main__":
    main()
