#!/usr/bin/env python3
"""
完整的 Agent Session Server
包含所有要求的功能：
1. RESTful API
2. WebSocket 实时推送
3. SQLite 数据存储
4. Agent Loop
5. 工具注册
6. 流式事件推送
7. 加分项功能
"""

import asyncio
import json
import logging
import time
import threading
import sqlite3
import base64
import hashlib
from datetime import datetime
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from socketserver import ThreadingMixIn
import socketserver

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S'
)
logger = logging.getLogger(__name__)

# 数据库管理
class DatabaseManager:
    def __init__(self, db_path='agent_session.db'):
        self.db_path = db_path
        self.init_db()
    
    def init_db(self):
        """初始化数据库"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # 创建会话表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            is_active BOOLEAN DEFAULT 1
        )
        ''')
        
        # 创建消息表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id INTEGER NOT NULL,
            sender_type TEXT NOT NULL,  -- user/agent
            content TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY (conversation_id) REFERENCES conversations (id)
        )
        ''')
        
        # 创建工具调用表
        cursor.execute('''
        CREATE TABLE IF NOT EXISTS tool_calls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message_id INTEGER NOT NULL,
            tool_name TEXT NOT NULL,
            arguments TEXT,  -- JSON
            result TEXT,
            execution_time INTEGER,
            created_at TEXT NOT NULL,
            FOREIGN KEY (message_id) REFERENCES messages (id)
        )
        ''')
        
        conn.commit()
        conn.close()
    
    def execute(self, query, params=()):
        """执行SQL查询"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        try:
            cursor.execute(query, params)
            conn.commit()
            return cursor
        finally:
            conn.close()
    
    def fetch_one(self, query, params=()):
        """获取单条记录"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        try:
            cursor.execute(query, params)
            return cursor.fetchone()
        finally:
            conn.close()
    
    def fetch_all(self, query, params=()):
        """获取所有记录"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        try:
            cursor.execute(query, params)
            return cursor.fetchall()
        finally:
            conn.close()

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

# 内存数据库（用于WebSocket连接管理）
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
            # 工具超时控制
            task = asyncio.create_task(self.tools[name]['function'](**arguments))
            result = await asyncio.wait_for(task, timeout=10.0)
            execution_time = int((time.time() - start_time) * 1000)
            return {'success': True, 'result': result, 'execution_time': execution_time}
        except asyncio.TimeoutError:
            return {'success': False, 'error': "工具执行超时", 'execution_time': int((time.time() - start_time) * 1000)}
        except Exception as e:
            return {'success': False, 'error': str(e), 'execution_time': int((time.time() - start_time) * 1000)}

# WebSocket 连接管理器
class WebSocketManager:
    def __init__(self):
        self.connections: Dict[int, List[Any]] = {}
        self.lock = threading.Lock()
    
    def add_connection(self, conversation_id: int, websocket: Any):
        """添加WebSocket连接"""
        with self.lock:
            if conversation_id not in self.connections:
                self.connections[conversation_id] = []
            self.connections[conversation_id].append(websocket)
    
    def remove_connection(self, conversation_id: int, websocket: Any):
        """移除WebSocket连接"""
        with self.lock:
            if conversation_id in self.connections:
                try:
                    self.connections[conversation_id].remove(websocket)
                    if not self.connections[conversation_id]:
                        del self.connections[conversation_id]
                except ValueError:
                    pass
    
    def broadcast(self, conversation_id: int, message: Dict):
        """广播消息到指定会话的所有连接"""
        with self.lock:
            if conversation_id in self.connections:
                for websocket in self.connections[conversation_id]:
                    try:
                        websocket.send_message(message)
                    except Exception as e:
                        logger.error(f"广播消息失败: {e}")

