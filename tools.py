from langchain_core.tools import StructuredTool
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import PydanticOutputParser
from prompts import MONGODB_QUERY_PROMPT_TEMPLATE
import requests
from models import embeddings
from pinecone import Pinecone
from langchain_pinecone import PineconeVectorStore
import os,json
from pydantic import BaseModel, Field
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
import certifi
from models import llm
from schemas import HTSData
from monitoring import monitor_tool

pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))

client: MongoClient = MongoClient(os.getenv("MONGO_URI"), ssl=True, tlsCAFile=certifi.where())
# client: MongoClient = MongoClient(os.getenv("MONGO_URI"))
db: Database = client["hts-csv-data"]
collection: Collection = db["sections-all"]

class SearchMongoDBRequest(BaseModel):
    query: str = Field(description="Natural language query to search for in the database")

class SearchMongoDBResponse(BaseModel):
    query: str = Field(description="The MongoDB query to search for the query in the collection")

mongodb_parser = PydanticOutputParser(pydantic_object=SearchMongoDBResponse)
mongodb_prompt = MONGODB_QUERY_PROMPT_TEMPLATE.partial(collection_keys=HTSData.__annotations__.keys(),format_instructions=mongodb_parser.get_format_instructions())
mongodb_runner = mongodb_prompt | llm | mongodb_parser

@monitor_tool("search_mongo_db")
def search_mongo_db(query: str):
    mongo_query = mongodb_runner.invoke({"query": query})
    print("Query figured out by LLM: ",mongo_query.query)
    results = collection.find(eval(mongo_query.query))
    return [r for r in results.limit(5)]

search_mongo_db_tool = StructuredTool.from_function(
    func=search_mongo_db,
    name="search_mongo_db",
    args_schema=SearchMongoDBRequest,
    description="Creates a MongoDB query from a natural language query. And executes the query."
)

class FindGeneralTariffRulesRequest(BaseModel):
    query: str = Field(description="The query to search in the general tariff rulebook.")

@monitor_tool("find_general_tariff_rules")
def find_general_tariff_rules(query: str):
    index = pc.Index(name="general-notes")
    vector_store = PineconeVectorStore(index=index, embedding=embeddings)
    results = vector_store.similarity_search(
        query,
        k=2
    )
    return results

find_general_tariff_rules_tool = StructuredTool.from_function(
    func=find_general_tariff_rules,
    name="find_general_tariff_rules",
    args_schema=FindGeneralTariffRulesRequest,
    description="Finds the general tariff rules from a query."
)

# class LookupHTSNumberRequest(BaseModel):
#     hts_number: str = Field(description="The HTS number to lookup")

# def lookup_hts_number(hts_number: str):
#     record = collection.find_one({"HTS_Number": hts_number})
#     if record:
#         print(record["Indent"])
#         description = ""
#         record_ = collection.find_one({"HTS_Number": ".".join(hts_number.split(".")[:3])})
#         if record_ and record_["Description"] != "Other":
#             description += record_["Description"] + "\n"
#         record__ = collection.find_one({"HTS_Number": ".".join(hts_number.split(".")[:2])})
#         if record__ and record__["Description"] != "Other":
#             description += record__["Description"] + "\n"
#         record___ = collection.find_one({"HTS_Number": ".".join(hts_number.split(".")[:1])})
#         if record___ and record___["Description"] != "Other":
#             description += record___["Description"] + "\n"

#         description += record["Description"]
#         return {
#             "Description": description, 
#             "Unit_of_Quantity": record["Unit_of_Quantity"], 
#             "General_Rate_of_Duty": record["General_Rate_of_Duty"], 
#             "Special_Rate_of_Duty": record["Special_Rate_of_Duty"], 
#             "Column_2_Rate_of_Duty": record["Column_2_Rate_of_Duty"], 
#             "Quota_Quantity": record["Quota_Quantity"], 
#             "Additional_Duties": record["Additional_Duties"]
#         }
#     else:
#         return {
#             "Error": "No HTS number match found."
#         }

# lookup_hts_number_tool = StructuredTool.from_function(
#     func=lookup_hts_number,
#     name="lookup_hts_number",
#     args_schema=LookupHTSNumberRequest,
#     description="Lookup HTS number in the database."
# )

class GetHTSNumberRequest(BaseModel):
    description: str = Field(description="The description of the product")

def get_hts_number(description: str):
    index = pc.Index(name="hts-csv-data")
    vector_store = PineconeVectorStore(index=index, embedding=embeddings)
    results = vector_store.similarity_search(
        description,
        k=2
    )
    print(results)
    # print("calling get_hts_number")
    # query_response = index.query(
    #     namespace="section_01",
    #     vector=embeddings.embed_query(description),
    #     top_k=5,
    #     include_metadata=True
    # )
    # print(query_response)

if __name__ == "__main__":
    results = get_hts_number("What is the duty rate for a power supply unit?")
    print(results)