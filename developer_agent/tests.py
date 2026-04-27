from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase

from developer_agent.database import normalize_sqlalchemy_database_uri
from developer_agent.guards import SQLGuard, SQLGuardError
from developer_agent.tools import GuardedSQLQueryRunner, get_sanitized_table_info


class SQLGuardTests(SimpleTestCase):
    def setUp(self):
        self.guard = SQLGuard()

    def test_allows_read_from_allowed_table_with_non_sensitive_columns(self):
        result = self.guard.validate("SELECT id, role FROM user_user LIMIT 5")

        self.assertEqual(result.statement_type, "SELECT")
        self.assertFalse(result.is_mutating)

    def test_blocks_sensitive_columns(self):
        with self.assertRaisesRegex(SQLGuardError, "sensitive column"):
            self.guard.validate("SELECT id, password FROM user_user LIMIT 5")

    def test_blocks_select_star(self):
        with self.assertRaisesRegex(SQLGuardError, "SELECT \\*"):
            self.guard.validate("SELECT * FROM user_user LIMIT 5")

    def test_blocks_non_app_tables(self):
        with self.assertRaisesRegex(SQLGuardError, "blocked table"):
            self.guard.validate("SELECT id FROM django_session LIMIT 5")

    def test_blocks_multiple_statements(self):
        with self.assertRaisesRegex(SQLGuardError, "Only one SQL statement"):
            self.guard.validate("SELECT id FROM user_user; SELECT id FROM products_product;")

    def test_blocks_ddl(self):
        with self.assertRaisesRegex(SQLGuardError, "DROP statements"):
            self.guard.validate("DROP TABLE products_product")

    def test_marks_write_sql_as_mutating(self):
        result = self.guard.validate(
            "UPDATE products_product SET stock = 10 WHERE id = '00000000-0000-0000-0000-000000000000'"
        )

        self.assertEqual(result.statement_type, "UPDATE")
        self.assertTrue(result.is_mutating)

    def test_blocks_writes_to_sensitive_columns(self):
        with self.assertRaisesRegex(SQLGuardError, "sensitive column"):
            self.guard.validate(
                "UPDATE user_user SET email = 'hidden@example.com' WHERE id = '00000000-0000-0000-0000-000000000000'"
            )


class SQLRunnerTests(SimpleTestCase):
    def test_write_sql_requires_confirmation(self):
        runner = GuardedSQLQueryRunner(confirm=lambda sql: False)

        result = runner.run(
            "UPDATE products_product SET stock = 10 WHERE id = '00000000-0000-0000-0000-000000000000'"
        )

        self.assertEqual(result, "Mutation cancelled by developer.")


class DatabaseUriTests(SimpleTestCase):
    def test_postgres_database_url_is_converted_for_sqlalchemy_and_preserves_query(self):
        uri = normalize_sqlalchemy_database_uri(
            "postgresql://user:pass@example.com:5432/dbname?sslmode=require&channel_binding=require"
        )

        self.assertEqual(
            uri,
            "postgresql+psycopg2://user:pass@example.com:5432/dbname?sslmode=require&channel_binding=require",
        )


class SanitizedSchemaTests(TestCase):
    def test_schema_hides_sensitive_user_columns(self):
        table_info = get_sanitized_table_info("user_user")

        self.assertIn("role", table_info)
        self.assertNotIn("password", table_info)
        self.assertNotIn("email", table_info)
        self.assertNotIn("primary_phone_number", table_info)


class DBAgentCommandTests(SimpleTestCase):
    @patch.dict("os.environ", {"GOOGLE_API_KEY": ""}, clear=False)
    def test_missing_google_api_key_fails_cleanly(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": ""}, clear=False):
            with self.assertRaisesRegex(CommandError, "GOOGLE_API_KEY or GEMINI_API_KEY"):
                call_command("db_agent")

    @patch.dict("os.environ", {"GOOGLE_API_KEY": "test-key"}, clear=False)
    def test_one_shot_prompt_uses_agent_without_network(self):
        class FakeAgent:
            def stream(self, payload, stream_mode):
                self.payload = payload
                self.stream_mode = stream_mode
                yield {"messages": [FakeMessage("Query complete.")]}

        class FakeMessage:
            def __init__(self, content):
                self.content = content

        stdout = StringIO()
        with patch("developer_agent.agent.build_developer_sql_agent", return_value=FakeAgent()):
            call_command("db_agent", "show", "products", stdout=stdout)

        self.assertIn("Query complete.", stdout.getvalue())
