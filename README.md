# Product And Order Management API

Django REST Framework API for authentication, user administration, products, and orders. The project uses a custom user model, JWT authentication, PostgreSQL, Redis caching, drf-spectacular OpenAPI docs, UUID primary keys, Unix timestamp fields, and soft delete across core models.

## Implemented Features

### Authentication
- Public registration endpoint
- JWT login returning access and refresh tokens
- Google OAuth authorization-code login returning the same JWT response shape
- Token refresh endpoint
- Logout with refresh token blacklisting
- Authenticated password change endpoint
- Forgot password request endpoint
- Password reset confirmation endpoint
- Profile view/update endpoint

### User Management
- Admin-only user listing and detail management
- Role-aware permissions across user, product, and order operations
- Custom user model via `AUTH_USER_MODEL`
- India-only phone number support with fixed `+91` country code and 10-digit validation
- Multiple saved user addresses with structured state/city/pincode fields
- Location master-data APIs for states, cities, and pincodes

### Product API
- Product and category CRUD
- Filtering with `django-filter`
- Search by product name and description
- Ordering and pagination on list endpoints
- Redis-backed caching on product list and detail responses
- Cache invalidation on product and category write operations

### Order API
- Create orders with nested items
- Persist the exact phone number and delivery address used for each order
- Seed a user's missing primary phone number and first saved address from checkout when needed
- Role-scoped order listing
- Order detail with related product and category data
- Dedicated order status update endpoint
- Order cancellation with stock restoration rules

### Platform Features
- Standard Django settings package with environment-specific modules for development, staging, and production
- Custom exception handler with a consistent response envelope
- Swagger UI and OpenAPI schema generation with drf-spectacular
- Docker, PostgreSQL, Redis, and Nginx configuration
- Automated API and model tests

## Response Format

Successful responses use:

```json
{
  "status": 200,
  "data": {},
  "message": "Operation completed successfully."
}
```

Error responses use:

```json
{
  "status": 400,
  "data": null,
  "message": "Validation error. Please check your input.",
  "errors": {
    "field": ["message"]
  }
}
```

## Setup

### Local

1. Create and activate a virtual environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Review `.env` and update values if needed.
4. Start PostgreSQL and Redis, then run:

```bash
python manage.py migrate
python manage.py runserver
```

The location master tables are seeded through migrations with app-managed India state/city/pincode data and can be extended later through the admin.

The API will be available at `http://localhost:8000`.

Settings are selected by `ENVIRONMENT` while the project entrypoints continue to use `config.settings`:

```bash
ENVIRONMENT=development python manage.py runserver
ENVIRONMENT=staging python manage.py check
ENVIRONMENT=production python manage.py check
```

Supported environments:
- `development`
- `staging`
- `production`

Environment notes:
- `development` includes local-safe defaults for `DEBUG`, hosts, and trusted origins.
- `staging` and `production` require explicit `SECRET_KEY` and `ALLOWED_HOSTS`.
- Django test runs still use test-specific overrides such as locmem cache, in-memory email, fast password hashing, and disabled migrations.

### Docker

Run the full stack:

```bash
docker compose up --build
```

Available services:
- API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/api/docs/`
- OpenAPI schema: `http://localhost:8000/api/schema/`
- Nginx: `http://localhost:8080`
- PostgreSQL host port: `5433`
- Redis host port: `6379`

## Core Endpoints

### Authentication
- `POST /user/auth/sign-up/`
- `POST /user/auth/login/`
- `POST /user/auth/google/`
- `POST /user/auth/token/refresh/`
- `POST /user/auth/logout/`
- `POST /user/auth/change-password/`
- `POST /user/auth/forgot-password/`
- `POST /user/auth/reset-password/`
- `GET /user/auth/profile/`
- `PATCH /user/auth/profile/`

