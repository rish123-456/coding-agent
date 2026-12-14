from cache import LRUCache


def test_put_get():
    c = LRUCache(2)
    c.put("a", 1)
    assert c.get("a") == 1
    assert c.get("missing", 0) == 0


def test_capacity():
    c = LRUCache(2)
    for k in "abc":
        c.put(k, 1)
    assert len(c) == 2
    assert "a" not in c
