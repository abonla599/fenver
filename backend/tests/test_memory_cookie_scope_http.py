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
    # An already-open/cached older Web app has no captured-owner header.
    for legacy_headers in ({'X-CSRF':'1'},{'X-CSRF':'1','Authorization':'Basic opaque-fixture'}):
        old_web=client.request(method,path,headers=legacy_headers,json=payload)
        assert old_web.status_code==409,old_web.text
        assert old_web.headers['cache-control']=='no-store'
        assert client.get('/v1/memory/list',headers=a).json()==before_a
        assert client.get('/v1/memory/list',headers=b).json()==before_b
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


def test_actual_credential_precedence_keeps_legacy_bearer_and_cookie_guard_separate(client,enforced):
    a,b=enforced('mixed source a'),enforced('mixed source b')
    aid=client.get('/v1/auth/me',headers=a).json()['user_id']
    bid=client.get('/v1/auth/me',headers=b).json()['user_id']
    am=client.post('/v1/memory/add',headers=a,json={'content':'synthetic mixed a'}).json()['memory_id']
    bm=client.post('/v1/memory/add',headers=b,json={'content':'synthetic mixed b'}).json()['memory_id']
    assert client.post('/v1/auth/adopt',headers=b).status_code==200
    assert client.get('/v1/memory/list').status_code==409
    b_read=client.get('/v1/memory/list',headers={'X-Fenver-Expected-Owner':bid})
    assert b_read.status_code==200 and [m['id'] for m in b_read.json()['memories']]==[bm]
    # Header authentication takes precedence even while the B Cookie remains.
    for legacy in (a, {'X-Access-Token':a['Authorization'].split(' ',1)[1]}):
        r=client.get('/v1/memory/list',headers=legacy)
        assert r.status_code==200 and [m['id'] for m in r.json()['memories']]==[am]
        assert 'x-fenver-memory-scope' not in r.headers
        assert client.get('/v1/memory/list',headers={**legacy,'X-Fenver-Expected-Owner':bid}).status_code==409
        good=client.get('/v1/memory/list',headers={**legacy,'X-Fenver-Expected-Owner':aid})
        assert good.status_code==200 and good.headers['x-fenver-memory-scope']=='owner-bound-v1'
    assert client.get('/v1/memory/list',headers={'Authorization':'Bearer invalid-fixture'}).status_code==401
    assert client.get('/v1/memory/list',headers={'Authorization':'Basic opaque-fixture'}).status_code==409
