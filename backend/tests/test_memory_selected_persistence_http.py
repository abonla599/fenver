"""Actual app/Chroma: selected search deletion persists without touching chat.

All accounts, text, history and embeddings are synthetic. No provider call.
"""
from app.memory import memory_router as mr
from app.memory.memory_manager import MemoryManager
from tests.test_message_actions import sessions, _session, _messages  # noqa: F401


def test_selected_search_delete_is_owner_scoped_persistent_and_not_chat_delete(client,enforced,sessions,monkeypatch,tmp_path):
    a,b=enforced('selected memory a'),enforced('selected memory b')
    aid=client.get('/v1/auth/me',headers=a).json()['user_id']
    bid=client.get('/v1/auth/me',headers=b).json()['user_id']
    ah={**a,'X-Fenver-Expected-Owner':aid};bh={**b,'X-Fenver-Expected-Owner':bid}
    path=str(tmp_path/'real_chroma')
    def open_store():
        return MemoryManager(persist_dir=path,embedding_fn=lambda _: [1.0,0.0,0.0,0.0])
    manager=open_store()
    monkeypatch.setattr(mr,'memory_manager',manager)
    monkeypatch.setattr(mr,'memory_init_error',None)
    def add(headers,content,metadata=None):
        r=client.post('/v1/memory/add',headers=headers,json={'content':content,'metadata':metadata,'summarize':False})
        assert r.status_code==200,r.text
        return r.json()['memory_id']
    own=add(ah,'selected synthetic A',{'memory_id':'not a selected record'})
    keep=add(ah,'retained synthetic A')
    other=add(bh,'retained synthetic B')
    # Populate conversational history without invoking an LLM.
    sid=_session(client,a)
    initial=client.get(f'/v1/sessions/{sid}',headers=a)
    revision=initial.headers['X-Fenver-History-Revision']
    put=client.put(f'/v1/sessions/{sid}/messages',headers=a,json={
        'messages':[{'role':'user','content':'synthetic history retained'}], 'base_revision': revision})
    assert put.status_code==200,put.text
    history=_messages(client,a,sid)
    assert history and history[0]['content']=='synthetic history retained'
    def ids(headers):
        r=client.get('/v1/memory/list',headers=headers)
        assert r.status_code==200 and r.headers['cache-control']=='no-store'
        return {m['id'] for m in r.json()['memories']}
    def search(headers):
        r=client.post('/v1/memory/search',headers=headers,json={'query':'synthetic','top_k':20})
        assert r.status_code==200,r.text
        return {m['id']:m['content'] for m in r.json()['results']}
    assert ids(ah)=={own,keep} and ids(bh)=={other}
    assert search(ah)=={own:'selected synthetic A',keep:'retained synthetic A'}
    assert search(bh)=={other:'retained synthetic B'}
    picked=next(mid for mid,content in search(ah).items() if content=='selected synthetic A')
    assert picked==own
    r=client.request('DELETE','/v1/memory/delete',headers=ah,json={'memory_ids':[picked]})
    assert r.status_code==200 and r.json()['deleted_count']==1
    # Reopen the actual store at the same isolated directory (new manager, not
    # a process-restart or physical-device claim). Independent refreshes see no ghost.
    monkeypatch.setattr(mr,'memory_manager',open_store())
    assert ids(ah)=={keep} and ids(bh)=={other}
    assert search(ah)=={keep:'retained synthetic A'} and search(bh)=={other:'retained synthetic B'}
    repeated=client.request('DELETE','/v1/memory/delete',headers=ah,json={'memory_ids':[picked,other]})
    assert repeated.status_code==200 and repeated.json()['deleted_count']==0
    assert ids(ah)=={keep} and ids(bh)=={other}
    assert _messages(client,a,sid)==history
