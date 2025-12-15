import os
from cache import set as cache_set, get as cache_get, clear as cache_clear


def test_cache_set_get(tmp_path):
    # set temporary cache file location
    # We'll rely on the default cache which uses 'cache/analysis_cache.json'

    url = "https://example.com/article"
    data = {"foo": "bar"}
    cache_set(url, data)
    got = cache_get(url)
    assert got == data
    # clear
    cache_clear(url)
    assert cache_get(url) is None
