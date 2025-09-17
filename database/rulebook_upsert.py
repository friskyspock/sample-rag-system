from pinecone import Pinecone
from langchain_pinecone import PineconeVectorStore
from models import embeddings
import os, uuid
from pinecone import ServerlessSpec, Vector
from langchain_community.document_loaders import PyPDFLoader
from pypdf import PdfReader

pc = Pinecone(api_key=os.getenv("PINECONE_API_KEY"))

index_name = "general-notes"
index = pc.Index(index_name)
# if not pc.has_index(index_name):
#     pc.create_index(
#         name=index_name,
#         dimension=1536,
#         metric="cosine",
#         spec=ServerlessSpec(cloud="aws", region="us-east-1"),
#     )

# index = pc.Index(index_name)

# vector_store = PineconeVectorStore(index=index, embedding=embeddings)

file_path = "hts_gov_docs/GeneralNotes/General Notes.pdf"
reader = PdfReader(file_path)
docs = []
for i, page in enumerate(reader.pages):
    text = page.extract_text()
    docs.append(Vector(
        id=str(uuid.uuid4()),
        values=embeddings.embed_query(text),
        metadata={
            "text": text,
            "page": i
        }
    ))

index.upsert(
    vectors=docs,
    batch_size=100,
    show_progress=True
)
# loader = PyPDFLoader(file_path)
# docs = loader.load()
# print(len(docs))
# vector_store.add_documents(docs, batch_size=10, show_progress=True)