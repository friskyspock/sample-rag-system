from pinecone import Pinecone
from langchain_pinecone import PineconeVectorStore
from models import embeddings
import os
from pinecone import ServerlessSpec
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
import certifi

client: MongoClient = MongoClient(os.getenv("MONGO_URI"), ssl=True, tlsCAFile=certifi.where())
db: Database = client["hts-csv-data"]
collection: Collection = db["sections-all"]

pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))

index_name = "hts-csv-data-alt"

if not pc.has_index(index_name):
    pc.create_index(
        name=index_name,
        dimension=1536,
        metric="cosine",
        spec=ServerlessSpec(cloud="aws", region="us-east-1"),
    )

index = pc.Index(index_name)

results = collection.find({})

docs = []
for r in results:
    docs.append()

vector_store = PineconeVectorStore(index=index, embedding=embeddings)