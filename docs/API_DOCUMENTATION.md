# Product and Order Management API Documentation

## Overview

This document reflects the routes and behavior currently implemented in the project. It covers authentication, user management, product and category APIs, order APIs, caching, filtering, pagination, query optimization, error handling, and generated API docs.

## Authentication

Use a JWT access token for protected endpoints:

```http
Authorization: Bearer <access_token>
```

### Register

`POST /user/auth/sign-up/`

```json
{
  "email": "user@example.com",
  "first_name": "Asha",
  "last_name": "Patel",
  "password": "StrongPass123!",
  "role": "user"
}
```

Notes:
- Public registration only creates `user` accounts.
- If `role` is submitted with `admin` or `manager`, validation fails.

Example response:

```json
{
  "status": 201,
  "message": "User registered successfully.",
  "data": {
    "id": "f23c6db1-1d72-4a1d-bdd0-270d8c5d6fd6",
    "email": "user@example.com",
    "first_name": "Asha",
    "last_name": "Patel",
    "role": "user",
    "is_active": true,
    "created_at": 1773100000,
    "updated_at": 1773100000
  }
}
```

### Login

`POST /user/auth/login/`

```json
{
  "email": "user@example.com",
  "password": "StrongPass123!"
}
```

Example response:

```json
{
  "status": 200,
  "message": "Login successful.",
  "data": {
    "access": "jwt-access-token",
    "refresh": "jwt-refresh-token",
    "user": {
      "id": "f23c6db1-1d72-4a1d-bdd0-270d8c5d6fd6",
      "email": "user@example.com",
      "first_name": "Asha",
      "last_name": "Patel",
      "role": "user",
      "is_active": true,
      "created_at": 1773100000,
      "updated_at": 1773100000
    }
  }
}
```

### Google Login

`POST /user/auth/google/`

The frontend must complete the Google OAuth redirect flow and validate OAuth `state`, then submit the authorization code to the API.

```json
{
  "code": "google-authorization-code",
  "redirect_uri": "http://localhost:3000/auth/google/callback"
}
```

Notes:
- `redirect_uri` must match one of `GOOGLE_OAUTH_ALLOWED_REDIRECT_URIS`.
- If exactly one redirect URI is configured, `redirect_uri` may be omitted.
- The API exchanges the code with Google, verifies the returned ID token, and requires a verified Google email.
- Existing active users are linked by email; new users are created with role `user` and an unusable password.
- The response matches password login and returns `access`, `refresh`, and `user`.

### Token Refresh

`POST /user/auth/token/refresh/`

```json
{
  "refresh": "jwt-refresh-token"
}
```

### Logout

`POST /user/auth/logout/`

```json
{
  "refresh": "jwt-refresh-token"
}
```

The refresh token is blacklisted using `rest_framework_simplejwt.token_blacklist`.

### Change Password

`POST /user/auth/change-password/`

```json
{
  "old_password": "StrongPass123!",
  "new_password": "NewStrongPass123!",
  "confirm_password": "NewStrongPass123!"
}
```

Notes:
- This endpoint requires authentication.
- The current password must match `old_password`.

### Forgot Password

`POST /user/auth/forgot-password/`

```json
{
  "email": "user@example.com"
}
```

Example response:

```json
{
  "status": 200,
  "message": "If an account exists for this email, a password reset link has been sent.",
  "data": null
}
```

Notes:
- This endpoint does not require authentication.
- The response is intentionally generic to avoid disclosing whether an email exists.
- If a matching active user exists, the API sends an email using `DEFAULT_FROM_EMAIL`.
- The email includes a frontend reset link based on `PASSWORD_RESET_FRONTEND_URL` with `uid` and `token` query parameters.

### Reset Password

`POST /user/auth/reset-password/`

```json
{
  "uid": "Mg",
  "token": "czt7yt-2f24f0f7f1d7c477b6f1745abf0e8fd1",
  "new_password": "NewStrongPass123!",
  "confirm_password": "NewStrongPass123!"
}
```

