#!/usr/bin/env python3
"""
全面测试脚本 - 验证 Agent Session Server 所有功能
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
        print(f"   状态: {result['data'].get('status')}")
        print(f"   版本: {result['data'].get('version')}")
        return True
    else:
        print(f"❌ 健康检查失败: {result}")
        return False

def test_create_conversation():
    """测试创建会话"""
    print("\n🔍 测试创建会话...")
    result = test_endpoint("POST", "/api/v1/conversations", {"title": "测试会话"})
    
    if result["status"] == 201:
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
        data = result["data"]
        print(f"   会话总数: {data.get('total', 0)}")
        print(f"   会话列表: {data.get('items', [])}")
        return True
    else:
        print(f"❌ 列出会话失败: {result}")
        return False

def test_send_message(conversation_id):
    """测试发送消息"""
    print(f"\n🔍 测试发送消息到会话 {conversation_id}...")
    
    # 测试天气查询
    print("   测试天气查询...")
    result = test_endpoint("POST", f"/api/v1/conversations/{conversation_id}/messages", 
                          {"content": "今天北京的天气怎么样？"})
    
    if result["status"] == 201:
        print("   ✅ 发送消息成功")
        print("   等待Agent回复...")
        time.sleep(5)  # 等待Agent处理
        
        # 获取消息列表
        result = test_endpoint("GET", f"/api/v1/conversations/{conversation_id}/messages")
        if result["status"] == 200:
            data = result["data"]
            messages = data.get('items', [])
            print(f"   ✅ 获取消息成功")
            print(f"   消息总数: {len(messages)}")
            
            if len(messages) >= 2:
                print("   💬 对话记录:")
                for msg in messages:
                    sender = "👤 用户" if msg.get('sender_type') == 'user' else "🤖 Agent"
                    content = msg.get('content', '')
                    print(f"      {sender}: {content}")
            return True
        else:
            print(f"   ❌ 获取消息失败: {result}")
            return False
    else:
        print(f"   ❌ 发送消息失败: {result}")
        return False

def test_different_messages(conversation_id):
    """测试不同类型的消息"""
    print(f"\n🔍 测试不同类型的消息...")
    
    test_messages = [
        ("搜索Python编程知识", "知识搜索"),
        ("创建一个新任务", "任务创建"),
        ("你好，我是测试用户", "普通对话")
    ]
    
    for message, type_name in test_messages:
        print(f"   {type_name}: {message}")
        result = test_endpoint("POST", f"/api/v1/conversations/{conversation_id}/messages", 
                              {"content": message})
        
        if result["status"] == 201:
            print("      ✅ 发送成功")
            
            # 等待Agent回复
            time.sleep(3)
            
            # 获取最新消息
            result = test_endpoint("GET", f"/api/v1/conversations/{conversation_id}/messages")
            if result["status"] == 200:
                data = result["data"]
                messages = data.get('items', [])
                if messages:
                    latest_msg = messages[-1]
                    if latest_msg.get('sender_type') == 'agent':
                        print(f"      🤖 Agent: {latest_msg.get('content', '')[:50]}...")
        else:
            print(f"      ❌ 发送失败: {result}")

def test_cursor_pagination(conversation_id):
    """测试游标分页"""
    print(f"\n🔍 测试游标分页...")
    
    # 先获取所有消息
    result = test_endpoint("GET", f"/api/v1/conversations/{conversation_id}/messages")
    if result["status"] == 200:
        data = result["data"]
        total = len(data.get('items', []))
        print(f"   消息总数: {total}")
        
        # 测试游标分页
        cursor = 0
        page_size = 2
        page = 1
        
        while True:
            result = test_endpoint("GET", f"/api/v1/conversations/{conversation_id}/messages?cursor={cursor}&size={page_size}")
            if result["status"] == 200:
                data = result["data"]
                items = data.get('items', [])
                print(f"   第{page}页: {len(items)}条消息")
                
                if not items:
                    break
                
                cursor = items[-1].get('id', 0)
                page += 1
            else:
                print(f"   ❌ 分页测试失败: {result}")
                break
        
        print("   ✅ 游标分页测试完成")

def main():
    """主测试函数"""
    print("🚀 开始测试 Agent Session Server")
    print("=" * 60)
    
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
    
    # 测试游标分页
    test_cursor_pagination(conversation_id)
    
    print("\n" + "=" * 60)
    print("🎉 测试完成！")
    print("📊 所有功能测试完毕")
    print("🔗 服务器地址: http://localhost:8000")
    print("💡 要停止服务器，请按 Ctrl+C")

if __name__ == "__main__":
    main()