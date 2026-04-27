from functools import wraps

from django.conf import settings
from django.core.cache import cache
from rest_framework.response import Response


# Cache key constants
PRODUCT_LIST_CACHE_KEY_PREFIX = "product_list:"
PRODUCT_DETAIL_CACHE_KEY_PREFIX = "product_detail:"
PRODUCT_CACHE_KEY_VERSION = "product_cache_version"


def is_product_cache_enabled():
    """Return whether product cache reads/writes should use Redis."""
    return getattr(settings, "REDIS_ENABLED", True)


def get_cache_version():
    """Get current cache version for products."""
    if not is_product_cache_enabled():
        return 1

    version = cache.get(PRODUCT_CACHE_KEY_VERSION)
    if version is None:
        version = 1
        cache.set(PRODUCT_CACHE_KEY_VERSION, version, None)  # No expiration
    return version


def increment_cache_version():
    """Increment cache version to invalidate all product caches."""
    if not is_product_cache_enabled():
        return 1

    version = get_cache_version()
    cache.set(PRODUCT_CACHE_KEY_VERSION, version + 1, None)
    return version + 1


def make_product_list_cache_key(query_string, audience="default"):
    """Generate cache key for product list."""
    version = get_cache_version()
    return f"{PRODUCT_LIST_CACHE_KEY_PREFIX}v{version}:{audience}:{query_string}"


def make_product_detail_cache_key(product_id, audience="default"):
    """Generate cache key for product detail."""
    version = get_cache_version()
    return f"{PRODUCT_DETAIL_CACHE_KEY_PREFIX}v{version}:{audience}:{product_id}"


def cache_product_list(timeout=300):
    """
    Decorator to cache product list endpoint.
    Default timeout: 5 minutes (300 seconds).
    Uses cache versioning to invalidate all product list cache at once.
    """
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(self, request, *args, **kwargs):
            if not is_product_cache_enabled():
                return view_func(self, request, *args, **kwargs)

            # Generate cache key from query parameters
            query_string = request.query_params.urlencode()
            cache_key = make_product_list_cache_key(query_string)
            
            # Try to get from cache
            cached_data = cache.get(cache_key)
            if cached_data is not None:
                return Response(cached_data)
            
            # Call the view function
            response = view_func(self, request, *args, **kwargs)
            
            # Cache the response data if successful
            if response.status_code == 200:
                cache.set(cache_key, response.data, timeout)
            
            return response
        
        return wrapper
    return decorator


def cache_product_detail(timeout=600):
    """
    Decorator to cache product detail endpoint.
    Default timeout: 10 minutes (600 seconds).
    Uses cache versioning to invalidate all product detail cache at once.
    """
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(self, request, *args, **kwargs):
            if not is_product_cache_enabled():
                return view_func(self, request, *args, **kwargs)

            product_id = kwargs.get('pk')
            cache_key = make_product_detail_cache_key(product_id)
            
            # Try to get from cache
            cached_data = cache.get(cache_key)
            if cached_data is not None:
                return Response(cached_data)
            
            # Call the view function
            response = view_func(self, request, *args, **kwargs)
            
            # Cache the response data if successful
            if response.status_code == 200:
                cache.set(cache_key, response.data, timeout)
            
            return response
        
        return wrapper
    return decorator


def invalidate_product_cache(scope='all'):
    """
    Invalidate product cache by incrementing version counter.
    
    Args:
        scope: 'all' to invalidate all caches, 'detail' to invalidate only detail caches
    
    This approach works with all cache backends including Redis.
    By incrementing the version, all old cache keys become inaccessible.
    """
    if not is_product_cache_enabled():
        return True

    if scope == 'all':
        # Invalidate both list and detail caches
        increment_cache_version()
    elif scope == 'detail':
        # For detail-only invalidation, we would need to track product IDs
        # For now, we invalidate all (simpler approach)
        increment_cache_version()
    
    return True


def clear_all_product_caches():
    """
    Clear all product-related caches by resetting version counter.
    This is more aggressive and should only be used if needed.
    """
    if not is_product_cache_enabled():
        return

    cache.delete(PRODUCT_CACHE_KEY_VERSION)
    get_cache_version()  # Reinitialize
