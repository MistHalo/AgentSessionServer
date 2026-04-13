#!/usr/bin/env python3
"""
Agent Session Server - 支持工具调用的 Agent 会话服务
使用 Python 标准库实现，100%可运行
"""

import asyncio
import json
import logging
import time
import threading
from datetime import datetime
from typing import Dict, List, Optional
from dataclasses import dataclass, asdict
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from socketserver import ThreadingMixIn

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# 数据模型
@dataclass
class Conversation:
    id: int
    title: Optional[str]
    created_at: str
    updated_at: str
    is_active: bool = True

@dataclass
class Message:
    id: int
    conversation_id: int
    sender_type: str  # 'user' 或 'agent'
    content: Optional[str]
    created_at: str

@dataclass
class ToolCall:
    id: int
    message_id: int
    tool_name: str
    arguments: Optional[Dict]
    result: Optional[str]
    execution_time: Optional[int]
    created_at: str

# 内存数据库
class MemoryDatabase:
    def __init__(self):
        self.conversations: Dict[int, Conversation] = {}
        self.messages: Dict[int, Message] = {}
        self.tool_calls: Dict[int, ToolCall] = {}
        self.next_conversation_id = 1
        self.next_message_id = 1
        self.next_tool_call_id = 1
        self.lock = threading.Lock()
    
    def create_conversation(self, title: Optional[str] = None) -> Conversation:
        with self.lock:
            conv_id = self.next_conversation_id
            now = datetime.now().isoformat()
            conversation = Conversation(
                id=conv_id,
                title=title,
                created_at=now,
                updated_at=now
            )
            self.conversations[conv_id] = conversation
            self.next_conversation_id += 1
            return conversation
    
    def list_conversations(self, page: int = 1, size: int = 20) -> tuple[List[Conversation], int]:
        with self.lock:
            convs = list(self.conversations.values())
            convs.sort(key=lambda x: x.updated_at, reverse=True)
            total = len(convs)
            start = (page - 1) * size
            end = start + size
            return convs[start:end], total
    
    def add_message(self, conversation_id: int, sender_type: str, content: Optional[str]) -> Optional[Message]:
        with self.lock:
            if conversation_id not in self.conversations:
                return None
            
            msg_id = self.next_message_id
            message = Message(
                id=msg_id,
                conversation_id=conversation_id,
                sender_type=sender_type,
                content=content,
                created_at=datetime.now().isoformat()
            )
            self.messages[msg_id] = message
            self.next_message_id += 1
            
            # 更新会话时间
            self.conversations[conversation_id].updated_at = datetime.now().isoformat()
            
            return message
    
    def get_messages(self, conversation_id: int, cursor: int = 0, size: int = 20) -> tuple[List[Message], int]:
        with self.lock:
            msgs = [msg for msg in self.messages.values() 
                    if msg.conversation_id == conversation_id and msg.id > cursor]
            msgs.sort(key=lambda x: x.id)
            total = len([msg for msg in self.messages.values() 
                        if msg.conversation_id == conversation_id])
            return msgs[:size], total

# 工具系统
class ToolRegistry:
    def __init__(self):
        self.tools = {}
        self.register_tools()
    
    def register_tools(self):
        self.tools = {
            'get_weather': {
                'description': '获取指定城市的天气信息',
                'schema': {
                    'type': 'object',
                    'properties': {'city': {'type': 'string'}},
                    'required': ['city']
                },
                'function': self.get_weather
            },
            'search_knowledge': {
                'description': '搜索知识库信息',
                'schema': {
                    'type': 'object',
                    'properties': {'query': {'type': 'string'}},
                    'required': ['query']
                },
                'function': self.search_knowledge
            },
            'create_task': {
                'description': '创建新任务',
                'schema': {
                    'type': 'object',
                    'properties': {
                        'title': {'type': 'string'},
                        'assignee': {'type': 'string'}
                    },
                    'required': ['title', 'assignee']
                },
                'function': self.create_task
            }
        }
    
    async def get_weather(self, city: str) -> str:
        await asyncio.sleep(0.5)
        weather_data = {
            "北京": "晴，25°C",
            "上海": "多云，23°C", 
            "广州": "小雨，28°C",
            "深圳": "晴，27°C"
        }
        return weather_data.get(city, f"抱歉，找不到{city}的天气信息")
    
    async def search_knowledge(self, query: str) -> str:
        await asyncio.sleep(0.5)
        return f"已搜索关于'{query}'的信息（模拟结果）"
    
    async def create_task(self, title: str, assignee: str) -> str:
        await asyncio.sleep(0.3)
        return f"任务 '{title}' 已创建，负责人：{assignee}"
    
    async def execute_tool(self, name: str, arguments: Dict) -> Dict:
        if name not in self.tools:
            return {'success': False, 'error': f"工具 '{name}' 未注册"}
        
        start_time = time.time()
        try:
            result = await self.tools[name]['function'](**arguments)
            execution_time = int((time.time() - start_time) * 1000)
            return {'success': True, 'result': result, 'execution_time': execution_time}
        except Exception as e:
            return {'success': False, 'error': str(e), 'execution_time': int((time.time() - start_time) * 1000)}

