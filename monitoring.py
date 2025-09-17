from prometheus_client import Counter, Histogram, Gauge, Info
import time
from functools import wraps
from typing import Any, Callable

# Define Prometheus metrics
REQUEST_COUNT = Counter(
    'langgraph_agent_requests_total',
    'Total number of requests to the agent',
    ['method', 'status']
)

REQUEST_LATENCY = Histogram(
    'langgraph_agent_request_duration_seconds',
    'Latency of agent requests in seconds',
    ['method']
)

TOOL_USAGE_COUNT = Counter(
    'langgraph_agent_tool_usage_total',
    'Total number of tool invocations',
    ['tool_name', 'status']
)

TOOL_LATENCY = Histogram(
    'langgraph_agent_tool_duration_seconds',
    'Latency of tool executions in seconds',
    ['tool_name']
)

ACTIVE_CONNECTIONS = Gauge(
    'langgraph_agent_active_connections',
    'Number of active WebSocket connections'
)

MESSAGE_TOKENS = Counter(
    'langgraph_agent_message_tokens_total',
    'Total number of tokens processed',
    ['type']  # 'input' or 'output'
)

ERROR_COUNT = Counter(
    'langgraph_agent_errors_total',
    'Total number of errors',
    ['error_type']
)

AGENT_INFO = Info(
    'langgraph_agent_info',
    'Information about the agent'
)

# Initialize agent info
AGENT_INFO.info({
    'version': '1.0.0',
    'model': 'gpt-4o',
    'tools': 'search_mongo_db,find_general_tariff_rules'
})

def monitor_request(method: str):
    """Decorator to monitor request metrics"""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> Any:
            start_time = time.time()
            status = 'success'
            
            try:
                result = await func(*args, **kwargs)
                return result
            except Exception as e:
                status = 'error'
                ERROR_COUNT.labels(error_type=type(e).__name__).inc()
                raise
            finally:
                REQUEST_COUNT.labels(method=method, status=status).inc()
                REQUEST_LATENCY.labels(method=method).observe(time.time() - start_time)
        
        return wrapper
    return decorator

def monitor_tool(tool_name: str):
    """Decorator to monitor tool usage metrics"""
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            start_time = time.time()
            status = 'success'
            
            try:
                result = func(*args, **kwargs)
                return result
            except Exception as e:
                status = 'error'
                ERROR_COUNT.labels(error_type=f"tool_{tool_name}_{type(e).__name__}").inc()
                raise
            finally:
                TOOL_USAGE_COUNT.labels(tool_name=tool_name, status=status).inc()
                TOOL_LATENCY.labels(tool_name=tool_name).observe(time.time() - start_time)
        
        return wrapper
    return decorator