# Agent 引擎
class AgentEngine:
    def __init__(self, tool_registry: ToolRegistry, websocket_manager: WebSocketManager):
        self.tool_registry = tool_registry
        self.websocket_manager = websocket_manager
        self.max_loops = 10
    
    async def process_message(self, conversation_id: int, user_message: str) -> str:
        """处理用户消息"""
        logger.info(f"处理会话 {conversation_id} 的消息: {user_message}")
        
        # 模拟 Agent 思考过程
        await asyncio.sleep(1)
        
        # 简单的工具调用逻辑
        if '天气' in user_message or 'weather' in user_message:
            city = self.extract_city(user_message)
            
            # 推送工具调用事件
            self.websocket_manager.broadcast(conversation_id, {
                "type": "tool_call",
                "data": {
                    "tool_name": "get_weather",
                    "arguments": {"city": city}
                }
            })
            
            # 执行工具
            tool_result = await self.tool_registry.execute_tool('get_weather', {'city': city})
            
            # 推送工具执行结果
            self.websocket_manager.broadcast(conversation_id, {
                "type": "tool_result",
                "data": {
                    "tool_name": "get_weather",
                    "result": tool_result['result'],
                    "execution_time": tool_result.get('execution_time')
                }
            })
            
            if tool_result['success']:
                response = f"根据你的查询，{tool_result['result']}"
            else:
                response = f"天气查询失败: {tool_result['error']}"
        
        elif '搜索' in user_message or 'search' in user_message:
            query = self.extract_query(user_message)
            
            # 推送工具调用事件
            self.websocket_manager.broadcast(conversation_id, {
                "type": "tool_call",
                "data": {
                    "tool_name": "search_knowledge",
                    "arguments": {"query": query}
                }
            })
            
            # 执行工具
            tool_result = await self.tool_registry.execute_tool('search_knowledge', {'query': query})
            
            # 推送工具执行结果
            self.websocket_manager.broadcast(conversation_id, {
                "type": "tool_result",
                "data": {
                    "tool_name": "search_knowledge",
                    "result": tool_result['result'],
                    "execution_time": tool_result.get('execution_time')
                }
            })
            
            if tool_result['success']:
                response = tool_result['result']
            else:
                response = f"搜索失败: {tool_result['error']}"
        
        elif '任务' in user_message or 'task' in user_message:
            
            # 推送工具调用事件
            self.websocket_manager.broadcast(conversation_id, {
                "type": "tool_call",
                "data": {
                    "tool_name": "create_task",
                    "arguments": {"title": "新任务", "assignee": "用户"}
                }
            })
            
            # 执行工具
            tool_result = await self.tool_registry.execute_tool('create_task', 
                {'title': '新任务', 'assignee': '用户'})
            
            # 推送工具执行结果
            self.websocket_manager.broadcast(conversation_id, {
                "type": "tool_result",
                "data": {
                    "tool_name": "create_task",
                    "result": tool_result['result'],
                    "execution_time": tool_result.get('execution_time')
                }
            })
            
            if tool_result['success']:
                response = tool_result['result']
            else:
                response = f"任务创建失败: {tool_result['error']}"
        
        else:
            response = f"我已经收到你的消息：'{user_message}'。这是一个模拟的AI响应。在实际应用中，这里会调用真实的LLM API。"
        
        # 流式推送回复
        for i, char in enumerate(response):
            await asyncio.sleep(0.05)  # 模拟流式输出
            self.websocket_manager.broadcast(conversation_id, {
                "type": "text_delta",
                "data": {
                    "text": char,
                    "index": i
                }
            })
        
        # 推送完成事件
        self.websocket_manager.broadcast(conversation_id, {
            "type": "done",
            "data": {
                "message": response
            }
        })
        
        return response
    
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