Example response:

```json
{
  "status": 200,
  "message": "Password reset successfully.",
  "data": null
}
```

Validation failures include:
- invalid or expired reset token
- malformed `uid`
- mismatched `confirm_password`
- password validator failures on `new_password`

### Profile

- `GET /user/auth/profile/`
- `PATCH /user/auth/profile/`

Updatable fields:
- `email`
- `first_name`
- `last_name`
- `primary_phone_number`
- `alternate_phone_number`

`role` is read-only on the profile endpoint.

Phone number rules:
- country code is always `+91`
- stored number must contain exactly 10 digits
- `alternate_phone_number` must differ from `primary_phone_number`

The profile response also includes the authenticated user's saved addresses.

### Saved Addresses

- `GET /user/addresses/`
- `POST /user/addresses/`
- `GET /user/addresses/<uuid:address_id>/`
- `PATCH /user/addresses/<uuid:address_id>/`
- `DELETE /user/addresses/<uuid:address_id>/`

Address payload shape:

```json
{
  "label": "home",
  "block_number": "12A",
  "house_name": "Sea View",
  "street_area": "Marine Drive",
  "landmark": "Near station",
  "state": "state-uuid",
  "city": "city-uuid",
  "pincode": "pincode-uuid"
}
```

Address validation rules:
- `city` must belong to the selected `state`
- `pincode` must belong to the selected `city`

### Location Master Data

- `GET /user/location/states/`
- `GET /user/location/cities/?state=<state_id_or_code>`
- `GET /user/location/pincodes/?city=<city_id>`

These endpoints are intended for frontend dropdown menus.

## User Management

These endpoints require an admin user.

### List Users

`GET /user/users/`

Supported query parameters:
- `page`
- `page_size`
- `role`
- `is_active`
- `search` (partial, case-insensitive match across `email`, `first_name`, and `last_name`)

Example:

```http
GET /user/users/?role=user&is_active=true&search=@example.com&page=1
```

### Retrieve, Update, Delete User

- `GET /user/users/<uuid:user_id>/`
- `PATCH /user/users/<uuid:user_id>/`
- `DELETE /user/users/<uuid:user_id>/`

Admin updates can modify:
- `email`
- `first_name`
- `last_name`
- `role`
- `is_active`

Delete performs a soft delete and also marks the user inactive.

## Products

## Categories

- `GET /products/categories/`
- `POST /products/categories/`
- `GET /products/categories/<uuid:pk>/`
- `PATCH /products/categories/<uuid:pk>/`
- `DELETE /products/categories/<uuid:pk>/`

Permissions:
- Read: any authenticated user
- Create/update: admin or manager
- Delete: admin only

## Product CRUD

- `GET /products/`
- `POST /products/`
- `GET /products/<uuid:pk>/`
- `PATCH /products/<uuid:pk>/`
- `DELETE /products/<uuid:pk>/`

Permissions:
- Read: any authenticated user
- Create/update: admin or manager
- Delete: admin only

### Product Filters

`GET /products/` supports:
- `category`
- `min_price`
- `max_price`
- `is_available`
- `search`
- `ordering`
- `page`
- `page_size`

Search fields:
- `name`
- `description`

Ordering fields:
- `name`
- `price`
- `stock`
- `created_at`
- `updated_at`

Example:

```http
GET /products/?category=3d2d5a9a-1111-4c11-9999-1d5f61234567&min_price=100&max_price=500&is_available=true&search=monitor&ordering=-price&page=1&page_size=10
```

### Create Product Example

```json
{
  "name": "4K Monitor",
  "description": "27 inch IPS display",
  "price": "399.99",
  "category": "3d2d5a9a-1111-4c11-9999-1d5f61234567",
  "stock": 10,
  "is_available": true
}
```

### Caching

