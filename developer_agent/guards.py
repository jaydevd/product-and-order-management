from dataclasses import dataclass

import sqlglot
from sqlglot import exp

from developer_agent.constants import (
    ALLOWED_TABLES,
    BLOCKED_STATEMENT_TYPES,
    MUTATING_STATEMENT_TYPES,
    SENSITIVE_COLUMNS,
    UNSAFE_FUNCTIONS,
)


class SQLGuardError(ValueError):
    pass


@dataclass(frozen=True)
class SQLGuardResult:
    sql: str
    statement_type: str
    is_mutating: bool


class SQLGuard:
    def __init__(self, allowed_tables=None, sensitive_columns=None):
        self.allowed_tables = set(allowed_tables or ALLOWED_TABLES)
        self.sensitive_columns = sensitive_columns or SENSITIVE_COLUMNS

    def validate(self, sql: str) -> SQLGuardResult:
        statements = sqlglot.parse(sql, read="postgres")
        statements = [statement for statement in statements if statement is not None]
        if len(statements) != 1:
            raise SQLGuardError("Only one SQL statement is allowed.")

        statement = statements[0]
        statement_type = statement.key.upper()
        if statement_type in BLOCKED_STATEMENT_TYPES:
            raise SQLGuardError(f"{statement_type} statements are not allowed.")

        self._validate_tables(statement)
        self._validate_functions(statement)
        self._validate_stars(statement)
        self._validate_sensitive_columns(statement)

        return SQLGuardResult(
            sql=sql,
            statement_type=statement_type,
            is_mutating=statement_type in MUTATING_STATEMENT_TYPES,
        )

    def _validate_tables(self, statement):
        referenced_tables = {
            table.name
            for table in statement.find_all(exp.Table)
            if table.name
        }
        blocked_tables = referenced_tables - self.allowed_tables
        if blocked_tables:
            blocked = ", ".join(sorted(blocked_tables))
            raise SQLGuardError(f"SQL references blocked table(s): {blocked}.")

    def _validate_functions(self, statement):
        for function in statement.find_all(exp.Func):
            function_name = function.sql_name().lower()
            if function_name in UNSAFE_FUNCTIONS:
                raise SQLGuardError(f"Unsafe SQL function is not allowed: {function_name}.")

    def _validate_sensitive_columns(self, statement):
        table_aliases = self._table_aliases(statement)
        for column in statement.find_all(exp.Column):
            column_name = column.name
            table_name = self._resolve_column_table(column, table_aliases)
            if table_name:
                if column_name in self.sensitive_columns.get(table_name, set()):
                    raise SQLGuardError(
                        f"SQL references sensitive column: {table_name}.{column_name}."
                    )
                continue

            matching_tables = [
                table
                for table, columns in self.sensitive_columns.items()
                if column_name in columns
            ]
            if matching_tables:
                tables = ", ".join(sorted(matching_tables))
                raise SQLGuardError(
                    f"SQL references sensitive column '{column_name}' from {tables}."
                )

    def _validate_stars(self, statement):
        for star in statement.find_all(exp.Star):
            raise SQLGuardError("SELECT * is not allowed. Use explicit non-sensitive columns.")

    def _table_aliases(self, statement):
        aliases = {}
        for table in statement.find_all(exp.Table):
            table_name = table.name
            if not table_name:
                continue
            aliases[table_name] = table_name
            alias = table.alias
            if alias:
                aliases[alias] = table_name
        return aliases

    def _resolve_column_table(self, column, table_aliases):
        table = column.table
        if not table:
            return None
        return table_aliases.get(table, table)
