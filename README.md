# Product And Order Management API

Django REST Framework API for authentication, user administration, products, and orders. The project uses a custom user model, JWT authentication, PostgreSQL, Redis caching, drf-spectacular OpenAPI docs, UUID primary keys, Unix timestamp fields, and soft delete across core models.

## Implemented Features

### Authentication
- Public registration endpoint
- JWT login returning access and refresh tokens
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

### Product API
- Product and category CRUD
- Filtering with `django-filter`
- Search by product name and description
- Ordering and pagination on list endpoints
- Redis-backed caching on product list and detail responses
- Cache invalidation on product and category write operations

### Order API
- Create orders with nested items
- Role-scoped order listing
- Order detail with related product and category data
- Dedicated order status update endpoint
- Order cancellation with stock restoration rules

### Platform Features
- Environment-based settings for development and production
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

The API will be available at `http://localhost:8000`.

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
- `POST /user/auth/token/refresh/`
- `POST /user/auth/logout/`
- `POST /user/auth/change-password/`
- `POST /user/auth/forgot-password/`
- `POST /user/auth/reset-password/`
- `GET /user/auth/profile/`
- `PATCH /user/auth/profile/`

### User Management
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

### Shopping
- `GET /shopping/cart/`
- `POST /shopping/cart/`
- `PATCH /shopping/cart/<uuid:product_id>/`
- `DELETE /shopping/cart/<uuid:product_id>/`
- `GET /shopping/wishlist/`
- `POST /shopping/wishlist/`
- `DELETE /shopping/wishlist/<uuid:product_id>/`

## Query Optimization

- Product queries use `select_related("category")`.
- Order queries use `select_related("user")`.
- Order detail responses batch-load related products and categories from the embedded order item `product_id` values.
- Order list responses derive item counts from embedded order items.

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

Coverage command:

```bash
coverage run manage.py test
coverage report
```

## Notes

- All resource IDs are UUIDs.
- `created_at` and `updated_at` are stored as Unix timestamp integers.
- Deletes are soft deletes through the shared base model.
- Public sign-up only creates `user` accounts. Role changes are handled through admin user management.
- Forgot-password emails use `PASSWORD_RESET_FRONTEND_URL` and `DEFAULT_FROM_EMAIL`.
- Full endpoint details and examples are in [API_DOCUMENTATION.md](/Users/ztlab78/Desktop/KRA-KPI/Q4-2025-2026/product_and_order_management/API_DOCUMENTATION.md).