- Product list responses are cached for 300 seconds.
- Product detail responses are cached for 600 seconds.
- Product and category create/update/delete operations call cache invalidation.
- Redis is configured as the default cache backend outside test runs.

## Orders

- `GET /orders/`
- `POST /orders/`
- `GET /orders/<uuid:pk>/`
- `DELETE /orders/<uuid:pk>/`
- `PATCH /orders/<uuid:pk>/status/`
- `POST /orders/<uuid:pk>/cancel/`

### Order Permissions

- Create: any authenticated user
- List: users see only their own orders; managers and admins see all orders
- Detail: same visibility rule as list
- Status update: manager or admin
- Cancel: user can cancel own pending or confirmed order; admin can cancel any non-delivered order
- Delete: admin only

### Order Contact Data

Order create requests now require valid phone and address data for that checkout.

Use saved references when the user already has profile contact data:

```json
{
  "items": [
    {
      "product": "product-uuid",
      "quantity": 2
    }
  ],
  "phone_type": "primary",
  "address_id": "address-uuid"
}
```

First-checkout seeding is supported only for missing user contact data:

```json
{
  "items": [
    {
      "product": "product-uuid",
      "quantity": 1
    }
  ],
  "phone_number": "9876543210",
  "address": {
    "block_number": "21",
    "house_name": "Green Residency",
    "street_area": "Andheri East",
    "landmark": "Metro Gate 2",
    "state": "state-uuid",
    "city": "city-uuid",
    "pincode": "pincode-uuid"
  }
}
```

Checkout behavior:
- if the user already has a saved phone number, use `phone_type`
- if the user already has a saved address, use `address_id`
- if the user is missing a phone number, submitted `phone_number` is saved as `primary_phone_number`
- if the user is missing an address, submitted `address` is saved as the first `UserAddress`
- seeded addresses created from checkout always keep `label` blank
- the final `contact_phone_number` and `delivery_address` are snapshotted onto the order and do not change later

Order detail responses include:
- `contact_phone_number`
- `delivery_address`

Order list responses intentionally omit those contact snapshot fields.

### Create Order Example

`POST /orders/`

```json
{
  "items": [
    {
      "product": "b94a1c5d-2222-4a6e-aaaa-8fa761234567",
      "quantity": 2
    }
  ]
}
```

Behavior:
- Validates duplicate products within the payload.
- Locks products with `select_for_update()` during creation.
- Deducts product stock.
- Sets `is_available` to `false` when stock reaches zero.
- Calculates `total_amount` server-side.
- Stores item-level order data inside `Order.items` as lean JSON using `product_id`, `quantity`, `price`, and timestamps.

### Order Filters

`GET /orders/` supports:
- `status`
- `from_date`
- `to_date`
- `user`
- `search`
- `ordering`
- `page`
- `page_size`

Search fields:
- `user__email`
- `user__first_name`
- `user__last_name`

Ordering fields:
- `created_at`
- `updated_at`
- `total_amount`
- `status`

### Status Updates

Allowed transitions:
- `pending -> confirmed`
- `confirmed -> shipped`
- `shipped -> delivered`

Any transition to `cancelled` is rejected by the status serializer. Orders must be cancelled through `POST /orders/<uuid:pk>/cancel/`.

## Query Optimization

The project already applies the required optimization patterns:

- Eager loading with `select_related(...)`:
  - Products load `category`
  - Orders load `user`
  - Cart and wishlist items load `product__category`
- Batched collection loading with `prefetch_related(Prefetch(...))` for active order items on the orders queryset
- SQL-side aggregation with `annotate(Count(...))` to expose `item_count` without per-order count queries
- Row locking with `select_for_update()` during order creation so stock validation and deduction happen safely under concurrency
- Database indexes on common lookup/sort columns:
  - Products: `category`, `is_available`, `created_at`
  - Orders: `user`, `status`, `created_at`
  - Shopping: `user`, `product`
