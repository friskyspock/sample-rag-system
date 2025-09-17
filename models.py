from langchain_openai import AzureChatOpenAI, AzureOpenAIEmbeddings, ChatOpenAI
from dotenv import load_dotenv
import os
load_dotenv()

from langchain_core.rate_limiters import InMemoryRateLimiter

rate_limiter = InMemoryRateLimiter(
    requests_per_second=0.5,  # <-- Super slow! We can only make a request once every 10 seconds!!
    check_every_n_seconds=0.1,  # Wake up every 100 ms to check whether allowed to make a request,
    max_bucket_size=10,  # Controls the maximum burst size.
)

llm = ChatOpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
)

# llm = AzureChatOpenAI(
#     azure_deployment="gpt-4o",
#     api_version="2024-12-01-preview",
#     azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
#     api_key=os.getenv("AZURE_OPENAI_API_KEY")
# )

embeddings = AzureOpenAIEmbeddings(
    azure_deployment="text-embedding-ada-002",
    api_version="2024-12-01-preview",
    azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"),
    api_key=os.getenv("AZURE_OPENAI_API_KEY")
)

if __name__ == "__main__":
    response = llm.invoke("Hello world!")
    print(response.content)
