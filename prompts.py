from langchain_core.prompts import ChatPromptTemplate

MONGODB_QUERY_PROMPT_TEMPLATE = ChatPromptTemplate.from_messages([
    (
        "system", 
        "Given a query, you must write a MongoDB query to search for the query in the collection. "
        "The collection contains following fiels: {collection_keys}\n"
        "Give your answer in JSON format as below:\n{format_instructions}"
    ),
    (
        "user",
        "{query}"
    )
])