from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
import os, uuid
import pandas as pd
from typing import TypedDict, List, Dict
from models import embeddings
import certifi
from pinecone import Pinecone, Vector
from schemas import HTSData

pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))

client: MongoClient = MongoClient(os.getenv("MONGO_URI"), ssl=True, tlsCAFile=certifi.where())
# client: MongoClient = MongoClient(os.getenv("MONGO_URI"))
db: Database = client["hts-csv-data"]
collection: Collection = db["sections-all"]

index = pc.Index(name="hts-csv-data")

for i in range(1,23):
    collection_name = f"Section_{i:02d}"
    print(f"Processing {collection_name}")
    df = pd.read_csv(f"hts_gov_docs/Section{i:02d}/htsdata.csv")
    df.fillna("not_available", inplace=True)
    mongodb_data = []
    pinecone_data = []
    categories = []
    for _, row in df.iterrows():
        unique_id = str(uuid.uuid4())
        current_indent: int = int(row.get("Indent", "0"))
        current_desc = row["Description"].strip().rstrip(':')
        
        # Remove items from stack that are at same or deeper level
        while categories and int(categories[-1]["Indent"]) >= current_indent:
            categories.pop()
        
        # Add current item to stack
        categories.append({
            "Indent": current_indent, 
            "Description": current_desc,
            "HTS_Number": row.get("HTS_Number", "")
        })
        
        # Build full description from hierarchy
        full_description = " > ".join([c["Description"] for c in categories if c["Description"]])
        
        hts_data: HTSData = {
            "_id": unique_id,
            "HTS_Number": row["HTS Number"],
            "Indent": row["Indent"],
            "Description": row["Description"],
            "Unit_of_Quantity": row["Unit of Quantity"],
            "General_Rate_of_Duty": row["General Rate of Duty"],
            "Special_Rate_of_Duty": row["Special Rate of Duty"],
            "Column_2_Rate_of_Duty": row["Column 2 Rate of Duty"],
            "Quota_Quantity": row["Quota Quantity"],
            "Additional_Duties": row["Additional Duties"],
            "Enhanced_Description": full_description,
            "Section": collection_name
        }
        mongodb_data.append(hts_data)

        pinecone_data.append(
            Vector(
                id=unique_id,
                values=embeddings.embed_query(full_description),
                metadata={
                    "HTS_Number": row["HTS Number"],
                    "text": full_description
                }
            )
        )
    collection.insert_many(mongodb_data)
    index.upsert(
        namespace=collection_name,
        vectors=pinecone_data,
        batch_size=100,
        show_progress=True
    )