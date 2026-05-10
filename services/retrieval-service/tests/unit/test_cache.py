import pytest
import fakeredis.aioredis

from retrieval.cache.redis_cache import RedisCache, NoOpCache


@pytest.mark.asyncio
async def test_cache_miss_returns_none():
    fake = fakeredis.aioredis.FakeRedis()
    cache = RedisCache(client=fake, ttl=60)
    assert await cache.get("missing-key") is None


@pytest.mark.asyncio
async def test_cache_set_and_get():
    fake = fakeredis.aioredis.FakeRedis()
    cache = RedisCache(client=fake, ttl=60)
    await cache.set("key1", [{"content": "test", "score": 0.9}])
    result = await cache.get("key1")
    assert result is not None
    assert result[0]["content"] == "test"


@pytest.mark.asyncio
async def test_noop_cache_always_miss():
    cache = NoOpCache()
    await cache.set("k", [{"x": 1}])
    assert await cache.get("k") is None


def test_make_key_is_deterministic():
    k1 = RedisCache.make_key("query", "model", 10)
    k2 = RedisCache.make_key("query", "model", 10)
    assert k1 == k2
    assert k1.startswith("retrieval:")


def test_make_key_differs_by_input():
    assert RedisCache.make_key("q1", "m", 10) != RedisCache.make_key("q2", "m", 10)
    assert RedisCache.make_key("q", "m", 10) != RedisCache.make_key("q", "m", 20)
