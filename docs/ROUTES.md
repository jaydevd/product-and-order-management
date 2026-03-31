# API Routes

This file is the concise route index for the current codebase.

## Authentication

| Endpoint | Method | Auth | Notes |
|----------|--------|------|-------|
| `/user/auth/sign-up/` | `POST` | No | Public registration; only `user` role allowed |
| `/user/auth/login/` | `POST` | No | Returns access and refresh JWT tokens |
| `/user/auth/token/refresh/` | `POST` | No | Refreshes access token and may rotate refresh token |
| `/user/auth/logout/` | `POST` | Yes | Blacklists the submitted refresh token |
| `/user/auth/change-password/` | `POST` | Yes | Logged-in user password change; requires old, new, and confirm password |
| `/user/auth/forgot-password/` | `POST` | No | Accepts email and always returns a generic success message |
| `/user/auth/reset-password/` | `POST` | No | Resets password using `uid`, `token`, `new_password`, and `confirm_password` |
| `/user/auth/profile/` | `GET` | Yes | Get current user profile |
| `/user/auth/profile/` | `PATCH` | Yes | Update own email or name fields |

## User Management

| Endpoint | Method | Auth | Permission |
|----------|--------|------|------------|
| `/user/users/` | `GET` | Yes | Admin |
| `/user/users/<uuid:user_id>/` | `GET` | Yes | Admin |
| `/user/users/<uuid:user_id>/` | `PATCH` | Yes | Admin |
| `/user/users/<uuid:user_id>/` | `DELETE` | Yes | Admin |

Supported list filters:
- `role`
- `is_active`
- `search`
- `ordering`
- `page`
- `page_size`

## Products

| Endpoint | Method | Auth | Permission |
|----------|--------|------|------------|
| `/products/` | `GET` | Yes | Authenticated user |
| `/products/` | `POST` | Yes | Admin or Manager |
| `/products/<uuid:pk>/` | `GET` | Yes | Authenticated user |
| `/products/<uuid:pk>/` | `PATCH` | Yes | Admin or Manager |
| `/products/<uuid:pk>/` | `PUT` | Yes | Admin or Manager |
| `/products/<uuid:pk>/` | `DELETE` | Yes | Admin |

Product list query params:
- `category`
- `min_price`
- `max_price`
- `is_available`
- `search`
- `ordering`
- `page`
- `page_size`

## Product Categories

| Endpoint | Method | Auth | Permission |
|----------|--------|------|------------|
| `/products/categories/` | `GET` | Yes | Authenticated user |
| `/products/categories/` | `POST` | Yes | Admin or Manager |
| `/products/categories/<uuid:pk>/` | `GET` | Yes | Authenticated user |
| `/products/categories/<uuid:pk>/` | `PATCH` | Yes | Admin or Manager |
| `/products/categories/<uuid:pk>/` | `PUT` | Yes | Admin or Manager |
| `/products/categories/<uuid:pk>/` | `DELETE` | Yes | Admin |

Category list query params:
- `ordering`
- `page`
- `page_size`

## Orders

| Endpoint | Method | Auth | Permission |
|----------|--------|------|------------|
| `/orders/` | `GET` | Yes | Users see own, managers/admins see all |
| `/orders/` | `POST` | Yes | Authenticated user |
| `/orders/<uuid:pk>/` | `GET` | Yes | Scoped by role and ownership |
| `/orders/<uuid:pk>/` | `DELETE` | Yes | Admin |
| `/orders/<uuid:pk>/status/` | `PATCH` | Yes | Admin or Manager |
| `/orders/<uuid:pk>/cancel/` | `POST` | Yes | Owner under rules, or Admin |

Order list query params:
- `status`
- `from_date`
- `to_date`
- `user`
- `search` (order id, customer fields, ordered product snapshot text, category snapshot text)
- `ordering`
- `page`
- `page_size`

Status values:
- `pending`
- `confirmed`
- `shipped`
- `delivered`
- `cancelled`

Allowed status transitions:
- `pending -> confirmed`
- `confirmed -> shipped`
- `shipped -> delivered`

Use `/orders/<uuid:pk>/cancel/` to cancel an order. `cancelled` is not allowed via `/orders/<uuid:pk>/status/`.

Order detail notes:
- detail/create/status responses include embedded `items` plus `timeline`
- detail/create/list responses include a `payment` summary block
- list responses do not include `status_display`
- amounts use `total_amount`

Order create body now includes:
- `items`
- `payment_method` with `razorpay` or `pay_on_delivery`

Behavior:
- `razorpay` orders stay `pending` until payment capture
- `pay_on_delivery` orders are confirmed immediately on creation

## Payments

| Endpoint | Method | Auth | Permission |
|----------|--------|------|------------|
| `/payments/orders/<uuid:order_id>/` | `GET` | Yes | Owner, Admin, Manager |
| `/payments/orders/<uuid:order_id>/checkout/` | `POST` | Yes | Owner |
| `/payments/orders/<uuid:order_id>/confirm/` | `POST` | Yes | Owner |
| `/payments/orders/<uuid:order_id>/refund/` | `POST` | Yes | Admin |
| `/payments/webhooks/razorpay/` | `POST` | No | Razorpay signature validation |

## Shopping

| Endpoint | Method | Auth | Permission |
|----------|--------|------|------------|
| `/shopping/cart/` | `GET` | Yes | Authenticated user |
| `/shopping/cart/` | `POST` | Yes | Authenticated user |
| `/shopping/cart/<uuid:product_id>/` | `PATCH` | Yes | Authenticated user |
| `/shopping/cart/<uuid:product_id>/` | `DELETE` | Yes | Authenticated user |
| `/shopping/wishlist/` | `GET` | Yes | Authenticated user |
| `/shopping/wishlist/` | `POST` | Yes | Authenticated user |
| `/shopping/wishlist/<uuid:product_id>/` | `DELETE` | Yes | Authenticated user |

Shopping list query params:
- `ordering`
- `page`
- `page_size`

Shopping list notes:
- `GET /shopping/cart/` returns paginated `items` plus `pagination` metadata and full-cart `total_amount`
- `GET /shopping/wishlist/` returns paginated `items` plus `pagination` metadata

## Documentation and Admin

| Endpoint | Method | Notes |
|----------|--------|-------|
| `/admin/` | `GET` | Django admin |
| `/api/schema/` | `GET` | OpenAPI schema |
| `/api/docs/` | `GET` | Swagger UI |

## Response Envelope

Success:

```json
{
  "status": 200,
  "data": {},
  "message": "Operation completed successfully."
}
```

Error:

```json
{
  "status": 400,
  "data": null,
  "message": "Validation error. Please check your input.",
  "errors": {}
}
```