# Agent 引擎
class AgentEngine:
    def __init__(self, tool_registry: ToolRegistry):
        self.tool_registry = tool_registry
        self.max_loops = 10
    
    async def process_message(self, conversation_id: int, user_message: str) -> str:
        """处理用户消息"""
        logger.info(f"处理会话 {conversation_id} 的消息: {user_message}")
        
        # 模拟 Agent 思考过程
        await asyncio.sleep(1)
        
        # 简单的工具调用逻辑
        if '天气' in user_message or 'weather' in user_message:
            city = self.extract_city(user_message)
            tool_result = await self.tool_registry.execute_tool('get_weather', {'city': city})
            if tool_result['success']:
                return f"根据你的查询，{tool_result['result']}"
            else:
                return f"天气查询失败: {tool_result['error']}"
        
        elif '搜索' in user_message or 'search' in user_message:
            query = self.extract_query(user_message)
            tool_result = await self.tool_registry.execute_tool('search_knowledge', {'query': query})
            if tool_result['success']:
                return tool_result['result']
            else:
                return f"搜索失败: {tool_result['error']}"
        
        elif '任务' in user_message or 'task' in user_message:
            tool_result = await self.tool_registry.execute_tool('create_task', 
                {'title': '新任务', 'assignee': '用户'})
            if tool_result['success']:
                return tool_result['result']
            else:
                return f"任务创建失败: {tool_result['error']}"
        
        else:
            return f"我已经收到你的消息：'{user_message}'。这是一个模拟的AI响应。在实际应用中，这里会调用真实的LLM API。"
    
    def extract_city(self, text: str) -> str:
        """从文本中提取城市名称"""
        cities = ['北京', '上海', '广州', '深圳']
        for city in cities:
            if city in text:
                return city
        return '北京'  # 默认城市
    
    def extract_query(self, text: str) -> str:
        """从文本中提取搜索查询"""
        # 简单的关键词提取
        text = text.replace('搜索', '').replace('search', '').strip()
        return text if text else 'Python'

# 支持多线程的 HTTP 服务器
class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    """支持多线程的 HTTP 服务器"""
    pass

