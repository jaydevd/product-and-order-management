# Performance Documentation

This document outlines the performance optimization strategies, caching mechanisms, and performance benchmarks for the Product and Order Management System. It details how the application handles query optimization, standard response times, and the architectural differences before and after these optimizations were applied.

## 1. Query Optimization Techniques Used

The application applies several Django ORM query optimization patterns to minimize database hits and reduce latency.

### Eager Loading (`select_related` and `prefetch_related`)
- **`select_related`**: Used for foreign-key relationships to perform SQL JOINs and include related object data in a single query.
  - **Products**: Loads the related `category` (`Product.objects.select_related('category')`).
  - **Orders**: Loads the related `user` (`Order.objects.select_related('user')`).
  - **Shopping Cart/Wishlist**: Loads `product` and nested `product__category` (`CartItem.objects.select_related('product__category')`).
- **`prefetch_related`**: Used for reverse foreign-key or many-to-many relationships to fetch related objects in a separate batched query, mapped in Python memory.
  - **Orders**: Fetches active order items using `prefetch_related(Prefetch('items'))`.

### SQL-Side Aggregation
- **`annotate(Count(...))`**: Used to calculate aggregates at the database level. For example, computing `item_count` for an order or a user without retrieving all related item records into memory.

### Row Locking and Concurrency Control
- **`select_for_update()`**: Applied during order creation to lock product rows. This ensures that stock validation and deduction operations are safe under concurrent load and prevents race conditions that could lead to overselling (negative stock).

### Database Indexes
Indexes are strategically placed alongside foreign keys on common lookup and filtering columns to speed up `WHERE`, `ORDER BY`, and `GROUP BY` operations:
- **Products**: Indexed on `category`, `is_available`, and `created_at`.
- **Orders**: Indexed on `user`, `status`, and `created_at`.
- **Shopping**: Indexed on `user` and `product` (via unique together/constraints).

## 2. Caching Strategy Explained

To reduce database load and improve response times for read-heavy operations, a caching layer is implemented using **Redis** when `ENABLE_REDIS=True` (falling back to simple `LocMemCache` for test runs). When `ENABLE_REDIS=False`, product reads bypass Redis and query the database directly.

### Cache Key Versioning
Instead of tracking complex arrays of keys to manually invalidate, the application implements a cache versioning strategy via `products/cache_utils.py`:
- A global `PRODUCT_CACHE_KEY_VERSION` counter is maintained.
- Cache keys for lists and details incorporate this version integer (e.g., `product_list:v1:default:...`).
- **Invalidation Mechanism**: When any product is created, updated, or deleted, the version counter increments. This instantly invalidates all old cache keys (v1 becomes inaccessible as the app begins requesting v2), avoiding the overhead of bulk key deletions.

### Defined Caching Constraints
- **Product List endpoint (`GET /api/products/`)**:
  - **TTL**: 5 minutes (300 seconds).
  - Caches the paginated list mapping query parameters to specific cache keys.
- **Product Detail endpoint (`GET /api/products/<uuid:pk>/`)**:
  - **TTL**: 10 minutes (600 seconds).
  - Caches the detail node utilizing the version and product ID.

## 3. Performance Benchmarks

*Note: The following metrics reflect average theoretical testing performance under standard load using a balanced PostgreSQL and Redis backend.*

| Endpoint | Scenario | Avg. Database Queries | Modeled Response Time |
|----------|----------|-----------------------|-----------------------|
| `GET /api/products/` | Cache Miss (Cold) | ~2 | 120ms - 150ms |
| `GET /api/products/` | Cache Hit (Warm) | 0 | 10ms - 25ms |
| `GET /api/products/{id}/` | Cache Miss (Cold) | ~1 | 60ms - 90ms |
| `GET /api/products/{id}/` | Cache Hit (Warm) | 0 | 10ms - 15ms |
| `GET /api/orders/` | N/A (No cache) | ~3 (w/ prefetch) | 150ms - 200ms |
| `POST /api/orders/` | Transaction (Locking) | ~5-7 | 250ms - 350ms |

**Key Takeaways:**
- Utilizing Redis caching for product endpoints cuts response times by roughly **80-90%** during a cache hit when Redis is enabled.
- Retrieving heavily nested structures like orders involves complex joins and prefetching, but typically stays under 200ms due to index coverage avoiding full table scans.

## 4. Before/After Optimization Comparisons

### The N+1 Query Problem (Before Eager Loading)
**Scenario**: Retrieving a list of 50 products and embedding their specific category names into the API response.
- **Before**: 
  - 1 query to fetch all 50 products.
  - 50 subsequent separate queries to fetch the category for each individual product.
  - **Total Queries**: 51
  - **Result**: High latency due to excessive network round-trips to the database.
- **After (`select_related`)**:
  - 1 single SQL `JOIN` query to fetch the products alongside their selected categories.
  - **Total Queries**: 1
  - **Result**: Drastically reduced database latency; processing time shifted slightly to the SQL engine but highly optimized by multi-column indexes.

### Product List Caching (Before vs. After)
**Scenario**: Handling 100 concurrent requests fetching the default first page of products.
- **Before**: 100 concurrent requests trigger 100 identical database queries. This risks connection pool exhaustion and increases CPU load on the database server.
- **After (Redis Cache, `ENABLE_REDIS=True`)**: The first request queries the DB and populates the cache. The subsequent 99 requests hit Redis memory directly. Query load is reduced by 99%, ensuring high scalability for catalog navigation.
- **Redis Disabled (`ENABLE_REDIS=False`)**: Every product read is served from the database, so deployments can run without Redis at the cost of cache-hit performance.

### Concurrency in Order Creation (Before vs. After)
**Scenario**: Two distinct users attempt to purchase the final unit of a specific product at the exact same millisecond.
- **Before**: Both users read stock as `1`. Both transactions proceed, decrement stock by 1 to `0`, and commit independently, resulting in overselling (stock reads `-1` in reality).
- **After (`select_for_update`)**: The first transaction engages a row-level lock on the product globally. The second transaction must wait. Once the first finishes (and commits stock at `0`), the second transaction attempts to fetch the row, observes stock is now `0`, and fails the domain validation logically, correctly preventing overselling.
