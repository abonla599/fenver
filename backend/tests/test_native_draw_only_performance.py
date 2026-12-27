from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "android-native/app/src/main/java/xyz/fenever/assistant/nativeapp/ui"
CHAT = (ROOT / "ChatUi.kt").read_text()
PRESENTATION = (ROOT / "ConversationPresentation.kt").read_text()
VOICE = (ROOT / "VoiceUi.kt").read_text()
ICONS = (ROOT / "Icons.kt").read_text()


def test_wave_reads_level_and_pulse_only_in_one_fixed_canvas():
    assert "VoiceScreen(voice.heard, { voice.level }, voiceCancel," in CHAT
    wave = VOICE.split("private fun WaveBars(", 1)[1]
    assert "level: () -> Float" in wave
    assert wave.count("Canvas(") == 1 and "Row(" not in wave and "Box(" not in wave
    assert "remember(bars) { voiceWaveWeights(bars) }" in wave
    assert wave.index("Canvas(") < wave.index("val levelNow = level()") < wave.index("val pulseNow = pulse.value")
    assert ".height(30.dp).padding(top = 8.dp)" in wave
    assert "0.85f, 1.15f, infiniteRepeatable(tween(360), RepeatMode.Reverse)" in wave
    assert "weight.alpha" in wave


def test_animating_trace_cursor_icon_state_draw_only_no_settled_clock():
    icon = ICONS.split("fun FenverIcon(", 1)[1].split("private fun DrawScope.drawFenverIcon", 1)[0]
    assert icon.index("Canvas(modifier)") < icon.index("rotationState?.value") < icon.index("phaseState?.value")
    panel = PRESENTATION.split("private fun TracePanel(", 1)[1].split("private fun TraceLiveBar(", 1)[0]
    assert panel.index("if (liveLabel != null) {") < panel.index("remember(clockKey)") < panel.index("TraceLiveBar(status, startedAt)")
    assert "graphicsLayer { rotationZ = chevron.value }" in panel
    step = PRESENTATION.split("private fun TraceStepRow(", 1)[1].split("private fun TraceResultRow(", 1)[0]
    assert step.index("t.pending -> {") < step.index("if (live)") < step.index("rememberInfiniteTransition")
    assert "rotationState = spin" in step and "else FenverIcon(FenverIcon.StepBusy" in step
    assert "phaseState = thinkingPhase()" in PRESENTATION
    cursor = PRESENTATION.split("private fun BlinkCursor(", 1)[1].split("/* ---------------- 附件缩略图", 1)[0]
    assert cursor.index("Canvas(") < cursor.index("alpha.value")
    assert "tween(500)" in cursor and "width(3.dp).height(16.dp)" in cursor


def test_ticker_retains_scope_and_release_guard_and_idle_skip():
    ticker = CHAT.split("publishJob = launch {", 1)[1].split("Api.streamChat(", 1)[0]
    assert ticker.index("delay(STREAM_PUBLISH_MS)") < ticker.index("if (!mine()) break") < ticker.index("snapshots.next(acc)") < ticker.index("streamUi.publishText(snapshot)")
    assert "val snapshot = snapshots.next(acc) ?: continue" in ticker
    assert "is ChatEvent.Content -> acc.append(ev.text)" in CHAT
    assert "publishJob?.cancel()" in CHAT


def test_thinking_trace_tick_is_scoped_and_independent_of_body_text_changes():
    ticker = CHAT.split("publishJob = launch {", 1)[1].split("Api.streamChat(", 1)[0]
    trace_tick = "if (traceBuffer.hasUnpublishedChanges) streamUi.publishTrace(traceBuffer)"
    assert ticker.index("if (!mine()) break") < ticker.index(trace_tick) < ticker.index("snapshots.next(acc) ?: continue")
    # The first thinking fragment and structural tool/search frames can still
    # render immediately; subsequent thinking fragments only mark the reducer.
    collector = CHAT.split("is ChatEvent.Content -> acc.append(ev.text)", 1)[1].split("is ChatEvent.ApprovalRequest ->", 1)[0]
    thinking = collector.split("is ChatEvent.Thinking ->", 1)[1].split("is ChatEvent.ToolCall,", 1)[0]
    assert "if (traceBuffer.acceptThinkingForPublication(ev)) streamUi.publishTrace(traceBuffer)" in thinking
    assert collector.count("streamUi.publishTrace(traceBuffer)") == 2
    assert "if (traceBuffer.accept(ev)) streamUi.publishTrace(traceBuffer)" in collector
