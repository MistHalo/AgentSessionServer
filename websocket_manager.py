"""
WebSocket 连接管理器
"""

import asyncio
import json
import logging
from typing import Dict, Set
from websockets.exceptions import ConnectionClosed

logger = logging.getLogger(__name__)

class WebSocketManager:
    """WebSocket 连接管理器"""
    
    def __init__(self):
        self.connections: Dict[str, Set] = {}  # conversation_id -> set of websockets
        self.lock = asyncio.Lock()
    
    async def add_connection(self, conversation_id: str, websocket):
        """添加 WebSocket 连接"""
        async with self.lock:
            if conversation_id not in self.connections:
                self.connections[conversation_id] = set()
            self.connections[conversation_id].add(websocket)
            logger.info(f"WebSocket 连接已添加，会话ID: {conversation_id}, 当前连接数: {len(self.connections[conversation_id])}")
    
    async def remove_connection(self, conversation_id: str, websocket):
        """移除 WebSocket 连接"""
        async with self.lock:
            if conversation_id in self.connections:
                self.connections[conversation_id].discard(websocket)
                if not self.connections[conversation_id]:
                    del self.connections[conversation_id]
                logger.info(f"WebSocket 连接已移除，会话ID: {conversation_id}")
    
    async def broadcast(self, conversation_id: str, message: Dict):
        """向指定会话的所有连接广播消息"""
        if conversation_id not in self.connections:
            return
        
        disconnected = set()
        message_json = json.dumps(message)
        
        async with self.lock:
            connections = self.connections[conversation_id].copy()
        
        for websocket in connections:
            try:
                await websocket.send_text(message_json)
                logger.debug(f"向会话 {conversation_id} 广播消息: {message['type']}")
            except ConnectionClosed:
                disconnected.add(websocket)
                logger.warning(f"WebSocket 连接已关闭，自动移除")
            except Exception as e:
                logger.error(f"广播消息失败: {e}")
                disconnected.add(websocket)
        
        # 清理断开的连接
        if disconnected:
            async with self.lock:
                for websocket in disconnected:
                    if conversation_id in self.connections:
                        self.connections[conversation_id].discard(websocket)
    
    def get_connection_count(self, conversation_id: str) -> int:
        """获取指定会话的连接数"""
        if conversation_id in self.connections:
            return len(self.connections[conversation_id])
        return 0
    
    def get_total_connections(self) -> int:
        """获取总连接数"""
        total = 0
        for connections in self.connections.values():
            total += len(connections)
        return total

# 创建全局 WebSocket 管理器实例
websocket_manager = WebSocketManager()