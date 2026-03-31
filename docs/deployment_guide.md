# Deployment Guide

This guide details the necessary steps and configurations to deploy the Product and Order Management System to a production environment. It covers the production checklist, environment setup, Gunicorn and Nginx configurations, and the database migration strategy.

## 1. Production Configuration Checklist

Before deploying to production, ensure the following environment variables are properly configured in your `.env` file or hosting platform secrets management:

### Application Settings
- [ ] `ENVIRONMENT=production`: Ensure this is set to enforce production-level configurations.
- [ ] `DEBUG=False`: **Critical.** Never run with `DEBUG=True` in production.
- [ ] `SECRET_KEY`: Set to a strong, unpredictable cryptographic key.
- [ ] `ALLOWED_HOSTS`: A comma-separated list of domain names your application will serve (e.g., `api.example.com,example.com`).
- [ ] `CSRF_TRUSTED_ORIGINS`: Comma-separated list of trusted origins for CSRF protection (e.g., `https://api.example.com`).
- [ ] `CORS_ALLOWED_ORIGINS`: Domains allowed to make cross-origin requests to your API (e.g., `https://frontend.example.com`).

### Security Settings (Defaults to True in production)
- [ ] `SECURE_SSL_REDIRECT=True`: Forces all connections to HTTPS.
- [ ] `SESSION_COOKIE_SECURE=True`: Ensures session cookies are only sent over HTTPS.
- [ ] `CSRF_COOKIE_SECURE=True`: Ensures CSRF cookies are only sent over HTTPS.

### Database & Cache
- [ ] `DATABASE_URL`: Ensure your production database connection string is properly configured (e.g., pointing to your Neon PostgreSQL instance).
- [ ] `REDIS_URL`: Connection string for your Redis cache and message broker (e.g., `redis://redis_host:6379/1`).

### Razorpay
- [ ] `RAZORPAY_KEY_ID`: Live key id for production.
- [ ] `RAZORPAY_KEY_SECRET`: Live key secret for production.
- [ ] `RAZORPAY_WEBHOOK_SECRET`: Secret used to validate Razorpay webhooks.
- [ ] `RAZORPAY_CURRENCY=INR` unless you intentionally support a different currency.
- [ ] Development and staging should use Razorpay test credentials.

### Email/SMTP Settings
- [ ] `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`: Ensure these are configured properly to allow the system to send emails (e.g., for password resets).

---

## 2. Environment Setup Instructions

The application is containerized using Docker, simplifying the environment setup process.

### Prerequisites
- Docker and Docker Compose installed on your host machine.
- A remote PostgreSQL database (like Neon) or local database configured.
- A Redis instance for caching.

### Steps to Setup:
1. **Clone the Repository:**
   ```bash
   git clone <repository_url>
   cd product-and-order-management
   ```

2. **Configure Environment Variables:**
   Copy the example environment file and update it with your production values.
   ```bash
   cp .env.example .env
   # Edit .env and securely inject your production secrets
   ```

3. **Build the Docker Containers:**
   The `Dockerfile` handles installing all Python dependencies and preparing the app.
   ```bash
   docker-compose build
   ```

4. **Collect Static Files:**
   Before exposing the app to users, static files must be collected to proper directories for Nginx to serve.
   ```bash
   docker-compose run --rm web python manage.py collectstatic --noinput
   ```

5. **Start the Services:**
   Run the containers in detached mode.
   ```bash
   docker-compose up -d
   ```

---

## 3. Gunicorn and Nginx Configuration Examples

The project is structured to use Gunicorn as the WSGI application server behind Nginx, which acts as a reverse proxy and serves static content.

### Gunicorn Configuration
Gunicorn is configured directly in the `Dockerfile` with the following executable command. It binds to all network interfaces on port 8000 and uses 3 worker processes (adjust depending on the CPU cores of your server).

```dockerfile
# From Dockerfile
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3"]
```

### Nginx Configuration
Nginx handles incoming requests on port 80. It attempts to serve static files from `/app/static/` and forwards dynamic requests to the Gunicorn server (`http://web:8000`).

```nginx
# nginx.conf
server {
    listen 80;
    
    # Optional: configure server_name
    # server_name api.example.com;

    location /static/ {
        alias /app/static/;
    }

    location / {
        proxy_pass http://web:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_addrs;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

---

## 4. Database Migration Strategy

Deployments to production often include schema alterations that must be applied seamlessly without compromising data integrity.

### General Strategy
1. **Automated Migrations:** Database migrations should be applied as part of your CI/CD pipeline or directly via a post-deployment command before routing new traffic to the updated application version.
2. **Apply Migrations Setup:**
   Run the following command inside your application directory or CI/CD script:
   ```bash
   docker-compose run --rm web python manage.py migrate
   ```

### Working with Neon PostgreSQL
If you are using Neon PostgreSQL, you must account for schema selection constraints. The `config/settings/base.py` file dynamically injects the search path to prevent `ProgrammingError: no schema has been selected to create in` errors during migrations:

```python
if DATABASES["default"].get("ENGINE") in ["django.db.backends.postgresql", "django.db.backends.postgis"]:
    DATABASES["default"].setdefault("OPTIONS", {})
    DATABASES["default"]["OPTIONS"]["options"] = "-c search_path=public"
```
Ensure that if you swap connection URL parsers, this configuration is maintained prior to running migrations.

### Zero-Downtime Migration Tips
- **Additive Changes First:** Separate schema additions (e.g., adding a new column) from active code deployment. Run migrations to add tables/columns first, then deploy the code that uses them.
- **Destructive Changes Later:** Dropping columns or tables should occur in a separate deployment *after* the codebase no longer references those schema structures.
- **Backups:** Always guarantee a database snapshot or backup exists prior to running `migrate` on production.
