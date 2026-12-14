LRUCache evicts the wrong item

    cache = LRUCache(2)
    cache.put("a", 1)
    cache.put("b", 2)
    cache.get("a")        # "a" is now the most recently used
    cache.put("c", 3)     # should evict "b"
    "a" in cache          # -> False, but "a" should still be there

Reading a key with get() must count as using it. Updating an existing key with
put() should also count as a use.