- Partial unique constraints on active cart and wishlist rows to avoid duplicate `(user, product)` records
- Cache-backed product reads with versioned invalidation to reduce repeated list/detail query cost

These optimizations are implemented in [products/views.py](/Users/ztlab78/Desktop/KRA-KPI/Q4-2025-2026/product_and_order_management/products/views.py) and [orders/views.py](/Users/ztlab78/Desktop/KRA-KPI/Q4-2025-2026/product_and_order_management/orders/views.py).

## Pagination

All list endpoints use the shared paginator in [common/pagination.py](/Users/ztlab78/Desktop/KRA-KPI/Q4-2025-2026/product_and_order_management/common/pagination.py).

Default behavior:
- `page_size=10`
- client override allowed through `page_size`
- `max_page_size=100`

Paginated payload shape:

```json
{
  "items": [],
  "pagination": {
    "page": 1,
    "page_size": 10,
    "total_items": 20,
    "total_pages": 2,
    "has_next": true,
    "has_previous": false
  }
}
```

Shopping list exceptions:
- `GET /shopping/cart/` adds `total_amount` to the paginated payload, and that amount is computed across the full cart rather than only the current page.
- `GET /shopping/wishlist/` uses the standard paginated payload shape without extra aggregate fields.

## Error Handling

The custom exception handler is configured in [config/exceptions.py](/Users/ztlab78/Desktop/KRA-KPI/Q4-2025-2026/product_and_order_management/config/exceptions.py).

Handled cases:
- serializer validation errors
- Django validation errors
- authentication failures
- permission denied responses
- not found responses
- unexpected server errors

Standard HTTP statuses used across the API include `200`, `201`, `400`, `401`, `403`, and `404`.

## API Documentation

Generated docs are exposed at:
- `GET /api/schema/`
- `GET /api/docs/`

The project uses `drf-spectacular` with schema tags applied on authentication, user, product, and order views.

## Testing

Automated tests currently cover:
- authentication flows
- profile and admin user management
- product filters, permissions, category CRUD, and caching
- order creation, permissions, detail payloads, status changes, cancellation, and soft delete
- model behavior for UUIDs, Unix timestamps, and soft delete

Run:

```bash
python manage.py test
```

Optional SQLite test override:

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

Coverage can be measured locally against PostgreSQL

Latest measured result:
- Date: March 19, 2026
- Environment: PostgreSQL via Docker Compose `db` service
- Total coverage: `91%`
- Threshold status: above the `70%` target

This result reflects the current suite at the time of measurement and should be re-run after meaningful test or application changes.
Content-Type: application/json

{
    "product_ids": ["id1", "id2", "id3"],
    "is_available": true
}
```

---

## Order Management API

### 1. Orders

#### List Orders
- **Users**: See only their own orders
- **Managers/Admins**: See all orders

```bash
GET /api/orders/
```

**Query Parameters:**
- `status`: Filter by order status (pending, confirmed, shipped, delivered, cancelled)
- `created_at__gte`: From date (2026-02-17)
- `created_at__lte`: To date
- `user`: Filter by user ID (Admin/Manager only)
- `total_price__gte`: Minimum order amount
- `total_price__lte`: Maximum order amount
- `search`: Search by exact order id, user email/name, ordered product snapshot name/description, or snapshot category name
- `ordering`: Order by created_at, total_price, or status
- `page`: Page number

**Examples:**

```bash
# List user's orders
GET /api/orders/

# Filter by status
GET /api/orders/?status=confirmed

# Search by user email (Admin/Manager only)
GET /api/orders/?search=john@example.com

# Filter by date range
GET /api/orders/?created_at__gte=2026-02-01&created_at__lte=2026-02-17

# By price range
GET /api/orders/?total_price__gte=100&total_price__lte=500

# Sorted by newest first
GET /api/orders/?ordering=-created_at

# Sorted by lowest price
GET /api/orders/?ordering=total_price
```

#### Create Order
```bash
POST /api/orders/
Content-Type: application/json

