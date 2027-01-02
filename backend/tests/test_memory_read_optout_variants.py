import pytest
from app.memory.memory_manager import MemoryManager
from app.memory import signals

@pytest.mark.parametrize("endpoint", ["/v1/chat", "/v1/chat/stream"])
@pytest.mark.parametrize("utterance", [
    "这次请不要动用我的长期记忆，我叫测试甲",
    "本轮请不要参考我之前保存的记忆，我叫测试甲",
    "这次不要读取我以前的记忆，我叫测试甲",
    "For this turn please do not use my saved memories; call me Test A",
    "Please do not use any of my saved memories; call me Test A",
    "本轮不要读取我的长期记忆，我叫测试甲",
])
def test_explicit_read_optout_variants_http(client, monkeypatch, tmp_path, endpoint, utterance):
    mm = MemoryManager(persist_dir=str(tmp_path / "chroma"), embedding_fn=lambda _: [1., 0., 0., 0.])
    from copy import deepcopy
    import json
    from types import SimpleNamespace
    import app.pipeline as pipeline_mod
    from app.core import streaming
    from tests import conftest

    memory_text = "SYNTHETIC_OWNER_MEMORY"
    preference_text = "SYNTHETIC_OWNER_PREFERENCE"
    mm.add_memory("default_user", memory_text)
    mm.add_memory("synthetic-other", "SYNTHETIC_OTHER_MEMORY")
    before = mm.collection.get()
    calls = []
    seen = []
    original_search = mm.search_memory

    def spy_search(*args, **kwargs):
        calls.append("search")
        return original_search(*args, **kwargs)

    def spy_pref(owner):
        calls.append("preference")
        return preference_text

    def create(**kwargs):
        seen.append(deepcopy(kwargs["messages"]))
        msg = SimpleNamespace(content="（测试回复）", tool_calls=None,
                              model_dump=lambda: {"role": "assistant", "content": "（测试回复）"})
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)], usage=None)

    def fake_stream(model, messages, **kwargs):
        seen.append(deepcopy(messages))
        yield "（测试回复）"

    monkeypatch.setattr(pipeline_mod, "memory_manager", mm)
    monkeypatch.setattr(mm, "search_memory", spy_search)
    monkeypatch.setattr(pipeline_mod, "read_preference", spy_pref)
    monkeypatch.setattr(pipeline_mod, "build_client", lambda _: SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
    monkeypatch.setattr(streaming, "stream_chat", fake_stream)
    monkeypatch.setattr(streaming, "stream_chat_events", conftest.text_as_events(fake_stream))

    msgs = [
        {"role": "system", "content": "EXPLICIT_PERSONA"},
        {"role": "user", "content": "先前问题"},
        {"role": "assistant", "content": "先前回答"},
        {"role": "user", "content": utterance},
    ]
    response = client.post(endpoint, json={"model": "deepseek-chat", "messages": msgs})
    assert response.status_code == 200, response.text
    if endpoint.endswith("/stream"):
        frames = [json.loads(line[6:]) for line in response.text.splitlines()
                  if line.startswith("data: ")]
        assert any(frame.get("type") == "done" and frame.get("full_text") == "（测试回复）"
                   and frame.get("status") == "completed" for frame in frames), frames
    else:
        assert response.json()["reply"] == "（测试回复）"
    assert len(seen) == 1
    assert [m["role"] for m in seen[0]] == [m["role"] for m in msgs]
    assert seen[0][1:] == msgs[1:]
    system = seen[0][0]["content"]
    assert system.startswith("EXPLICIT_PERSONA")
    assert "今天是" in system
    assert "未删除" in system and "会话历史" in system
    assert memory_text not in system and preference_text not in system
    assert "SYNTHETIC_OTHER_MEMORY" not in system
    assert calls == []
    after = mm.collection.get()
    assert after["ids"] == before["ids"]
    assert after["documents"] == before["documents"]
    assert after["metadatas"] == before["metadatas"]

@pytest.mark.parametrize("utterance", [
    "不要删除我的长期记忆",
    "如何读取我之前保存的记忆？",
    "请使用我之前保存的记忆回答",
    "Please remember my saved preferences",
    "Can you read any of my saved memories?",
    "For this turn use my saved memories",
    "不要忘记我叫测试甲",
    "请不要记住我叫测试甲",
    "不要参考我以前的项目，我叫测试甲",
    "Do not use any of my old files; call me Test A",
])
def test_explicit_read_optout_variants_negative_controls(utterance):
    assert not signals.skip_stored_context(utterance)
