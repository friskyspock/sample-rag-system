import asyncio
import json
from typing import Any, Dict, List, Optional
from mcp.server import Server
from mcp.server.models import InitializationOptions
from mcp.types import (
    Resource,
    Tool,
    TextContent,
    ImageContent,
    EmbeddedResource,
    ListResourcesResult,
    ListToolsResult,
    CallToolResult,
    ReadResourceResult,
    ListPromptsResult,
    GetPromptResult,
    PromptMessage,
    PromptArgument,
)

# Import your existing tools and functions
from tools import search_mongo_db, find_general_tariff_rules
from main import collection
import os
from pymongo import MongoClient
import certifi

class HTSMCPServer:
    def __init__(self):
        self.server = Server("hts-agent")
        self._setup_handlers()
        
        # Initialize MongoDB connection
        self.client = MongoClient(
            os.getenv("MONGO_URI"), 
            ssl=True, 
            tlsCAFile=certifi.where()
        )
        self.db = self.client["hts-csv-data"]
        self.collection = self.db["sections-all"]
        
    def _setup_handlers(self):
        # Register handlers
        self.server.list_resources = self.list_resources
        self.server.read_resource = self.read_resource
        self.server.list_tools = self.list_tools
        self.server.call_tool = self.call_tool
        self.server.list_prompts = self.list_prompts
        self.server.get_prompt = self.get_prompt
        
    async def list_resources(self) -> List[Resource]:
        """List available resources"""
        return [
            Resource(
                uri="hts://sections/all",
                name="HTS Sections Database",
                description="Complete Harmonized Tariff Schedule sections database",
                mimeType="application/json",
            ),
            Resource(
                uri="hts://general-notes",
                name="General Tariff Rules",
                description="General rules and notes for tariff classification",
                mimeType="text/plain",
            ),
        ]
    
    async def read_resource(self, uri: str) -> ReadResourceResult:
        """Read a specific resource"""
        if uri == "hts://sections/all":
            # Return sample data or metadata about the collection
            count = self.collection.count_documents({})
            sample = list(self.collection.find().limit(5))
            
            return ReadResourceResult(
                contents=[
                    TextContent(
                        uri=uri,
                        mimeType="application/json",
                        text=json.dumps({
                            "total_records": count,
                            "sample_records": sample,
                            "fields": list(sample[0].keys()) if sample else []
                        }, default=str)
                    )
                ]
            )
        elif uri == "hts://general-notes":
            return ReadResourceResult(
                contents=[
                    TextContent(
                        uri=uri,
                        mimeType="text/plain",
                        text="General Rules of Interpretation for the Harmonized Tariff Schedule..."
                    )
                ]
            )
        else:
            raise ValueError(f"Unknown resource: {uri}")
    
    async def list_tools(self) -> List[Tool]:
        """List available tools"""
        return [
            Tool(
                name="search_hts_database",
                description="Search the HTS database using natural language queries",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Natural language query to search for HTS codes"
                        }
                    },
                    "required": ["query"]
                }
            ),
            Tool(
                name="find_tariff_rules",
                description="Find general tariff rules and regulations",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Query about tariff rules"
                        }
                    },
                    "required": ["query"]
                }
            ),
            Tool(
                name="get_hts_info",
                description="Get detailed information about a specific HTS number",
                inputSchema={
                    "type": "object",
                    "properties": {
                        "hts_number": {
                            "type": "string",
                            "description": "HTS number (e.g., '0101210000')"
                        }
                    },
                    "required": ["hts_number"]
                }
            ),
        ]
    
    async def call_tool(self, name: str, arguments: Dict[str, Any]) -> CallToolResult:
        """Execute a tool with given arguments"""
        try:
            if name == "search_hts_database":
                results = search_mongo_db(arguments["query"])
                return CallToolResult(
                    content=[
                        TextContent(
                            type="text",
                            text=json.dumps(results, default=str)
                        )
                    ]
                )
                
            elif name == "find_tariff_rules":
                results = find_general_tariff_rules(arguments["query"])
                return CallToolResult(
                    content=[
                        TextContent(
                            type="text",
                            text=str(results)
                        )
                    ]
                )
                
            elif name == "get_hts_info":
                hts_number = arguments["hts_number"]
                # Format HTS number
                formatted_hts = f"{hts_number[:4]}.{hts_number[4:6]}.{hts_number[6:8]}.{hts_number[8:10]}"
                result = self.collection.find_one({"HTS_Number": formatted_hts})
                
                return CallToolResult(
                    content=[
                        TextContent(
                            type="text",
                            text=json.dumps(result, default=str) if result else "HTS number not found"
                        )
                    ]
                )
                
            else:
                raise ValueError(f"Unknown tool: {name}")
                
        except Exception as e:
            return CallToolResult(
                content=[
                    TextContent(
                        type="text",
                        text=f"Error executing tool: {str(e)}"
                    )
                ],
                isError=True
            )
    
    async def list_prompts(self) -> List[PromptMessage]:
        """List available prompt templates"""
        return [
            {
                "name": "hts_classification",
                "description": "Classify a product and find its HTS code",
                "arguments": [
                    PromptArgument(
                        name="product_description",
                        description="Detailed description of the product",
                        required=True
                    )
                ]
            },
            {
                "name": "duty_calculation",
                "description": "Calculate duties for an import",
                "arguments": [
                    PromptArgument(
                        name="hts_number",
                        description="HTS number of the product",
                        required=True
                    ),
                    PromptArgument(
                        name="value",
                        description="Value of the goods",
                        required=True
                    ),
                    PromptArgument(
                        name="quantity",
                        description="Quantity being imported",
                        required=False
                    )
                ]
            }
        ]
    
    async def get_prompt(self, name: str, arguments: Dict[str, str]) -> GetPromptResult:
        """Get a specific prompt with filled arguments"""
        if name == "hts_classification":
            return GetPromptResult(
                description="Classify a product and find its HTS code",
                messages=[
                    PromptMessage(
                        role="user",
                        content=TextContent(
                            type="text",
                            text=f"Please classify the following product and find its HTS code: {arguments.get('product_description', '')}"
                        )
                    )
                ]
            )
        elif name == "duty_calculation":
            return GetPromptResult(
                description="Calculate duties for an import",
                messages=[
                    PromptMessage(
                        role="user",
                        content=TextContent(
                            type="text",
                            text=f"Calculate the duties for HTS number {arguments.get('hts_number', '')} with value ${arguments.get('value', '0')} and quantity {arguments.get('quantity', 'not specified')}"
                        )
                    )
                ]
            )
        else:
            raise ValueError(f"Unknown prompt: {name}")
    
    async def run(self):
        """Run the MCP server"""
        # Use stdio transport for MCP
        async with self.server.run_stdio():
            await asyncio.Event().wait()

if __name__ == "__main__":
    server = HTSMCPServer()
    asyncio.run(server.run())