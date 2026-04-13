#!/usr/bin/env python3
"""
测试脚本 - 验证 Agent Session Server 功能
"""

import http.client
import json
import time

def test_endpoint(method, path, body=None):
    """测试单个端点"""
    try:
        conn = http.client.HTTPConnection("localhost", 8000)
        
        if body:
            body_str = json.dumps(body)
            conn.request(method, path, body_str, {"Content-Type": "application/json"})
        else:
            conn.request(method, path)
        
        response = conn.getresponse()
        data = response.read().decode('utf-8')
        
        result = {
            "status": response.status,
            "data": json.loads(data) if data else {}
        }
        
        conn.close()
        return result
        
    except Exception as e:
        return {"status": 0, "error": str(e)}

def test_health_check():
    """测试健康检查"""
    print("🔍 测试健康检查...")
    result = test_endpoint("GET", "/health")
    
    if result["status"] == 200:
        print("✅ 健康检查成功")
        print(f"   响应: {result['data']}")
        return True
    else:
        print(f"❌ 健康检查失败: {result}")
        return False

def test_create_conversation():
    """测试创建会话"""
    print("\n🔍 测试创建会话...")
    result = test_endpoint("POST", "/api/v1/conversations", {"title": "测试会话"})
    
    if result["status"] in [200, 201]:
        print("✅ 创建会话成功")
        conversation = result["data"]
        print(f"   会话ID: {conversation.get('id')}")
        print(f"   会话标题: {conversation.get('title')}")
        return conversation.get('id')
    else:
        print(f"❌ 创建会话失败: {result}")
        return None

def test_list_conversations():
    """测试列出会话"""
    print("\n🔍 测试列出会话...")
    result = test_endpoint("GET", "/api/v1/conversations")
    
    if result["status"] == 200:
        print("✅ 列出会话成功")
        conversations = result["data"]
        print(f"   会话数量: {conversations.get('total', 0)}")
        print(f"   会话列表: {conversations.get('items', [])}")
        return True
    else:
        print(f"❌ 列出会话失败: {result}")
        return False

def test_send_message(conversation_id):
    """测试发送消息"""
    print(f"\n🔍 测试发送消息到会话 {conversation_id}...")
    result = test_endpoint("POST", f"/api/v1/conversations/{conversation_id}/messages", 
                          {"content": "今天北京的天气怎么样？"})
    
    if result["status"] in [200, 201]:
        print("✅ 发送消息成功")
        print(f"   用户消息已发送")
        
        # 等待Agent回复
        print("⏳ 等待Agent回复...")
        time.sleep(3)
        
        # 获取消息列表
        result = test_endpoint("GET", f"/api/v1/conversations/{conversation_id}/messages")
        if result["status"] == 200:
            messages = result["data"]
            items = messages.get('items', [])
            print(f"   消息总数: {len(items)}")
            
            # 显示最后两条消息
            if len(items) >= 2:
                print("\n💬 对话记录:")
                for msg in items[-2:]:
                    sender = "👤 用户" if msg.get('sender_type') == 'user' else "🤖 Agent"
                    content = msg.get('content', '')
                    print(f"   {sender}: {content}")
            return True
        else:
            print(f"❌ 获取消息失败: {result}")
            return False
    else:
        print(f"❌ 发送消息失败: {result}")
        return False

def test_different_messages(conversation_id):
    """测试不同类型的消息"""
    print(f"\n🔍 测试不同类型的消息...")
    
    test_messages = [
        "搜索Python编程知识",
        "创建一个新任务",
        "你好，我是测试用户"
    ]
    
    for i, message in enumerate(test_messages, 1):
        print(f"\n   {i}. 发送: {message}")
        result = test_endpoint("POST", f"/api/v1/conversations/{conversation_id}/messages", 
                              {"content": message})
        
        if result["status"] in [200, 201]:
            print("      ✅ 发送成功")
            
            # 等待Agent回复
            time.sleep(3)
            
            # 获取最新消息
            result = test_endpoint("GET", f"/api/v1/conversations/{conversation_id}/messages")
            if result["status"] == 200:
                messages = result["data"]
                items = messages.get('items', [])
                if len(items) >= 2:
                    latest_msg = items[-1]
                    if latest_msg.get('sender_type') == 'agent':
                        print(f"      🤖 Agent: {latest_msg.get('content', '')[:50]}...")
        else:
            print(f"      ❌ 发送失败: {result}")

def main():
    """主测试函数"""
    print("🚀 开始测试 Agent Session Server")
    print("=" * 50)
    
    # 测试健康检查
    if not test_health_check():
        print("❌ 服务器可能未启动，请检查")
        return
    
    # 测试创建会话
    conversation_id = test_create_conversation()
    if not conversation_id:
        print("❌ 无法创建会话，测试终止")
        return
    
    # 测试列出会话
    test_list_conversations()
    
    # 测试发送消息
    test_send_message(conversation_id)
    
    # 测试不同类型的消息
    test_different_messages(conversation_id)
    
    print("\n" + "=" * 50)
    print("🎉 测试完成！")
    print("📊 所有功能测试完毕")
    print("🔗 服务器地址: http://localhost:8000")
    print("💡 要停止服务器，请按 Ctrl+C")

if __name__ == "__main__":
    main()