Google login flow:
- The frontend sends the user through Google OAuth and validates the OAuth `state`.
- The frontend posts `code` and `redirect_uri` to `POST /user/auth/google/`.
- The API exchanges the code with Google, verifies the Google ID token, then returns `access`, `refresh`, and `user` in the same envelope as password login.
- Configure `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, and `GOOGLE_OAUTH_ALLOWED_REDIRECT_URIS` before enabling this endpoint.

### User Management
- `GET /user/addresses/`
- `POST /user/addresses/`
- `GET /user/addresses/<uuid:address_id>/`
- `PATCH /user/addresses/<uuid:address_id>/`
- `DELETE /user/addresses/<uuid:address_id>/`
- `GET /user/location/states/`
- `GET /user/location/cities/?state=<state_id_or_code>`
- `GET /user/location/pincodes/?city=<city_id>`
- `GET /user/users/`
- `GET /user/users/<uuid:user_id>/`
- `PATCH /user/users/<uuid:user_id>/`
- `DELETE /user/users/<uuid:user_id>/`

### Products
- `GET /products/`
- `POST /products/`
- `GET /products/<uuid:pk>/`
- `PATCH /products/<uuid:pk>/`
- `DELETE /products/<uuid:pk>/`
- `GET /products/categories/`
- `POST /products/categories/`
- `GET /products/categories/<uuid:pk>/`
- `PATCH /products/categories/<uuid:pk>/`
- `DELETE /products/categories/<uuid:pk>/`

### Orders
- `GET /orders/`
- `POST /orders/`
- `GET /orders/<uuid:pk>/`
- `DELETE /orders/<uuid:pk>/`
- `PATCH /orders/<uuid:pk>/status/` for lifecycle updates (`pending -> confirmed -> shipped -> delivered`)
- `POST /orders/<uuid:pk>/cancel/` as the only way to cancel an order

Order checkout contact rules:
- if the user already has saved phone/address data, submit `phone_type` and `address_id`
- if the user is missing phone and/or address data, checkout can seed the missing values and those seeded values are also snapshotted onto the order
- seeded checkout addresses are saved with a blank `label`

### Shopping
- `GET /shopping/cart/`
- `POST /shopping/cart/`
- `PATCH /shopping/cart/<uuid:product_id>/`
- `DELETE /shopping/cart/<uuid:product_id>/`
- `GET /shopping/wishlist/`
- `POST /shopping/wishlist/`
- `DELETE /shopping/wishlist/<uuid:product_id>/`

Shopping list query params:
- `page`
- `page_size`

Shopping list response notes:
- `GET /shopping/cart/` returns paginated `items`, `pagination`, and full-cart `total_amount`
- `GET /shopping/wishlist/` returns paginated `items` and `pagination`

## Query Optimization

- `select_related(...)` is used to eager-load single-value relationships and avoid N+1 queries:
  - Products load `category`
  - Orders load `user`
  - Cart and wishlist items load `product__category`
- `prefetch_related(Prefetch(...))` is used on order list/detail queries to batch-load active `OrderItem` rows once and reuse them during serialization.
- `annotate(Count(...))` is used on the orders queryset to compute `item_count` in SQL instead of issuing per-order count queries.
- `select_for_update()` is used during order creation to lock product rows while stock is checked and decremented, preventing race conditions and overselling.
- Database indexes back the most common filters and sort paths:
  - Products: `category`, `is_available`, `created_at`
  - Orders: `user`, `status`, `created_at`
  - Shopping: `user`, `product`
- Partial unique constraints on cart and wishlist rows prevent duplicate active records per `(user, product)` pair, which keeps lookup/update paths simple and efficient.
- Product read endpoints are cache-backed:
  - List responses are cached for 300 seconds
  - Detail responses are cached for 600 seconds
  - Cache invalidation uses versioned keys so write operations can invalidate cached catalog responses without scanning keys

## Caching

- Product list responses are cached for 5 minutes.
- Product detail responses are cached for 10 minutes.
- Redis is the default cache backend outside tests.
- Cache invalidation uses a versioned key strategy in [products/cache_utils.py](/Users/ztlab78/Desktop/KRA-KPI/Q4-2025-2026/product_and_order_management/products/cache_utils.py).

## Testing

Run the suite:

```bash
.venv/bin/python manage.py test
```

Run with SQLite if PostgreSQL is unavailable locally:

```bash
DB_ENGINE=django.db.backends.sqlite3 .venv/bin/python manage.py test
```

Validate the environment modules with SQLite:

```bash
ENVIRONMENT=development DB_ENGINE=django.db.backends.sqlite3 .venv/bin/python manage.py check
ENVIRONMENT=staging DB_ENGINE=django.db.backends.sqlite3 SECRET_KEY=staging-secret ALLOWED_HOSTS=staging.example.com .venv/bin/python manage.py check
ENVIRONMENT=production DB_ENGINE=django.db.backends.sqlite3 SECRET_KEY=production-secret ALLOWED_HOSTS=api.example.com .venv/bin/python manage.py check
```

Coverage command:

```bash
DB_ENGINE=django.db.backends.postgresql \
DB_NAME=db_name \
DB_USER=db_user \
DB_PASSWORD='db_password' \
DB_HOST=127.0.0.1 \
DB_PORT=5433 \
.venv/bin/python -m coverage run manage.py test

.venv/bin/python -m coverage report
```

## Notes

- All resource IDs are UUIDs.
- `created_at` and `updated_at` are stored as Unix timestamp integers.
- Deletes are soft deletes through the shared base model.
- User phone numbers store exactly 10 digits and always use India country code `+91`.
- Settings are organized under [config/settings](/Users/ztlab78/Desktop/KRA-KPI/Q4-2025-2026/product-and-order-management/config/settings) and selected by `ENVIRONMENT`.
- Public sign-up only creates `user` accounts. Role changes are handled through admin user management.
- Forgot-password emails use `PASSWORD_RESET_FRONTEND_URL` and `DEFAULT_FROM_EMAIL`.
- Full endpoint details and examples are in [API_DOCUMENTATION.md](/Users/ztlab78/Desktop/KRA-KPI/Q4-2025-2026/product-and-order-management/docs/API_DOCUMENTATION.md).
