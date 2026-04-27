from langchain.agents import create_agent
from langchain_google_genai import ChatGoogleGenerativeAI

from developer_agent.constants import SYSTEM_PROMPT
from developer_agent.database import get_sqlalchemy_database_uri
from developer_agent.tools import build_guarded_sql_tools, build_sql_database


MODEL_NAME = "gemini-3.1-flash-lite-preview"


def build_developer_sql_agent():
    llm = ChatGoogleGenerativeAI(model=MODEL_NAME, temperature=0)
    db = build_sql_database(get_sqlalchemy_database_uri())
    tools = build_guarded_sql_tools(db, llm)
    return create_agent(llm, tools, system_prompt=SYSTEM_PROMPT)
