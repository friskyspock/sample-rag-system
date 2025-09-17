# langgraph_agent.py
# from langchain.agents import create_react_agent, AgentExecutor
from langgraph.prebuilt import create_react_agent
from langgraph.graph import StateGraph, END, START, MessagesState
from langsmith import Client
from models import llm, embeddings
import os
from pinecone import Pinecone
from tools import search_mongo_db_tool, find_general_tariff_rules_tool
from pretty_print import pretty_print_messages

pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))
client = Client(api_key=os.getenv("LANGSMITH_API_KEY"))

prompt = client.pull_prompt("hwchase17/react", include_model=True)

agent = create_react_agent(
    model=llm, 
    tools=[search_mongo_db_tool, find_general_tariff_rules_tool],
    prompt="You are an expert in U.S. international trade. You have provided access to a database of Harmonized Tariff Schedule of the United States (HTS) data. You can use this data to answer questions about HTS numbers and their corresponding products. You can also use the general tariff rules to answer questions about tariff rules.",
    debug=True
)

workflow = StateGraph(MessagesState)
workflow.add_node("agent", agent)
workflow.add_edge(START, "agent")
workflow.add_edge("agent", END)
agent = workflow.compile()


if __name__ == "__main__":
    # response = agent.invoke({"messages": [{"role": "user", "content": "What are the general tariff rules for importing a live animal into the United States?"}]})
    response = agent.invoke({"messages": [{"role": "user", "content": "What is a HTS Number for iron?"}]})
    # response = agent.invoke({"messages": [{"role": "user", "content": "What is the duty rate for HTS Number 0204.22.20.10?"}]})
    print(response['messages'][-1].content)