{
    "items": [
        {
            "product_id": "product_id_1",
            "quantity": 2
        },
        {
            "product_id": "product_id_2",
            "quantity": 1
        }
    ]
}
```

**Validation:**
- At least one item required
- No duplicate products
- Product must be available
- Stock must be sufficient
- User is automatically set to authenticated user

**Response (201 Created):**
```json
{
    "id": "550e8400-e29b-41d4-a716-446655440001",
    "user": "user_id",
    "user_email": "user@example.com",
    "status": "pending",
    "items": [...],
    "total_price": "2599.98",
    "created_at": 1739735400,
    "updated_at": 1739735400
}
```

#### Get Order Details
```bash
GET /api/orders/{id}/
```

**Response includes:**
- Order information with status
- All items with product details
- User information
- Timestamps

Users can only view their own orders unless they are admin/manager.

#### Update Order Status (Admin/Manager only)
```bash
PATCH /api/orders/{id}/update_status/
Content-Type: application/json

{
    "status": "confirmed"
}
```

**Valid Status Transitions:**
```
pending -> confirmed
confirmed -> shipped
shipped -> delivered
delivered -> (no transitions)
cancelled -> (no transitions)
```

`cancelled` cannot be set from the status update endpoint. Use `POST /api/orders/{id}/cancel/` to cancel an order.

#### Cancel Order
```bash
POST /api/orders/{id}/cancel/
```

**Rules:**
- Users can cancel their own orders if not shipped/delivered
- Admins can cancel any order except delivered
- Returns updated order details

#### Get User's Orders
```bash
GET /api/orders/my_orders/
```

**Query Parameters:**
- `status`: Filter by status (optional)
- `ordering`: Order results

#### Filter Orders by Status (Admin/Manager only)
```bash
GET /api/orders/by_status/?status=pending
```

**Valid statuses:** pending, confirmed, shipped, delivered, cancelled

#### Get Orders by User (Admin/Manager only)
```bash
GET /api/orders/by_user/?user_id={user_id}
```

#### Get Order Summary (Admin/Manager only)
```bash
GET /api/orders/summary/
```

**Query Parameters (optional):**
- `from_date`: Start date (YYYY-MM-DD)
- `to_date`: End date (YYYY-MM-DD)

**Response:**
```json
{
    "status": 200,
    "message": "Order summary retrieved successfully.",
    "data": {
        "total_orders": 150,
        "total_revenue": 45000.50,
        "status_breakdown": {
            "pending": 20,
            "confirmed": 50,
            "shipped": 30,
            "delivered": 45,
            "cancelled": 5
        },
        "from_date": "2026-02-01",
        "to_date": "2026-02-17"
    }
}
```

---

## Role-Based Permissions

### Product Operations

| Operation | User | Manager | Admin |
|-----------|------|---------|-------|
| List Products | ✓ | ✓ | ✓ |
| View Details | ✓ | ✓ | ✓ |
| Create | ✗ | ✓ | ✓ |
| Update | ✗ | ✓ | ✓ |
| Delete | ✗ | ✗ | ✓ |
| Bulk Update | ✗ | ✗ | ✓ |

### Order Operations

| Operation | User | Manager | Admin |
|-----------|------|---------|-------|
| List Own | ✓ | ✓* | ✓* |
| View Own | ✓ | ✓* | ✓* |
| Create Own | ✓ | ✓* | ✓* |
| Cancel Own | ✓ | ✓* | ✓* |
| Update Status | ✗ | ✓ | ✓ |
| View All | ✗ | ✓ | ✓ |
| Cancel Any | ✗ | ✗ | ✓ |
| Delete | ✗ | ✗ | ✓ |
| Summary | ✗ | ✓ | ✓ |

*Managers and Admins can see all; Users see only their own.

---

## Error Responses

All errors follow a consistent format:

```json
{
    "status": 400,
    "message": "Validation error. Please check your input.",
    "data": null,
    "errors": {
        "field_name": ["error message"],
        "another_field": ["another error"]
    }
}
```

### Timestamp Format

All timestamps in API responses are returned as **Unix timestamps** (seconds since epoch), not ISO datetime strings.

**Example:**
- Unix timestamp: `1739735400` (represents Feb 17, 2026, 10:00:00 UTC)
- Fields using this format: `created_at`, `updated_at` in all resources

### Common Status Codes

| Code | Meaning |
|------|---------|
| 200 | OK - Successful GET/PATCH/DELETE |
| 201 | Created - Successful POST |
| 400 | Bad Request - Validation error |
| 401 | Unauthorized - Missing/invalid token |
| 403 | Forbidden - Permission denied |
| 404 | Not Found - Resource doesn't exist |
| 500 | Server Error - Unexpected error |

---

## Caching

### Product List Cache
- **TTL**: 5 minutes (300 seconds)
- **Cache Key**: `product_list:{query_params}`
- **Invalidated On**: Create, update, delete product

### Product Detail Cache
- **TTL**: 10 minutes (600 seconds)
- **Cache Key**: `product_detail:{product_id}`
- **Invalidated On**: Update, delete product

### Cache Headers
List and detail endpoints include the cached response if available within TTL.

---

## Pagination

All list endpoints support pagination with default page size of 10 items.

**Query Parameter:** `page`

**Response Format:**
```json
{
    "count": 100,
    "next": "http://example.com/api/products/?page=2",
    "previous": null,
    "results": [...]
}
```

---

## Examples: Complete Workflows

### Workflow 1: Create and Order a Product

1. **Create Product Category** (as Admin/Manager)
```bash
POST /api/products/categories/
{
    "name": "Electronics",
    "description": "Electronic devices"
}
```

2. **Create Product** (as Admin/Manager)
```bash
POST /api/products/
{
    "name": "iPhone 14",
    "description": "Latest iPhone",
    "price": "999.99",
    "category": "{category_id}",
    "stock": 100,
    "is_available": true
}
```

3. **Create Order** (as authenticated User)
```bash
POST /api/orders/
{
    "items": [
        {
            "product_id": "{product_id}",
            "quantity": 1
        }
    ]
}
```

4. **Update Order Status** (as Admin/Manager)
```bash
PATCH /api/orders/{order_id}/update_status/
{
    "status": "confirmed"
}
```

5. **View Order Details** (as User or Admin/Manager)
```bash
GET /api/orders/{order_id}/
```

### Workflow 2: Search and Filter Products

1. **Filter by Category and Price**
```bash
GET /api/products/?category={category_id}&price__lte=500&is_available=true
```

2. **Search by Name**
```bash
GET /api/products/?search=iphone
```

3. **Sort by Price (Low to High)**
```bash
GET /api/products/?ordering=price
```

### Workflow 3: Get Order Statistics (Admin/Manager)

1. **Get Summary of All Orders**
```bash
GET /api/orders/summary/
```

2. **Get Orders by Status**
```bash
GET /api/orders/by_status/?status=pending
```

3. **Get Orders by Specific User**
```bash
GET /api/orders/by_user/?user_id={user_id}
```

---

## Best Practices

1. **Always Include Authentication**: All endpoints require JWT token in Authorization header
2. **Use Pagination**: Don't fetch all items at once; use pagination for large datasets
3. **Leverage Caching**: Product list and detail are cached; allow time for fresh data
4. **Validate Input**: Check required fields before making requests
5. **Handle Errors**: Implement proper error handling for all API calls
6. **Monitor Permissions**: Ensure users have required roles for sensitive operations
7. **Use Filters**: Take advantage of filtering and search for optimal performance
8. **Handle Timestamps**: Remember that all `created_at` and `updated_at` fields are Unix timestamps (integers), not ISO datetime strings. Convert them as needed for your application
