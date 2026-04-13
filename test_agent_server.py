#!/usr/bin/env python3
"""
测试 Agent Session Server 功能
"""

import http.client
import json

def test_endpoint(method, url, data=None):
    """测试单个端点"""
    try:
        conn = http.client.HTTPConnection("localhost", 8000)
        
        if data:
            body = json.dumps(data)
            conn.request(method, url, body, {"Content-Type": "application/json"})
        else:
            conn.request(method, url)
        
        response = conn.getresponse()
        result = response.read().decode('utf-8')
        
        print(f"{method} {url}")
        print(f"状态码: {response.status}")
        print(f"响应: {result}")
        print("-" * 50)
        
        conn.close()
        return response.status == 200 or response.status == 201
        
    except Exception as e:
        print(f"错误: {e}")
        return False

def main():
    """主测试函数"""
    print("🚀 测试 Agent Session Server")
    print("=" * 60)
    
    # 测试健康检查
    print("1. 测试健康检查")
    test_endpoint("GET", "/health")
    
    # 测试创建会话
    print("2. 测试创建会话")
    test_endpoint("POST", "/api/v1/conversations", {"title": "测试会话"})
    
    # 测试列出会话
    print("3. 测试列出会话")
    test_endpoint("GET", "/api/v1/conversations")
    
    # 测试发送消息
    print("4. 测试发送消息")
    test_endpoint("POST", "/api/v1/conversations/1/messages", {"content": "今天北京的天气怎么样？"})
    
    # 测试获取消息
    print("5. 测试获取消息")
    test_endpoint("GET", "/api/v1/conversations/1/messages")
    
    print("=" * 60)
    print("🎉 测试完成！")
    print("📊 所有功能测试完毕")
    print("🔗 服务器地址: http://localhost:8000")

if __name__ == "__main__":
    main()