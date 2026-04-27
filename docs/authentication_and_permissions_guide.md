# Authentication & Permissions Guide

This guide outlines the authentication flow and the role-based permission matrix for the Product and Order Management system. It provides details on the JSON Web Token (JWT) authentication flow, role-based access control (RBAC), and how to attach tokens to API requests.

## 1. JWT Authentication Flow

The application uses **JSON Web Token (JWT)** for secure, stateless authentication using `djangorestframework-simplejwt`.

### How it Works
1. **Login/Obtain Token:** A user provides their credentials to the password login endpoint or signs in with Google and sends a validated authorization code to `/user/auth/google/`.
2. **Access & Refresh Tokens:** Upon successful authentication, the server responds with a pair of tokens:
   - **Access Token:** Short-lived token used to authenticate API requests. Default lifetime: **15 minutes**.
   - **Refresh Token:** Long-lived token used to obtain a new access token when it expires. Default lifetime: **7 days**.
3. **Usage:** The client includes the Access Token in the `Authorization` header of subsequent API requests.
4. **Token Refresh:** Once the Access Token expires, the client can send the Refresh Token to the refresh endpoint to obtain a new Access Token. 

### Google Sign-In

Google sign-in is an alternate way to obtain this API's JWT pair. The frontend owns the Google redirect flow and OAuth `state` validation. After that, it posts the Google authorization `code` and matching `redirect_uri` to `POST /user/auth/google/`.

The API exchanges the code with Google, verifies the returned ID token, requires a verified email address, links an existing active local user by email, or creates a new `user` role account with an unusable password. Google tokens are not stored; clients refresh only this API's JWTs through `/user/auth/token/refresh/`.

## 2. Role-Based Permission Matrix

Access to various resources is governed by a Role-Based Access Control (RBAC) system. Every user is assigned a specific role.

### Defined Roles (`user.models.Role`)
* **Admin (`admin`)**: Superuser full-access role. Can manage all users, products, orders, and system settings.
* **Manager (`manager`)**: High-level access role. Can manage products and orders but has restricted access to backend user administration.
* **User (`user`)**: Regular end-user role. Can browse products, manage their shopping cart, place orders, and manage their own profile.

### Built-in Permission Classes

The API enforces these roles through custom Django REST Framework permission classes:

| Permission Class | Allowed Access | Use Cases |
| :--- | :--- | :--- |
| `AllowAny` | Unauthenticated / Anyone | Public endpoints (e.g., login, registration, password reset). |
| `IsAuthenticated` | Any authenticated user | Base requirement for most API endpoints. |
| `IsAdmin` | **Admin** only | System-wide configurations, managing other users. |
| `IsManager` | **Manager** only | Specific managerial endpoints (rare, usually combined with Admin). |
| `IsAdminOrManager` | **Admin**, **Manager** | View all orders, update order statuses, internal management. |
| `IsUser` | **User** only | Customer-specific routes. |
| `IsAdminOrManagerOrOwner` | **Admin**, **Manager**, or **Resource Owner** | Accessing user profiles, order details (Users see their own, Managers/Admins see all). |
| `ProductWritePermission` | **Admin** (Delete), **Manager/Admin** (Create/Update), **Anyone** (Read) | Product catalog management (Read-only for regular users). |

### Component Access Breakdown

* **User Management:**
  * View/Update Own Profile: Authenticated User (Owner)
  * Manage Own Saved Addresses: Authenticated User (Owner)
  * View State/City/Pincode Dropdown Data: Authenticated User
  * View/Manage All Users: Admin (`IsAdmin`)
* **Product Catalog:**
  * View Products: Any Authenticated User (`SAFE_METHODS`)
  * Create/Update Products: Admin or Manager (`IsAdminOrManager`)
  * Delete Products: Admin only (`IsAdmin`)
* **Orders:**
  * Place an Order / View Own Orders: Authenticated User
  * Order placement requires valid phone and address contact data for checkout
  * First checkout may seed missing `primary_phone_number` and first saved address on the user profile
  * Update Order Status (`/status/`): Admin or Manager (`IsAdminOrManager`)
  * View All Orders: Admin or Manager
* **Shopping Cart:**
  * Manage Cart Items: Any Authenticated User (Owner)

## 3. Example Token Usage in Requests

To authenticate an API request, you must include your Access Token in the HTTP `Authorization` header. The token must be prefixed with `Bearer`.

### cURL Example

```bash
# Obtain token pair
curl -X POST http://localhost:8000/api/users/login/ \
     -H "Content-Type: application/json" \
     -d '{"email": "user@example.com", "password": "yourpassword"}'

# Response Example:
# {
#   "access": "eyJhbGciOiJIUzI1NiIsInR...",
#   "refresh": "eyJhbGciOiJIUzI1NiIsInR..."
# }

# Access a protected endpoint using the Access Token
curl -X GET http://localhost:8000/api/products/ \
     -H "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR..."
```

### Python Requests Example

```python
import requests

# Set the authentication URL and your credentials
login_url = "http://localhost:8000/api/users/login/"
credentials = {
    "email": "user@example.com",
    "password": "yourpassword"
}

# 1. Obtain the tokens
response = requests.post(login_url, json=credentials)
tokens = response.json()
access_token = tokens.get("access")

# 2. Use the Access Token in the headers
headers = {
    "Authorization": f"Bearer {access_token}"
}

# 3. Make an authenticated request
products_url = "http://localhost:8000/api/products/"
auth_response = requests.get(products_url, headers=headers)

if auth_response.status_code == 200:
    print("Successfully fetched products!")
    print(auth_response.json())
else:
    print(f"Failed to fetch products: {auth_response.status_code}")
```
