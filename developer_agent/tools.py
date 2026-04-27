from django.db import connection, transaction
from langchain_core.tools import Tool
from langchain_community.agent_toolkits import SQLDatabaseToolkit
from langchain_community.utilities import SQLDatabase

from developer_agent.constants import ALLOWED_TABLES, SENSITIVE_COLUMNS
from developer_agent.guards import SQLGuard, SQLGuardError


class GuardedSQLQueryRunner:
    def __init__(self, guard=None, confirm=None):
        self.guard = guard or SQLGuard()
        self.confirm = confirm or self._default_confirm

    def run(self, sql: str):
        try:
            result = self.guard.validate(sql)
        except SQLGuardError as exc:
            return f"Blocked SQL: {exc}"

        if result.is_mutating and not self.confirm(result.sql):
            return "Mutation cancelled by developer."

        try:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(result.sql)
                    if cursor.description:
                        columns = [column[0] for column in cursor.description]
                        rows = cursor.fetchall()
                        return {
                            "columns": columns,
                            "rows": rows,
                        }
                    return f"SQL executed successfully. Rows affected: {cursor.rowcount}."
        except Exception as exc:
            return f"SQL execution failed: {exc}"

    def _default_confirm(self, sql: str) -> bool:
        print("\nThe agent wants to execute a mutating SQL statement:\n")
        print(sql)
        response = input("\nType EXECUTE to run this SQL, or anything else to cancel: ")
        return response.strip() == "EXECUTE"


def build_sql_database(database_uri: str) -> SQLDatabase:
    return SQLDatabase.from_uri(
        database_uri,
        include_tables=sorted(ALLOWED_TABLES),
        sample_rows_in_table_info=0,
    )


def build_guarded_sql_tools(db: SQLDatabase, llm, query_runner=None):
    toolkit = SQLDatabaseToolkit(db=db, llm=llm)
    tools = []
    runner = query_runner or GuardedSQLQueryRunner()

    for tool in toolkit.get_tools():
        if tool.name == "sql_db_query":
            tools.append(
                Tool.from_function(
                    name=tool.name,
                    description=(
                        tool.description
                        + " This project wraps execution with table, column, and write-confirmation guards."
                    ),
                    func=runner.run,
                )
            )
        elif tool.name == "sql_db_schema":
            tools.append(
                Tool.from_function(
                    name=tool.name,
                    description=(
                        "Input is a comma-separated list of allowed application tables. "
                        "Output is sanitized schema information with sensitive columns removed."
                    ),
                    func=get_sanitized_table_info,
                )
            )
        else:
            tools.append(tool)

    return tools


def get_sanitized_table_info(table_names: str) -> str:
    requested_tables = [
        table.strip()
        for table in table_names.split(",")
        if table.strip()
    ]
    blocked_tables = sorted(set(requested_tables) - ALLOWED_TABLES)
    if blocked_tables:
        return f"Blocked table(s): {', '.join(blocked_tables)}."

    table_info = []
    with connection.cursor() as cursor:
        existing_tables = set(connection.introspection.table_names(cursor))
        for table in requested_tables:
            if table not in existing_tables:
                table_info.append(f"Table {table} does not exist.")
                continue

            description = connection.introspection.get_table_description(cursor, table)
            hidden_columns = SENSITIVE_COLUMNS.get(table, set())
            columns = [
                column.name
                for column in description
                if column.name not in hidden_columns
            ]
            table_info.append(f"Table {table} columns: {', '.join(columns)}")

    return "\n".join(table_info)
