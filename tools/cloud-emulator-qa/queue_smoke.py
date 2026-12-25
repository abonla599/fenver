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
PAUSE="暂停队列"
RESUME="继续发送"
PRIORITY="立即插话"
DELETE="删除排队消息"
PAUSE_HOLD="qapausehold"
PAUSE_NEXT="qapausenext" + "0123456789" * 7
RELAY_ORDER=[FIRST,THIRD,EDITED]

def rectangle(node):
    m = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]",node.get("bounds",""))
    if not m:
        raise RuntimeError("Unusable UI bounds")
    x1,y1,x2,y2=map(int,m.groups())
    if x2<=x1 or y2<=y1:
        raise RuntimeError("Empty UI bounds")
    return x1,y1,x2,y2

def bounds(node):
    x1,y1,x2,y2=rectangle(node)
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
                        "synthetic_text":n.get("text","") in (FIRST,SECOND,THIRD,EDITED,PAUSE_HOLD,PAUSE_NEXT),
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

def wait_blank_composer(out: Path, label: str, *, focused=False, seconds=15):
    # Never erase, replace, or select-all previous text from a sent turn:
    # the actual product must clear its own accepted draft. Check before and
    # after focus so the evidence distinguishes an uncleared draft from an
    # IME callback restoring stale text during expansion. The synthetic input
    # alphabet cannot itself equal the Chinese placeholder.
    deadline=time.monotonic()+seconds
    root=xml=None
    blank_seen=0
    while time.monotonic()<deadline:
        try:
            root,xml=ui()
        except (subprocess.SubprocessError,ParseError):
            time.sleep(.5)
            continue
        editors=composer_editors(root)
        if focused:
            editors=[n for n in editors if n.get("focused")=="true"]
            blank=len(editors)==1 and editors[0].get("text","") in ("","问问 Fenver")
        else:
            blank=(len(editors)==1 and editors[0].get("text","") in ("","问问 Fenver")) or (
                not editors and bool(node_matches(root,"问问 Fenver")))
        blank_seen=blank_seen+1 if blank else 0
        if blank_seen>=2:
            return
        time.sleep(.4)
    if xml is not None:
        evidence(out,label,xml)
    diagnostics=composer_diagnostics(root) if root is not None else {"ui_unavailable":True}
    raise RuntimeError("Accepted composer did not settle empty ("+label+"): "+
                       json.dumps(diagnostics,ensure_ascii=False))


def add_message(text, send_label, out: Path):
    if text not in (FIRST,SECOND,THIRD,PAUSE_HOLD,PAUSE_NEXT):
        raise RuntimeError("Unexpected new-turn fixture input")
    case=text[:15]
    wait_blank_composer(out,"14_"+case+"_before_focus")
    focused_composer()
    wait_blank_composer(out,"15_"+case+"_after_focus",focused=True)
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

def density_scale():
    text=adb("shell","wm","density")
    matches=re.findall(r"(?m)^(?:Physical|Override) density: (\d+)\s*$",text)
    if not matches or not 80<=int(matches[-1])<=640:
        raise RuntimeError("Cannot establish emulator dp scale")
    return int(matches[-1])/160


