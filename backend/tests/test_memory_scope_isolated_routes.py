"""Exercise exact memory endpoint/model code with a synthetic principal injector.

This host test intentionally avoids importing Chroma and the real account
store. Full app cookie/auth middleware is tested by test_memory_cookie_scope_http.
"""
import ast
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import List, Optional

from fastapi import APIRouter, FastAPI, Depends, HTTPException, Query, Request, Response
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field
import pytest

APP = Path(__file__).resolve().parents[1] / 'app'


def build_route_fixture():
    source = APP / 'memory/memory_router.py'
    ranking = APP / 'memory/ranking.py'
    rank_namespace = {}
    exec(compile(ranking.read_text(encoding='utf-8'), str(ranking), 'exec'), rank_namespace)
    tree = ast.parse(source.read_text(encoding='utf-8'))
    nodes = []
    functions = {'_reject_identity_in_metadata','_check_memory_scope','safe_call',
        'add_memory','search_memory','delete_memories','list_my_memories'}
    classes = {'FakeMemoryStore','AddMemoryRequest','SearchMemoryRequest','DeleteMemoryRequest'}
    constants = {'MAX_MEMORY_CONTENT_CHARS','MAX_MEMORY_QUERY_CHARS','MAX_MEMORY_IDS','IDENTITY_METADATA_KEYS','fake_store'}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in functions:
            nodes.append(node)
        elif isinstance(node, ast.ClassDef) and node.name in classes:
            nodes.append(node)
        elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in constants for t in node.targets):
            nodes.append(node)
    # This injector is presentation only, not a substitute for production auth.
    def principal(request: Request):
        return SimpleNamespace(user_id=request.headers['x-test-principal'])
    throttled=[]
    router=APIRouter(prefix='/v1/memory')
    ns=dict(router=router,APIRouter=APIRouter,HTTPException=HTTPException,Query=Query,Request=Request,Response=Response,
        BaseModel=BaseModel,Field=Field,Optional=Optional,List=List,uuid=uuid,Principal=SimpleNamespace,
        CurrentPrincipal=Depends(principal),memory_manager=None,memory_init_error=None,
        weighted_rank=rank_namespace['weighted_rank'], throttle_paid_upstream=lambda *_: throttled.append(True))
    # Execute the actual production credential-selector functions as well.
    auth_source=APP/'core/authz.py'
    auth_tree=ast.parse(auth_source.read_text(encoding='utf-8'))
    auth_nodes=[n for n in auth_tree.body if isinstance(n,ast.FunctionDef) and n.name in {'_header_credential','_cookie_credential'} or isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SESSION_COOKIE' for t in n.targets)]
    exec(compile(ast.Module(body=auth_nodes,type_ignores=[]),str(auth_source),'exec'),ns)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(source),'exec'),ns)
    app=FastAPI();app.include_router(router)
    return TestClient(app),ns,throttled


@pytest.mark.parametrize('method,path,payload',[('GET','/list',None),('POST','/search',{'query':'seed'}),
    ('POST','/add',{'content':'no-write'}),('DELETE','/delete',{})])
def test_route_expected_owner_check_precedes_storage_and_paid_work(method,path,payload):
    client,ns,throttled=build_route_fixture(); store=ns['fake_store']
    a=store.add('a','seed A'); b=store.add('b','seed B')
    data={'memory_ids':[a,b]} if method=='DELETE' else payload
    before=store.list('a'),store.list('b')
    r=client.request(method,'/v1/memory'+path,headers={'X-Test-Principal':'b','X-Fenver-Expected-Owner':'a'},json=data)
    assert r.status_code==409,r.text
    assert not throttled
    assert (store.list('a'),store.list('b'))==before
    r=client.request(method,'/v1/memory'+path,headers=[('X-Test-Principal','b'),('X-Fenver-Expected-Owner','b'),('X-Fenver-Expected-Owner','a')],json=data)
    assert r.status_code==409,r.text
    assert not throttled
    assert (store.list('a'),store.list('b'))==before
    good=client.request(method,'/v1/memory'+path,headers={'X-Test-Principal':'b','X-Fenver-Expected-Owner':'b'},json=data)
    assert good.status_code==200,good.text
    assert good.headers['x-fenver-memory-scope']=='owner-bound-v1'
    assert good.headers['cache-control']=='no-store'
    assert store.list('a')==before[0]
    legacy=client.get('/v1/memory/list',headers={'X-Test-Principal':'b'})
    assert legacy.status_code==200 and 'x-fenver-memory-scope' not in legacy.headers


@pytest.mark.parametrize('method,path,payload',[('GET','/list',None),('POST','/search',{'query':'seed'}),
    ('POST','/add',{'content':'no-write'}),('DELETE','/delete',{})])
def test_legacy_cookie_without_scope_refuses_before_storage_but_header_remains_compatible(method,path,payload):
    client,ns,throttled=build_route_fixture();store=ns['fake_store']
    a=store.add('a','seed A');b=store.add('b','seed B')
    data={'memory_ids':[a,b]} if method=='DELETE' else payload
    before=(store.list('a'),store.list('b'))
    for extra in ({},{'Authorization':'Basic synthetic'}):
        r=client.request(method,'/v1/memory'+path,headers={'X-Test-Principal':'b','Cookie':'session=synthetic-b',**extra},json=data)
        assert r.status_code==409,r.text
        assert r.headers['cache-control']=='no-store'
        assert not throttled and (store.list('a'),store.list('b'))==before
    matching=client.get('/v1/memory/list',headers={'X-Test-Principal':'b','Cookie':'session=synthetic-b','X-Fenver-Expected-Owner':'b'})
    assert matching.status_code==200 and matching.headers['x-fenver-memory-scope']=='owner-bound-v1'
    # Synthetic principal follows actual header priority: this fixture exercises
    # the selector, while the full-app test proves which credential authenticates.
    for explicit in ({'Authorization':'Bearer synthetic-a'},{'X-Access-Token':'synthetic-a'}):
        got=client.get('/v1/memory/list',headers={'X-Test-Principal':'a','Cookie':'session=synthetic-b',**explicit})
        assert got.status_code==200 and [m['id'] for m in got.json()['memories']]==[a]
        assert 'x-fenver-memory-scope' not in got.headers
    good=client.request(method,'/v1/memory'+path,headers={'X-Test-Principal':'a','Authorization':'Bearer synthetic-a'},json=data)
    assert good.status_code==200 and store.list('b')==before[1]


def test_fake_search_selected_id_is_canonical_across_exact_fuzzy_and_fallback():
    client,ns,_=build_route_fixture();store=ns['fake_store']
    a=store.add('a','Alpha selected',{'memory_id':'untrusted metadata'})
    b=store.add('b','Alpha other')
    for query in ('Alpha','alpha unknown','not found at all'):
        r=client.post('/v1/memory/search',headers={'X-Test-Principal':'a'},json={'query':query})
        assert r.status_code==200,r.text
        assert [row['id'] for row in r.json()['results']]==[a]
    r=client.request('DELETE','/v1/memory/delete',headers={'X-Test-Principal':'a'},json={'memory_ids':[a]})
    assert r.json()['deleted_count']==1
    assert store.list('a')==[] and [x['id'] for x in store.list('b')]==[b]
