"""Redis caching service for CompeteAI."""
import hashlib
import json
import logging
from typing import Optional, Dict, Any, List
from datetime import datetime, timedelta
from functools import wraps
from flask import current_app
import redis

logger = logging.getLogger(__name__)

# Global Redis client
_redis: Optional[redis.Redis] = None


def init_redis(app=None) -> Optional[redis.Redis]:
    """Initialize Redis connection from app config.

    Args:
        app: Flask application instance

    Returns:
        Redis client or None if connection fails
    """
    global _redis

    if app:
        redis_url = app.config.get("REDIS_URL")
    else:
        from os import getenv
        redis_url = getenv("REDIS_URL")

    if not redis_url:
        logger.warning("REDIS_URL not configured, caching disabled")
        return None

    try:
        _redis = redis.from_url(redis_url, decode_responses=False)
        _redis.ping()
        logger.info(f"Redis connected: {_redis.info().get('redis_version', 'unknown')}")
        return _redis
    except Exception as e:
        logger.error(f"Redis connection failed: {e}")
        _redis = None
        return None


def get_redis_client() -> Optional[redis.Redis]:
    """Get Redis client."""
    return _redis


def cache_key(prefix: str, *args, **kwargs) -> str:
    """Generate a deterministic cache key.

    Args:
        prefix: Key prefix (e.g., "search", "analysis")
        *args: Positional arguments to hash
        **kwargs: Keyword arguments to hash

    Returns:
        Formatted cache key string
    """
    key_parts = [prefix]

    # Add positional args
    for arg in args:
        if isinstance(arg, (dict, list)):
            key_parts.append(json.dumps(arg, sort_keys=True))
        else:
            key_parts.append(str(arg))

    # Add keyword args sorted
    if kwargs:
        for k in sorted(kwargs.keys()):
            v = kwargs[k]
            if isinstance(v, (dict, list)):
                key_parts.append(f"{k}:{json.dumps(v, sort_keys=True)}")
            else:
                key_parts.append(f"{k}:{v}")

    key_string = "|".join(key_parts)
    key_hash = hashlib.sha256(key_string.encode()).hexdigest()[:16]

    return f"competeai:{prefix}:{key_hash}"


def cache_result(ttl: int = 86400, key_prefix: str = "cache"):
    """Decorator to cache function results in Redis.

    Args:
        ttl: Time-to-live in seconds (default 24 hours)
        key_prefix: Prefix for cache key

    Example:
        @cache_result(ttl=3600, key_prefix="search")
        def search_company(name: str):
            return perform_search(name)
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            if _redis is None:
                return func(*args, **kwargs)

            # Generate cache key
            cache_key_str = cache_key(key_prefix, *args, **kwargs)

            # Try to get from cache
            try:
                cached = _redis.get(cache_key_str)
                if cached:
                    logger.debug(f"Cache HIT: {cache_key_str}")
                    data = json.loads(cached)
                    # Return cached data + metadata if present
                    if isinstance(data, dict) and "_cache_meta" in data:
                        return data["value"]
                    return data
            except (redis.RedisError, json.JSONDecodeError) as e:
                logger.warning(f"Cache read error: {e}")

            # Execute function
            result = func(*args, **kwargs)

            # Store in cache
            try:
                payload = {
                    "_cache_meta": {
                        "cached_at": datetime.utcnow().isoformat(),
                        "ttl": ttl,
                    },
                    "value": result,
                }
                _redis.setex(
                    cache_key_str,
                    ttl,
                    json.dumps(payload, default=str)
                )
                logger.debug(f"Cache SET: {cache_key_str} (TTL={ttl}s)")
            except (redis.RedisError, TypeError) as e:
                logger.warning(f"Cache write error: {e}")

            return result

        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            if _redis is None:
                return await func(*args, **kwargs)

            cache_key_str = cache_key(key_prefix, *args, **kwargs)

            try:
                cached = _redis.get(cache_key_str)
                if cached:
                    logger.debug(f"Cache HIT: {cache_key_str}")
                    data = json.loads(cached)
                    if isinstance(data, dict) and "_cache_meta" in data:
                        return data["value"]
                    return data
            except (redis.RedisError, json.JSONDecodeError) as e:
                logger.warning(f"Cache read error: {e}")

            result = await func(*args, **kwargs)

            try:
                payload = {
                    "_cache_meta": {
                        "cached_at": datetime.utcnow().isoformat(),
                        "ttl": ttl,
                    },
                    "value": result,
                }
                _redis.setex(
                    cache_key_str,
                    ttl,
                    json.dumps(payload, default=str)
                )
                logger.debug(f"Cache SET: {cache_key_str} (TTL={ttl}s)")
            except (redis.RedisError, TypeError) as e:
                logger.warning(f"Cache write error: {e}")

            return result

        return async_wrapper if hasattr(func, '__code__') and func.__code__.co_flags & 0x80 else wrapper

    return decorator


def invalidate_cache(pattern: str):
    """Invalidate all cache keys matching a pattern.

    Args:
        pattern: Redis key pattern (e.g., "competeai:search:*")
    """
    if _redis is None:
        return 0

    try:
        keys = _redis.keys(pattern)
        if keys:
            deleted = _redis.delete(*keys)
            logger.info(f"Invalidated {deleted} cache keys: {pattern}")
            return deleted
        return 0
    except redis.RedisError as e:
        logger.error(f"Cache invalidation error: {e}")
        return 0


def get_cache_stats() -> Dict[str, Any]:
    """Get Redis cache statistics.

    Returns:
        Dictionary with cache stats (keys, memory, hits, misses)
    """
    if _redis is None:
        return {"enabled": False}

    try:
        info = _redis.info()
        return {
            "enabled": True,
            "total_keys": _redis.dbsize(),
            "used_memory": info.get("used_memory_human", "unknown"),
            "hit_rate": info.get("keyspace_hits", 0) / max(info.get("keyspace_hits", 0) + info.get("keyspace_misses", 1), 1),
            "connected": True,
        }
    except redis.RedisError as e:
        logger.error(f"Cache stats error: {e}")
        return {"enabled": True, "connected": False, "error": str(e)}


def cache_search_result(company: str, results: Dict[str, str], ttl: int = 86400) -> bool:
    """Cache search results for a company.

    Args:
        company: Company name
        results: Search results dict
        ttl: Time-to-live in seconds

    Returns:
        True if cached successfully
    """
    if _redis is None:
        return False

    key = cache_key("search", company)
    try:
        _redis.setex(
            key,
            ttl,
            json.dumps(results, default=str)
        )
        logger.debug(f"Cached search results for '{company}' (TTL={ttl}s)")
        return True
    except (redis.RedisError, TypeError) as e:
        logger.warning(f"Failed to cache search for '{company}': {e}")
        return False


def get_cached_search_result(company: str) -> Optional[Dict[str, str]]:
    """Get cached search results for a company.

    Args:
        company: Company name

    Returns:
        Cached results dict or None if not found
    """
    if _redis is None:
        return None

    key = cache_key("search", company)
    try:
        cached = _redis.get(key)
        if cached:
            logger.debug(f"Cache HIT for search '{company}'")
            return json.loads(cached)
        logger.debug(f"Cache MISS for search '{company}'")
        return None
    except (redis.RedisError, json.JSONDecodeError) as e:
        logger.warning(f"Cache read error for '{company}': {e}")
        return None