def compact_queue_layout(root, expected, scale, paused=False):
    """Require actual inline affordances, touch targets and one-row text.

    Ignore accessibility-only count stateDescription/content-desc, not a
    rendered TextView count/header. The enclosing queue surface and viewport
    also must fit the row band, so hiding title text alone cannot pass.
    """
    for node in root.iter("node"):
        label=node.get("text","").strip()
        if node.get("class")=="android.widget.TextView" and (
                re.fullmatch(r"\d+\s*条待发送(?:[,， ]*已暂停)?",label)
                or label in ("暂停","暂停队列","继续发送","已暂停")):
            raise RuntimeError("Redundant visible queue title/control text")
    if not expected:
        raise ValueError("Queue layout requires actual rows")
    tol=max(2,round(4*scale))
    height=48*scale
    centers=[]
    row_rects=[]
    texts=[single(root,t) for t in expected]
    pause=single(root,RESUME if paused else PAUSE)
    if node_matches(root,PAUSE if paused else RESUME):
        raise RuntimeError("Both queue toggle states visible")
    for i,(text,node) in enumerate(zip(expected,texts)):
        tx1,ty1,tx2,ty2=rectangle(node)
        cx,cy=bounds(node)
        handle=row_control(root,HANDLE,text)
        if abs(bounds(handle)[1]-cy)>tol:
            raise RuntimeError("Queue handle not centered on its row")
        if ty2-ty1>max(30*scale,rectangle(handle)[3]-rectangle(handle)[1]+tol):
            raise RuntimeError("Queue text exceeds one line")
        buttons=[row_control(root,k,text) for k in (PRIORITY,EDIT,DELETE)]
        if i==0:
            buttons.insert(0,pause)
        last=tx2
        for button in buttons:
            x1,y1,x2,y2=rectangle(button)
            if not (button.get("enabled")=="true" and button.get("clickable")=="true"):
                raise RuntimeError("Inline queue action is not clickable")
            if not (height-tol<=x2-x1<=height+tol and height-tol<=y2-y1<=height+tol):
                raise RuntimeError("Queue action touch target is not compact 48dp")
            if abs(bounds(button)[1]-cy)>tol or x1<last-tol:
                raise RuntimeError("Queue action is off-row or overlaps another target")
            last=x2
        if rectangle(handle)[2]>tx1+tol:
            raise RuntimeError("Drag handle overlaps message text")
        centers.append(cy)
        row_rects.append(rectangle(buttons[-1]))
    if len(node_matches(root,HANDLE))!=len(expected):
        raise RuntimeError("Unexpected number of drag handles")
    for label in (PRIORITY,EDIT,DELETE):
        if len(node_matches(root,label))!=len(expected):
            raise RuntimeError("Unexpected number of row actions")
    if any(abs((b-a)-height)>tol for a,b in zip(centers,centers[1:])):
        raise RuntimeError("Queue rows are not consecutive compact lines")

    parents={child:parent for parent in root.iter() for child in parent}
    ancestor=texts[0]
    viewport=None
    while ancestor in parents:
        ancestor=parents[ancestor]
        if ancestor.get("class")=="android.widget.ScrollView":
            viewport=ancestor
            break
    if viewport is None or any(n not in list(viewport.iter("node")) for n in texts):
        raise RuntimeError("Queue rows do not share a visible scroll viewport")
    x1,y1,x2,y2=rectangle(viewport)
    if abs((y2-y1)-len(expected)*height)>tol or abs(row_rects[0][1]-y1)>tol or abs(row_rects[-1][3]-y2)>tol:
        raise RuntimeError("Queue viewport contains a spacer or extra row")
    surface=parents.get(viewport)
    if surface is None or surface.tag!="node":
        raise RuntimeError("Queue surface bounds unavailable")
    sx1,sy1,sx2,sy2=rectangle(surface)
    if not (sx1<=x1 and sx2>=x2 and sy1<=y1 and sy2>=y2
            and y1-sy1<=tol*2 and sy2-y2<=tol*2
            and sy2-sy1<=(len(expected)*48+16)*scale+tol):
        raise RuntimeError("Queue surface reserves a separate header/spacer")
    return {"row_count":len(expected),"viewport_height_px":y2-y1,
            "surface_height_px":sy2-sy1,"row_centers_px":centers,
            "density_scale":scale,"paused":paused,
            "inline_toggle_bounds":rectangle(pause)}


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