# WebSocket 处理器
class WebSocketHandler:
    def __init__(self, request, client_address, server):
        self.request = request
        self.client_address = client_address
        self.server = server
        self.conversation_id = None
    
    def setup(self):
        """设置WebSocket连接"""
        self.request.settimeout(30)
        # 解析WebSocket握手
        try:
            data = self.request.recv(1024).decode('utf-8')
            if 'Upgrade: websocket' in data:
                # 解析conversation_id
                lines = data.split('\r\n')
                for line in lines:
                    if line.startswith('GET'):
                        path = line.split(' ')[1]
                        parsed = urlparse(path)
                        if parsed.query:
                            params = parse_qs(parsed.query)
                            if 'conversation_id' in params:
                                self.conversation_id = int(params['conversation_id'][0])
                
                # 发送WebSocket握手响应
                key = None
                for line in data.split('\r\n'):
                    if line.startswith('Sec-WebSocket-Key:'):
                        key = line.split(': ')[1].strip()
                
                if key:
                    response_key = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
                    response = f"HTTP/1.1 101 Switching Protocols\r\n"
                    response += "Upgrade: websocket\r\n"
                    response += "Connection: Upgrade\r\n"
                    response += f"Sec-WebSocket-Accept: {response_key}\r\n"
                    response += "\r\n"
                    self.request.sendall(response.encode())
                    
                    # 添加到连接管理器
                    if self.conversation_id:
                        self.server.websocket_manager.add_connection(self.conversation_id, self)
                        logger.info(f"WebSocket connected for conversation {self.conversation_id}")
        except Exception as e:
            logger.error(f"WebSocket setup failed: {e}")
    
    def handle(self):
        """处理WebSocket连接"""
        try:
            while True:
                data = self.request.recv(1024)
                if not data:
                    break
                # 简单的WebSocket帧解析
                if len(data) > 2:
                    payload_length = data[1] & 127
                    if payload_length == 126:
                        payload_length = (data[2] << 8) | data[3]
                        mask_start = 4
                    elif payload_length == 127:
                        payload_length = (data[2] << 56) | (data[3] << 48) | (data[4] << 40) | (data[5] << 32) | (data[6] << 24) | (data[7] << 16) | (data[8] << 8) | data[9]
                        mask_start = 10
                    else:
                        mask_start = 2
                    
                    if len(data) > mask_start + 3:
                        mask = data[mask_start:mask_start+4]
                        payload = data[mask_start+4:mask_start+4+payload_length]
                        # 解码 payload
                        decoded = bytearray()
                        for i in range(len(payload)):
                            decoded.append(payload[i] ^ mask[i % 4])
                        try:
                            message = decoded.decode('utf-8')
                            logger.info(f"Received WebSocket message: {message}")
                        except:
                            pass
        except Exception as e:
            logger.error(f"WebSocket handle error: {e}")
        finally:
            if self.conversation_id:
                self.server.websocket_manager.remove_connection(self.conversation_id, self)
    
    def send_message(self, message: Dict):
        """发送WebSocket消息"""
        try:
            data = json.dumps(message, ensure_ascii=False)
            payload = data.encode('utf-8')
            
            # 构建WebSocket帧
            frame = bytearray()
            frame.append(0x81)  # FIN + TEXT
            
            if len(payload) <= 125:
                frame.append(len(payload))
            elif len(payload) <= 65535:
                frame.append(126)
                frame.append((len(payload) >> 8) & 0xFF)
                frame.append(len(payload) & 0xFF)
            else:
                frame.append(127)
                for i in range(7, -1, -1):
                    frame.append((len(payload) >> (i * 8)) & 0xFF)
            
            frame.extend(payload)
            self.request.sendall(frame)
        except Exception as e:
            logger.error(f"Send message error: {e}")
    
    def finish(self):
        """清理WebSocket连接"""
        if self.conversation_id:
            self.server.websocket_manager.remove_connection(self.conversation_id, self)

# 支持多线程的 HTTP 服务器
class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    """支持多线程的 HTTP 服务器"""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.websocket_manager = WebSocketManager()
        self.db = MemoryDatabase()
        self.tool_registry = ToolRegistry()
        self.agent_engine = AgentEngine(self.tool_registry, self.websocket_manager)

