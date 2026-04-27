ALLOWED_TABLES = {
    "user_user",
    "user_statemaster",
    "user_citymaster",
    "user_pincodemaster",
    "user_useraddress",
    "products_productcategory",
    "products_product",
    "orders_order",
    "orders_orderitem",
    "shopping_cartitem",
    "shopping_wishlistitem",
}

SENSITIVE_COLUMNS = {
    "user_user": {
        "password",
        "last_login",
        "email",
        "first_name",
        "last_name",
        "primary_phone_number",
        "alternate_phone_number",
    },
    "user_useraddress": {
        "recipient_name",
        "block_number",
        "house_name",
        "street_area",
        "landmark",
    },
    "orders_order": {
        "contact_phone_number",
        "delivery_address",
    },
}

BLOCKED_STATEMENT_TYPES = {
    "ALTER",
    "ATTACH",
    "CREATE",
    "DROP",
    "GRANT",
    "REINDEX",
    "REVOKE",
    "TRUNCATE",
    "VACUUM",
}

MUTATING_STATEMENT_TYPES = {
    "DELETE",
    "INSERT",
    "MERGE",
    "UPDATE",
    "UPSERT",
}

UNSAFE_FUNCTIONS = {
    "pg_read_file",
    "pg_ls_dir",
    "pg_stat_file",
    "pg_reload_conf",
    "pg_sleep",
    "lo_export",
    "copy",
}

SYSTEM_PROMPT = """
You are a developer-only SQL database assistant for this Django project.
Use only the SQL tools provided to inspect or manage the database.
Only use allowed application tables; never access Django auth, session, admin, migration, or token tables.
Do not request, expose, select, infer, or modify sensitive identity/auth/contact/address columns.
Always use sql_db_query_checker before sql_db_query.
Prefer narrow SELECT statements with explicit columns and LIMIT clauses.
For any insert, update, delete, or other data mutation, generate the exact SQL and let the command request developer confirmation before execution.
If a request requires blocked tables, blocked columns, schema changes, or unsafe SQL, explain that it cannot be done through this agent.
""".strip()
