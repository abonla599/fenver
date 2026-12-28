"""Explicit versioned mutations for HTTP fixtures testing non-legacy writes."""
def replace_history(client, path, messages, *, headers=None):
    """Read a revision for an intentional new mutation in a synthetic fixture."""
    auth = headers or {}
    snapshot = client.get(path, headers=auth)
    assert snapshot.status_code == 200, snapshot.text
    return client.put(path + "/messages", headers=auth, json={
        "messages": messages,
        "base_revision": snapshot.headers["X-Fenver-History-Revision"],
    })
