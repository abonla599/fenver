"""Actual application routes: expected owner is a guard, not an identity selector."""
import pytest


@pytest.mark.parametrize('method,path,payload', [
    ('GET','/v1/memory/list',None),
    ('POST','/v1/memory/search',{'query':'synthetic marker'}),
    ('POST','/v1/memory/add',{'content':'must never be written'}),
    ('DELETE','/v1/memory/delete',{}),
])
def test_memory_requests_refuse_mismatched_cookie_and_preserve_both_owners(client,enforced,method,path,payload):
    a,b=enforced('scope memory owner a'),enforced('scope memory owner b')
    aid=client.get('/v1/auth/me',headers=a).json()['user_id']
    bid=client.get('/v1/auth/me',headers=b).json()['user_id']
    arow=client.post('/v1/memory/add',headers=a,json={'content':'synthetic marker A'}).json()['memory_id']
    brow=client.post('/v1/memory/add',headers=b,json={'content':'synthetic marker B'}).json()['memory_id']
    before_a=client.get('/v1/memory/list',headers=a).json()
    before_b=client.get('/v1/memory/list',headers=b).json()
    payload={'memory_ids':[brow,arow]} if method=='DELETE' else payload
    # B's authenticated cookie/bearer is wrongly used for the old A UI intent.
    assert client.post('/v1/auth/adopt',headers=b).status_code==200
    wrong=client.request(method,path,headers={'X-CSRF':'1','X-Fenver-Expected-Owner':aid},json=payload)
    assert wrong.status_code==409,wrong.text
    assert wrong.headers['cache-control']=='no-store'
    assert client.get('/v1/memory/list',headers=a).json()==before_a
    assert client.get('/v1/memory/list',headers=b).json()==before_b
    # Duplicate expected-owner headers must not turn into a permissive check.
    headers=[('X-CSRF','1'),('X-Fenver-Expected-Owner',bid),('X-Fenver-Expected-Owner',aid)]
    dup=client.request(method,path,headers=headers,json=payload)
    assert dup.status_code==409,dup.text
    assert client.get('/v1/memory/list',headers=b).json()==before_b
    # Matching guard gets an explicit protocol acknowledgement. Legacy callers
    # without a guard still use principal-derived identity, never body identity.
    good=client.get('/v1/memory/list',headers={**a,'X-Fenver-Expected-Owner':aid})
    assert good.status_code==200 and good.json()==before_a
    assert good.headers['x-fenver-memory-scope']=='owner-bound-v1'
    assert good.headers['cache-control']=='no-store'
    assert client.get('/v1/memory/list',headers=a).status_code==200
    good_b=client.request(method,path,headers={'X-CSRF':'1','X-Fenver-Expected-Owner':bid},json=payload)
    assert good_b.status_code==200,good_b.text
    assert good_b.headers['x-fenver-memory-scope']=='owner-bound-v1'
    assert good_b.headers['cache-control']=='no-store'
    assert client.get('/v1/memory/list',headers=a).json()==before_a