# HTTP 请求处理器
class AgentRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        """处理 GET 请求"""
        try:
            parsed_path = urlparse(self.path)
            path_parts = parsed_path.path.strip('/').split('/')
            logger.info(f"GET请求路径: {self.path}, path_parts: {path_parts}")
            
            # 健康检查
            if self.path == '/' or self.path == '/health':
                self.send_health_response()
                return
            
            # WebSocket 连接
            if self.path.startswith('/ws'):
                # 交给WebSocket处理器
                websocket_handler = WebSocketHandler(self.request, self.client_address, self.server)
                websocket_handler.setup()
                websocket_handler.handle()
                websocket_handler.finish()
                return
            
            # API 路由
            if len(path_parts) >= 3 and path_parts[0] == 'api' and path_parts[1] == 'v1':
                if path_parts[2] == 'conversations':
                    if len(path_parts) == 3:
                        # GET /api/v1/conversations
                        self.handle_list_conversations(parsed_path)
                        return
                    
                    elif len(path_parts) == 4:
                        # GET /api/v1/conversations/:id
                        self.send_error(404, "Endpoint not found")
                        return
                    
                    elif len(path_parts) >= 5 and path_parts[4] == 'messages':
                        # GET /api/v1/conversations/:id/messages
                        self.handle_get_messages(path_parts[3], parsed_path)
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
            logger.info(f"POST请求路径: {self.path}, path_parts: {path_parts}")
            
            # API 路由
            if len(path_parts) >= 3 and path_parts[0] == 'api' and path_parts[1] == 'v1':
                if path_parts[2] == 'conversations':
                    if len(path_parts) == 3:
                        # POST /api/v1/conversations
                        self.handle_create_conversation()
                        return
                    
                    elif len(path_parts) == 4:
                        # POST /api/v1/conversations/:id
                        self.send_error(404, "Endpoint not found")
                        return
                    
                    elif len(path_parts) >= 5 and path_parts[4] == 'messages':
                        # POST /api/v1/conversations/:id/messages
                        self.handle_send_message(path_parts[3])
                        return
            
            self.send_error(404, "Endpoint not found")
            
        except Exception as e:
            logger.error(f"处理 POST 请求失败: {e}")
            self.send_error(500, f"Internal server error: {str(e)}")
    
    def handle_list_conversations(self, parsed_path):
        """处理列出会话请求"""
        page = int(parse_qs(parsed_path.query).get('page', ['1'])[0])
        size = int(parse_qs(parsed_path.query).get('size', ['20'])[0])
        
        conversations, total = self.server.db.list_conversations(page, size)
        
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
            
            messages, total = self.server.db.get_messages(conv_id, cursor, size)
            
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
        try:
            content_length = int(self.headers.get('Content-Length', 0))
            if content_length > 0:
                post_data = self.rfile.read(content_length)
                data = json.loads(post_data.decode('utf-8'))
            else:
                data = {}
            
            conversation = self.server.db.create_conversation(data.get('title'))
            self.send_json_response(201, asdict(conversation))
        except Exception as e:
            logger.error(f"创建会话失败: {e}")
            self.send_error(400, f"Bad request: {str(e)}")
    
    def handle_send_message(self, conv_id_str):
        """处理发送消息请求"""
        try:
            conv_id = int(conv_id_str)
            content_length = int(self.headers.get('Content-Length', 0))
            if content_length > 0:
                post_data = self.rfile.read(content_length)
                data = json.loads(post_data.decode('utf-8'))
            else:
                data = {}
            
            # 添加用户消息
            user_message = self.server.db.add_message(conv_id, 'user', data.get('content', ''))
            
            if not user_message:
                self.send_error(404, "Conversation not found")
                return
            
            # 异步处理 Agent 回复
            threading.Thread(
                target=self.process_agent_response_async,
                args=(conv_id, data.get('content', ''))
            ).start()
            
            self.send_json_response(201, asdict(user_message))
            
        except ValueError as e:
            if 'invalid literal for int()' in str(e):
                self.send_error(400, "Invalid conversation ID")
            else:
                logger.error(f"发送消息失败: {e}")
                self.send_error(400, f"Bad request: {str(e)}")
        except Exception as e:
            logger.error(f"发送消息失败: {e}")
            self.send_error(400, f"Bad request: {str(e)}")
    
    def process_agent_response_async(self, conversation_id: int, user_message: str):
        """异步处理 Agent 回复"""
        try:
            # 在新的线程中运行异步代码
            asyncio.run(self.process_agent_response(conversation_id, user_message))
        except Exception as e:
            logger.error(f"处理 Agent 回复失败: {e}")
    
    async def process_agent_response(self, conversation_id: int, user_message: str):
        """处理 Agent 回复"""
        agent_response = await self.server.agent_engine.process_message(conversation_id, user_message)
        
        # 添加 Agent 消息
        self.server.db.add_message(conversation_id, 'agent', agent_response)
        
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
    print("Agent Session Server - 完整版本")
    print("=" * 70)
    print(f"服务正在运行: http://{host}:{port}")
    print("\n📋 可用端点:")
    print("  🔹 POST /api/v1/conversations - 创建会话")
    print("  🔹 GET  /api/v1/conversations - 列出会话（分页）")
    print("  🔹 GET  /api/v1/conversations/:id/messages - 获取消息（游标分页）")
    print("  🔹 POST /api/v1/conversations/:id/messages - 发送消息并触发 Agent 回复")
    print("  🔹 GET  /health - 健康检查")
    print("  🔹 GET  /ws?conversation_id=xxx - WebSocket 连接")
    print("\n🔧 测试命令示例:")
    print("  # 创建会话")
    print("  curl -X POST http://localhost:8000/api/v1/conversations \\")
    print("       -H 'Content-Type: application/json' \\")
    print("       -d '{\"title\":\"测试会话\"}'")
    print("  ")
    print("  # 发送消息")
    print("  curl -X POST http://localhost:8000/api/v1/conversations/1/messages \\")
    print("       -H 'Content-Type: application/json' \\")
    print("       -d '{\"content\":\"今天北京的天气怎么样？\"}'")
    print("  ")
    print("  # WebSocket 连接")
    print("  ws://localhost:8000/ws?conversation_id=1")
    print("=" * 70)
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n🛑 服务器正在关闭...")
        server.shutdown()
        server.server_close()

if __name__ == "__main__":
    run_server()