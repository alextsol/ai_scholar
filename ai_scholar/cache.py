import hashlib
from datetime import datetime, timedelta

search_cache = {}
CACHE_DURATION = timedelta(hours=1)


def get_cache_key(query, limit, backend, min_year, max_year):
    cache_data = f"{query}_{limit}_{backend}_{min_year}_{max_year}"
    return hashlib.md5(cache_data.encode()).hexdigest()


def get_cached_result(cache_key):
    entry = search_cache.get(cache_key)
    if entry is None:
        return None
    cached_data, timestamp = entry
    if datetime.now() - timestamp < CACHE_DURATION:
        return cached_data
    del search_cache[cache_key]
    return None


def cache_result(cache_key, result):
    search_cache[cache_key] = (result, datetime.now())


def cleanup_expired_cache():
    now = datetime.now()
    expired = [key for key, (_, timestamp) in search_cache.items() if now - timestamp >= CACHE_DURATION]
    for key in expired:
        del search_cache[key]
