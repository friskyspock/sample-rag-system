from fastapi import FastAPI, WebSocket, WebSocketDisconnect
import uuid
from langchain.schema import AIMessage
from langgraph_agent import agent
from pretty_print import pretty_print_messages
from pydantic import BaseModel
import uvicorn
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.database import Database
import certifi
import os
from prometheus_client import make_asgi_app, generate_latest
from monitoring import (
    monitor_request, 
    ACTIVE_CONNECTIONS, 
    MESSAGE_TOKENS,
    ERROR_COUNT
)
import tiktoken

app = FastAPI()

metrics_app = make_asgi_app()
app.mount("/metrics", metrics_app)

def estimate_tokens(text: str) -> int:
    """Estimate token count using tiktoken"""
    try:
        encoding = tiktoken.encoding_for_model("gpt-4")
        return len(encoding.encode(text))
    except:
        return len(text) // 4

client: MongoClient = MongoClient(os.getenv("MONGO_URI"), ssl=True, tlsCAFile=certifi.where())
db: Database = client["hts-csv-data"]
collection: Collection = db["sections-all"]

class GetInfoRequest(BaseModel):
    hts_number: str

@app.post("/v1/get_info")
@monitor_request("get_info")
async def get_info(inputs: GetInfoRequest):
    HTS_Number = f"{inputs.hts_number[:4]}.{inputs.hts_number[4:6]}.{inputs.hts_number[6:8]}.{inputs.hts_number[8:10]}"
    print(HTS_Number)
    results = collection.find_one({"HTS_Number": HTS_Number})
    return results
    
@app.websocket(path="/v1/ws")
@monitor_request("websocket_connection")
async def audioCallWithAgent(websocket: WebSocket):
    await websocket.accept()
    session_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": "1"}}
    print(f"Client connected. Session ID: {session_id}")
    
    # Increment active connections
    ACTIVE_CONNECTIONS.inc()
    
    message_history = []
    try:
        while True:
            user_input = await websocket.receive_text()
            
            # Count input tokens
            input_tokens = estimate_tokens(user_input)
            MESSAGE_TOKENS.labels(type='input').inc(input_tokens)
            
            # Create context window by maintaining message history
            message_history.append({"role": "user", "content": user_input})
            
            # Use the full message history instead of just the latest message
            async for chunk in agent.astream({"messages": message_history}):
                pretty_print_messages(chunk, last_message=False)
                if (ai_chunk := chunk.get('agent')):
                    if (ai_msg := ai_chunk['messages'][-1]) and isinstance(ai_msg, AIMessage):
                        await websocket.send_text(ai_msg.content)
                        
                        # Count output tokens
                        output_tokens = estimate_tokens(ai_msg.content)
                        MESSAGE_TOKENS.labels(type='output').inc(output_tokens)
                        
                        # Add AI response to message history
                        message_history.append({"role": "assistant", "content": ai_msg.content})

    except WebSocketDisconnect:
        print(f"Client disconnected. Session ID: {session_id}")

    except Exception as e:
        print(f"Connection error: {str(e)}")
        ERROR_COUNT.labels(error_type='websocket_error').inc()
        import traceback
        traceback.print_exc()
    
    finally:
        # Decrement active connections
        ACTIVE_CONNECTIONS.dec()

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

@app.get("/custom-metrics")
async def custom_metrics():
    """Return metrics in a human-readable format"""
    return generate_latest().decode('utf-8')

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=7007)