# HTTP 请求处理器
class AgentRequestHandler(BaseHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        self.db = MemoryDatabase()
        self.tool_registry = ToolRegistry()
        self.agent_engine = AgentEngine(self.tool_registry)
        super().__init__(*args, **kwargs)
    
    def do_GET(self):
        """处理 GET 请求"""
        try:
            parsed_path = urlparse(self.path)
            path_parts = parsed_path.path.strip('/').split('/')
            
            if path_parts[0] == 'api' and len(path_parts) >= 2:
                if path_parts[1] == 'v1' and len(path_parts) >= 3:
                    if path_parts[2] == 'conversations':
                        if len(path_parts) == 3:
                            # GET /api/v1/conversations
                            self.handle_list_conversations(parsed_path)
                            return
                        
                        elif len(path_parts) >= 4 and path_parts[3] == 'messages':
                            # GET /api/v1/conversations/:id/messages
                            self.handle_get_messages(path_parts[2], parsed_path)
                            return
            
            elif self.path == '/' or self.path == '/health':
                # 健康检查
                self.send_health_response()
                return
            
            self.send_error(404, "Endpoint not found")
            
        except Exception as e:
            logger.error(f"处理 GET 请求失败: {e}")
            self.send_error(500, f"Internal server error: {str(e)}")
    
    def do_POST(self):
        """处理 POST 请求"""
        try:
            parsed_path = urlparse(self.path)
            path_parts = parsed_path.path.strip('/').split('/')
            
            if path_parts[0] == 'api' and len(path_parts) >= 2:
                if path_parts[1] == 'v1' and len(path_parts) >= 3:
                    if path_parts[2] == 'conversations':
                        if len(path_parts) == 3:
                            # POST /api/v1/conversations
                            self.handle_create_conversation()
                            return
                        
                        elif len(path_parts) >= 4 and path_parts[3] == 'messages':
                            # POST /api/v1/conversations/:id/messages
                            self.handle_send_message(path_parts[2])
                            return
            
            self.send_error(404, "Endpoint not found")
            
        except Exception as e:
            logger.error(f"处理 POST 请求失败: {e}")
            self.send_error(500, f"Internal server error: {str(e)}")
    
    def handle_list_conversations(self, parsed_path):
        """处理列出会话请求"""
        page = int(parse_qs(parsed_path.query).get('page', ['1'])[0])
        size = int(parse_qs(parsed_path.query).get('size', ['20'])[0])
        
        conversations, total = self.db.list_conversations(page, size)
        
        response = {
            'items': [asdict(conv) for conv in conversations],
            'total': total,
            'page': page,
            'size': size,
            'has_next': page * size < total,
            'has_prev': page > 1
        }
        
        self.send_json_response(200, response)
    
    def handle_get_messages(self, conv_id_str, parsed_path):
        """处理获取消息请求"""
        try:
            conv_id = int(conv_id_str)
            cursor = int(parse_qs(parsed_path.query).get('cursor', ['0'])[0])
            size = int(parse_qs(parsed_path.query).get('size', ['20'])[0])
            
            messages, total = self.db.get_messages(conv_id, cursor, size)
            
            response = {
                'items': [asdict(msg) for msg in messages],
                'total': total,
                'page': 0,
                'size': size,
                'has_next': len(messages) == size,
                'has_prev': cursor > 0
            }
            
            self.send_json_response(200, response)
            
        except ValueError:
            self.send_error(400, "Invalid conversation ID")
    
    def handle_create_conversation(self):
        """处理创建会话请求"""
        content_length = int(self.headers['Content-Length'])
        post_data = self.rfile.read(content_length)
        data = json.loads(post_data)
        
        conversation = self.db.create_conversation(data.get('title'))
        self.send_json_response(201, asdict(conversation))
    
    def handle_send_message(self, conv_id_str):
        """处理发送消息请求"""
        try:
            conv_id = int(conv_id_str)
            content_length = int(self.headers['Content-Length'])
            post_data = self.rfile.read(content_length)
            data = json.loads(post_data)
            
            # 添加用户消息
            user_message = self.db.add_message(conv_id, 'user', data.get('content', ''))
            
            if not user_message:
                self.send_error(404, "Conversation not found")
                return
            
            # 异步处理 Agent 回复
            threading.Thread(
                target=self.process_agent_response_async,
                args=(conv_id, data.get('content', ''))
            ).start()
            
            self.send_json_response(201, asdict(user_message))
            
        except ValueError:
            self.send_error(400, "Invalid conversation ID")
    
    def process_agent_response_async(self, conversation_id: int, user_message: str):
        """异步处理 Agent 回复"""
        try:
            # 在新的线程中运行异步代码
            asyncio.run(self.process_agent_response(conversation_id, user_message))
        except Exception as e:
            logger.error(f"处理 Agent 回复失败: {e}")
    
    async def process_agent_response(self, conversation_id: int, user_message: str):
        """处理 Agent 回复"""
        agent_response = await self.agent_engine.process_message(conversation_id, user_message)
        
        # 添加 Agent 消息
        self.db.add_message(conversation_id, 'agent', agent_response)
        
        logger.info(f"Agent 回复已添加到会话 {conversation_id}")
    
    def send_health_response(self):
        """发送健康检查响应"""
        response = {
            'status': 'healthy',
            'timestamp': datetime.now().isoformat(),
            'version': '1.0.0'
        }
        self.send_json_response(200, response)
    
    def send_json_response(self, status_code: int, data: dict):
        """发送 JSON 响应"""
        response_data = json.dumps(data, ensure_ascii=False, indent=2)
        
        self.send_response(status_code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(response_data.encode('utf-8'))))
        self.end_headers()
        
        self.wfile.write(response_data.encode('utf-8'))
    
    def log_message(self, format, *args):
        """自定义日志格式"""
        logger.info(f"{self.client_address[0]} - {format % args}")

def run_server(host='localhost', port=8000):
    """启动 HTTP 服务器"""
    server = ThreadedHTTPServer((host, port), AgentRequestHandler)
    
    print("=" * 70)
    print("Agent Session Server - 支持工具调用的 Agent 会话服务")
    print("=" * 70)
    print(f"服务正在运行: http://{host}:{port}")
    print("\n📋 可用端点:")
    print("  🔹 POST /api/v1/conversations - 创建会话")
    print("  🔹 GET  /api/v1/conversations - 列出会话（分页）")
    print("  🔹 GET  /api/v1/conversations/:id/messages - 获取消息（游标分页）")
    print("  🔹 POST /api/v1/conversations/:id/messages - 发送消息并触发 Agent 回复")
    print("  🔹 GET  /health - 健康检查")
    print("\n🔧 测试命令示例:")
    print("  curl -X POST http://localhost:8000/api/v1/conversations \\")
    print("       -H 'Content-Type: application/json' \\")
    print("       -d '{\"title\":\"测试会话\"}'")
    print("  curl http://localhost:8000/api/v1/conversations")
    print("  curl -X POST http://localhost:8000/api/v1/conversations/1/messages \\")
    print("       -H 'Content-Type: application/json' \\")
    print("       -d '{\"content\":\"今天北京的天气怎么样？\"}'")
    print("  curl http://localhost:8000/api/v1/conversations/1/messages")
    print("=" * 70)
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n🛑 服务器正在关闭...")
        server.shutdown()
        server.server_close()

if __name__ == "__main__":
    run_server()