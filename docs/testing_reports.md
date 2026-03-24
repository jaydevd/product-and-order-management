# Testing Reports

This document provides a comprehensive overview of the testing efforts for the Product and Order Management project. It includes the results of the test suite execution, the test coverage report, and an exhaustive list of all tested test cases.

## Test Suite Results

The test suite was executed using Django's default test runner (`manage.py test`).

- **Total Tests Run:** 79
- **Passed:** 77
- **Failed:** 2
- **Duration:** ~96 seconds

### Failures Details

1. **`test_profile_retrieve_and_update`** (in `user.tests.UserApiTests`)
   - **Error:** `AssertionError: 404 != 200`
   - **Reason:** Expected a 200 OK status on `GET /api/v1/user/profile/` or similar endpoint, but received a 404 Not Found instead. This suggests a routing or permission issue for profile retrieval.
2. **`test_profile_update_ignores_read_only_fields_and_only_updates_authenticated_user`** (in `user.tests.UserApiTests`)
   - **Error:** `AssertionError: 404 != 200`
   - **Reason:** Similar to the above, this received a 404 Not Found instead of the expected 200 OK during a profile update operation.

## Test Coverage Report

Coverage was gathered using the `coverage` package. The total project coverage stands at **79%**, with 2749 executable statements and 580 missed statements.

### Coverage Breakdown Summary

| Module | Statements | Missed | Coverage |
|--------|------------|--------|----------|
| **orders** (views, serializers, models) | ~537 | ~38 | **~93%** |
| **products** (views, serializers, models, cache) | ~335 | ~74 | **~78%** |
| **shopping** (views, serializers, models) | ~225 | ~41 | **~82%** |
| **user** (views, serializers, models, permissions) | ~408 | ~46 | **~89%** |
| **orders/migrations** | 208 | 208 | **0%** |
| **products/migrations** | 40 | 40 | **0%** |
| **shopping/migrations** | 9 | 9 | **0%** |
| **user/migrations** | 42 | 42 | **0%** |
| **Total Project Overall** | **2749** | **580** | **79%** |

*(Note: The 0% coverage on migrations is expected as they are not executed during test collection, driving the overall coverage percentage downwards. Excluding migrations, the functional code coverage natively is significantly higher (`>85%`)).*

## List of Tested Scenarios

The suite tests the following 79 documented scenarios across all project models and views:

### User Management & Authentication

- `test_registration_forces_user_role`
- `test_registration_success`
- `test_login_returns_tokens_and_user`
- `test_token_refresh_returns_envelope`
- `test_profile_retrieve_and_update` *(Currently failing)*
- `test_profile_update_ignores_read_only_fields_and_only_updates_authenticated_user` *(Currently failing)*
- `test_change_password`
- `test_change_password_requires_authentication`
- `test_change_password_rejects_invalid_old_password`
- `test_forgot_password_sends_email_for_existing_user`
- `test_forgot_password_returns_generic_success_for_unknown_email`
- `test_forgot_password_logs_and_returns_global_500_on_email_failure`
- `test_reset_password`
- `test_reset_password_rejects_invalid_uid`
- `test_reset_password_rejects_invalid_token`
- `test_reset_password_rejects_expired_token`
- `test_reset_password_rejects_mismatched_confirmation`
- `test_reset_password_enforces_password_validation`
- `test_logout_blacklists_refresh_token`
- `test_logout_logs_and_returns_global_500_when_blacklist_fails`
- `test_admin_can_list_and_soft_delete_users`
- `test_admin_user_list_supports_explicit_ordering`
- `test_admin_can_update_another_user`
- `test_non_admin_cannot_manage_users`
- `test_non_admin_cannot_update_another_user_via_admin_endpoint`
- `test_user_uses_uuid_and_unix_timestamps`

### Products & Categories

- `test_product_list_supports_filters_search_and_pagination`
- `test_product_detail_is_cached`
- `test_product_detail_logs_and_returns_global_500_when_cache_read_fails`
- `test_manager_can_create_product`
- `test_manager_can_partially_update_product_with_normalized_response`
- `test_manager_can_fully_update_product_with_normalized_response`
- `test_manager_can_view_stock_in_list_response`
- `test_manager_can_view_stock_in_detail_response`
- `test_regular_user_cannot_create_product`
- `test_create_with_zero_stock_forces_is_available_false`
- `test_create_with_zero_stock_defaults_is_available_false`
- `test_create_with_positive_stock_defaults_is_available_true`
- `test_create_with_positive_stock_preserves_manual_false`
- `test_patch_stock_to_zero_forces_is_available_false`
- `test_patch_non_stock_fields_keeps_manual_is_available_when_stock_positive`
- `test_admin_can_soft_delete_product`
- `test_category_crud_uses_envelope`
- `test_category_list_supports_explicit_ordering`
- `test_product_category_and_product_use_soft_delete_and_unix_timestamps`

### Shopping (Cart & Wishlist)

- `test_user_can_add_update_and_remove_cart_item`
- `test_cart_is_user_scoped`
- `test_cart_list_is_paginated_and_total_amount_covers_full_cart`
- `test_cart_list_supports_ordering_by_product_name_and_price`
- `test_cart_list_keeps_default_newest_first_without_ordering_param`
- `test_user_can_add_and_remove_wishlist_item`
- `test_duplicate_wishlist_add_is_idempotent`
- `test_empty_wishlist_returns_paginated_payload`
- `test_wishlist_list_is_paginated_and_user_scoped`
- `test_wishlist_list_supports_ordering_by_product_name_and_price`
- `test_wishlist_list_keeps_default_newest_first_without_ordering_param`

### Orders & Processing

- `test_user_can_create_order_and_stock_is_deducted`
- `test_user_sees_only_own_orders_and_list_excludes_status_display`
- `test_manager_can_view_all_orders`
- `test_order_list_searches_by_product_snapshot_name`
- `test_order_list_searches_by_product_category_snapshot_name`
- `test_order_list_searches_by_exact_order_id`
- `test_order_list_search_does_not_duplicate_order_when_multiple_items_match`
- `test_order_list_supports_ordering_by_total_amount`
- `test_order_list_supports_ordering_by_status`
- `test_order_detail_uses_snapshot_information_after_product_change`
- `test_order_detail_survives_product_soft_delete`
- `test_delivered_timeline_hidden_for_user_but_visible_for_manager`
- `test_manager_can_update_order_status`
- `test_manager_can_mark_order_delivered_and_send_email`
- `test_status_update_logs_and_returns_global_500_when_email_fails`
- `test_manager_cannot_cancel_pending_order_from_status_endpoint`
- `test_manager_cannot_cancel_confirmed_order_from_status_endpoint`
- `test_user_can_cancel_own_order_and_stock_is_refunded`
- `test_cancel_logs_and_returns_global_500_when_email_fails`
- `test_admin_can_soft_delete_order_and_items`
- `test_cancelled_status_is_rejected_from_status_endpoint`
- `test_order_and_order_item_use_unix_timestamp_soft_delete_and_snapshots`
- `test_order_create_serializer_raises_unexpected_persistence_errors`