def persisted_ok(state, expected=RELAY_ORDER):
    if state.get("calls")!=expected or state.get("forbidden_calls")!=0 or state.get("first_released") is not True:
        return False
    if state.get("egress_blocks")!=1:
        return False
    # Canonical provider calls alone would miss rejected/duplicate chat POSTs.
    # Assert one actual successful stream request and one scope/model receipt
    # for every expected turn. The fixture keeps enough events for both lanes.
    chat_posts=[event for event in state.get("http_events",[])
                if event.get("method")=="POST"
                and event.get("route") in ("/v1/chat","/v1/chat/stream")]
    if len(chat_posts)!=len(expected) or any(
            event.get("route")!="/v1/chat/stream" or event.get("status")!=200
            for event in chat_posts):
        return False
    checks=state.get("model_checks",[])
    if len(checks)!=len(expected) or any(check!={"model":True,"provider":True,
            "owner":True,"expected_prompt":True} for check in checks):
        return False
    if len(state.get("sessions",[]))!=1:
        return False
    rows=state["sessions"][0]
    if len(rows)!=2*len(expected):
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
    return len(set(ids))==len(expected)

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
    if initial["calls"] or initial["sessions"] or not initial["synthetic_only"] or initial["first_released"] or initial["pause_released"]:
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

    scale=density_scale()
    layouts={}
    add_message(FIRST,"发送消息",a.evidence)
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
    add_message(SECOND,QUEUE,a.evidence)
    add_message(THIRD,QUEUE,a.evidence)
    hide_ime()
    root,xml=snapshot_for([SECOND,THIRD,HANDLE,EDIT,PAUSE])
    layouts["initial_two_rows"]=compact_queue_layout(root,[SECOND,THIRD],scale)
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
    layouts["reordered_two_rows"]=compact_queue_layout(root,[THIRD,SECOND],scale)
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
    layouts["requeued_two_rows"]=compact_queue_layout(root,[THIRD,EDITED],scale)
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
                if any(node_matches(root,label) for label in (HANDLE,PAUSE,RESUME)):
                    raise RuntimeError("Queue remained pending after successful history")
                evidence(a.evidence,"07_auto_relay_complete",xml)
                break
            time.sleep(1)
        else:
            raise RuntimeError("Natural relay did not produce exact persisted history")
    finally:
        # Diagnostic evidence contains only fixture data and does not imply pass.
        (a.evidence/"queue_canonical_observed.json").write_text(json.dumps(state,ensure_ascii=False,indent=2))
        if not persisted_ok(state):
            try:
                _,xml=ui();evidence(a.evidence,"08_queue_failure",xml)
            except (RuntimeError,subprocess.SubprocessError):
                pass

    # Independent pause/resume lane only AFTER untouched natural relay passed.
    # Release a second held provider while paused, verify no next send for
    # several seconds, then use the actual UI resume icon and check exact history.
    paused_order=[*RELAY_ORDER,PAUSE_HOLD]
    full_order=[*paused_order,PAUSE_NEXT]
    pause_state={}
    try:
        add_message(PAUSE_HOLD,"发送消息",a.evidence)
        deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            pause_state=call_fixture(token,a.ca,"evidence")
            if pause_state["calls"]==paused_order and not pause_state["pause_released"]:
                break
            time.sleep(.5)
        else:
            raise RuntimeError("Second held provider did not start")
        add_message(PAUSE_NEXT,QUEUE,a.evidence)
        hide_ime()
        root,xml=snapshot_for([PAUSE_NEXT,HANDLE,PAUSE])
        layouts["single_long_row"]=compact_queue_layout(root,[PAUSE_NEXT],scale)
        evidence(a.evidence,"09_single_long_row",xml)
        tap(choose_clickable(root,PAUSE))
        root,xml=snapshot_for([PAUSE_NEXT,HANDLE,RESUME])
        layouts["single_row_paused"]=compact_queue_layout(root,[PAUSE_NEXT],scale,paused=True)
        evidence(a.evidence,"10_single_row_paused",xml)
        pause_state=call_fixture(token,a.ca,"evidence")
        if pause_state["calls"]!=paused_order or pause_state["pause_released"]:
            raise RuntimeError("Paused lane dispatched before release")
        if call_fixture(token,a.ca,"release_pause","POST")!={"ok":True}:
            raise RuntimeError("Could not release isolated paused lane")
        deadline=time.monotonic()+35
        while time.monotonic()<deadline:
            pause_state=call_fixture(token,a.ca,"evidence")
            if pause_state["calls"]!=paused_order:
                raise RuntimeError("Paused queue dispatched without explicit resume")
            if persisted_ok(pause_state,paused_order) and pause_state["pause_released"]:
                break
            time.sleep(.5)
        else:
            raise RuntimeError("Paused lane held reply not persisted")
        # Observe the pending row and unchanged canonical log for at least
        # five seconds after persistence, not merely while its provider is held.
        stable_until=time.monotonic()+5
        while time.monotonic()<stable_until:
            root,xml=snapshot_for([PAUSE_NEXT,HANDLE,RESUME],seconds=8)
            pause_state=call_fixture(token,a.ca,"evidence")
            if not (persisted_ok(pause_state,paused_order) and pause_state["pause_released"]):
                raise RuntimeError("Paused queue did not remain pending")
            time.sleep(.5)
        if node_matches(root,"停止生成"):
            # Let the lane settle before resuming. No extra message sent.
            deadline=time.monotonic()+15
            while time.monotonic()<deadline and node_matches(root,"停止生成"):
                root,xml=snapshot_for([PAUSE_NEXT,HANDLE,RESUME],seconds=8)
                if not persisted_ok(call_fixture(token,a.ca,"evidence"),paused_order):
                    raise RuntimeError("Paused queue sent while settling")
                time.sleep(.5)
            if node_matches(root,"停止生成"):
                raise RuntimeError("Paused queue did not return to idle")
        layouts["paused_after_provider_completion"]=compact_queue_layout(root,[PAUSE_NEXT],scale,paused=True)
        evidence(a.evidence,"11_paused_after_provider_completion",xml)
        tap(choose_clickable(root,RESUME))
        deadline=time.monotonic()+55
        while time.monotonic()<deadline:
            pause_state=call_fixture(token,a.ca,"evidence")
            if persisted_ok(pause_state,full_order) and pause_state["pause_released"]:
                root,xml=final_reply_ui(a.evidence,"Synthetic reply "+PAUSE_NEXT)
                if any(node_matches(root,label) for label in (HANDLE,PAUSE,RESUME)):
                    raise RuntimeError("Pending queue remains after explicit resume")
                evidence(a.evidence,"12_resumed_queue_complete",xml)
                (a.evidence/"queue_result.json").write_text(json.dumps({
                    **state,"queue_ui_tested":True,"drag_reorder":True,
                    "edit_returns_to_composer":True,"natural_auto_relay":True,
                    "compact_layout":True,"pause_resume_tested":True,
                    "physical_device_tested":False,
                },ensure_ascii=False,indent=2))
                (a.evidence/"queue_pause_result.json").write_text(json.dumps({
                    **pause_state,"paused_after_completion":True,"explicit_resume":True,
                    "physical_device_tested":False,
                },ensure_ascii=False,indent=2))
                print("Verified compact queue, drag, edit, untouched natural relay and separate pause/resume")
                return
            time.sleep(.5)
        raise RuntimeError("Explicit resume did not produce exact persisted history and visible final reply")
    finally:
        (a.evidence/"queue_layout_observed.json").write_text(json.dumps(layouts,ensure_ascii=False,indent=2))
        (a.evidence/"queue_pause_canonical_observed.json").write_text(json.dumps(pause_state,ensure_ascii=False,indent=2))
        if not persisted_ok(pause_state,full_order):
            try:
                _,xml=ui();evidence(a.evidence,"13_pause_lane_failure",xml)
            except (RuntimeError,subprocess.SubprocessError):
                pass

if __name__=="__main__":
    main()
