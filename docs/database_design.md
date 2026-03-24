# Database Design Documentation

This document provides a comprehensive overview of the database design for the Product and Order Management system. It includes the Entity-Relationship Diagram (ERD), a detailed breakdown of model relationships, and a list of all database migrations.

## 1. Database Schema (ERD)

The following diagram illustrates the database schema and the relationships between different models:

```mermaid
erDiagram
    User ||--o{ Order : "places"
    User ||--o{ CartItem : "adds to"
    User ||--o{ WishlistItem : "adds to"
    User {
        uuid id PK
        string email
        string first_name
        string last_name
        string role
        boolean is_active
        boolean is_staff
        boolean is_deleted
        bigint created_at
        bigint updated_at
    }

    ProductCategory ||--o{ Product : "contains"
    ProductCategory {
        uuid id PK
        string name
        string description
        boolean is_deleted
        bigint created_at
        bigint updated_at
    }

    Product ||--o{ OrderItem : "ordered in"
    Product ||--o{ CartItem : "in cart"
    Product ||--o{ WishlistItem : "in wishlist"
    Product {
        uuid id PK
        string name
        string description
        decimal price
        int stock
        boolean is_available
        uuid category_id FK
        boolean is_deleted
        bigint created_at
        bigint updated_at
    }

    Order ||--o{ OrderItem : "contains"
    Order {
        uuid id PK
        string status
        decimal total_amount
        json status_timeline
        uuid user_id FK
        boolean is_deleted
        bigint created_at
        bigint updated_at
    }

    OrderItem {
        uuid id PK
        int quantity
        decimal price
        string product_name
        string product_description
        decimal product_unit_price
        uuid product_category_id
        string product_category_name
        uuid order_id FK
        uuid product_id FK "nullable"
        boolean is_deleted
        bigint created_at
        bigint updated_at
    }

    CartItem {
        bigint id PK
        int quantity
        uuid user_id FK
        uuid product_id FK
        boolean is_deleted
        bigint created_at
        bigint updated_at
    }

    WishlistItem {
        bigint id PK
        uuid user_id FK
        uuid product_id FK
        boolean is_deleted
        bigint created_at
        bigint updated_at
    }
```

## 2. Model Relationships

### User Connections
- **User ↔ Order (One-to-Many)**: A `User` can place multiple `Order`s. Handled via `ForeignKey` (`on_delete=PROTECT`).
- **User ↔ CartItem (One-to-Many)**: A `User` can have multiple `CartItem`s. Handled via `ForeignKey` (`on_delete=CASCADE`).
- **User ↔ WishlistItem (One-to-Many)**: A `User` can have multiple `WishlistItem`s. Handled via `ForeignKey` (`on_delete=CASCADE`).

### Product Connections
- **ProductCategory ↔ Product (One-to-Many)**: A `ProductCategory` can contain multiple `Product`s. A `Product` belongs to one category. Handled via `ForeignKey` (`on_delete=PROTECT`).
- **Product ↔ CartItem (One-to-Many)**: A `Product` can be added to multiple `CartItem`s by different users. Handled via `ForeignKey` (`on_delete=CASCADE`).
- **Product ↔ WishlistItem (One-to-Many)**: A `Product` can be added to multiple `WishlistItem`s by different users. Handled via `ForeignKey` (`on_delete=CASCADE`).
- **Product ↔ OrderItem (One-to-Many)**: A `Product` can exist in multiple `OrderItem`s across different orders. Handled via `ForeignKey` (`on_delete=SET_NULL`). Note: `OrderItem` stores snapshot data (`product_name`, `product_unit_price`, etc.) to maintain historical integrity even if the product is deleted or updated.

### Order Connections
- **Order ↔ OrderItem (One-to-Many)**: An `Order` contains multiple `OrderItem`s. Handled via `ForeignKey` (`on_delete=CASCADE`).

*Note: All core models inherit from `TimeStampedSoftDeleteModel`, which equips them with `created_at`, `updated_at`, and `is_deleted` attributes for auditing and soft-deletion.*

## 3. Database Migration Files

Below is the exhaustive list of all database migrations by application:

### App: `user`
- `0001_initial.py`
- `0002_alter_user_access_token_alter_user_refresh_token.py`
- `0003_remove_user_access_token_remove_user_refresh_token_and_more.py`
- `0004_user_role.py`
- `0005_convert_timestamps_to_unix.py`
- `0006_alter_user_created_at_alter_user_updated_at.py`

### App: `products`
- `0001_initial.py`
- `0002_convert_timestamps_to_unix.py`
- `0003_alter_product_created_at_alter_product_updated_at_and_more.py`
- `0004_alter_product_price.py`

### App: `orders`
- `0001_initial.py`
- `0002_convert_timestamps_to_unix.py`
- `0003_orderitem_soft_delete_fields.py`
- `0004_alter_order_created_at_alter_order_updated_at_and_more.py`
- `0005_alter_order_total_price_alter_orderitem_price.py`
- `0006_refactor_order_items_to_json.py`
- `0007_restore_orderitem_table.py`
- `0008_remove_legacy_order_items_column.py`

### App: `shopping`
- `0001_initial.py`

### App: `common`
*Note: The `common` app contains abstract base models like `TimeStampedSoftDeleteModel` and does not generate its own database migrations.*
