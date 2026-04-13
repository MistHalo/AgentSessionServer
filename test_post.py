#!/usr/bin/env python3
"""
测试POST请求的Python脚本
"""

import http.client
import json

def test_post(url, data):
    """测试POST请求"""
    try:
        conn = http.client.HTTPConnection("localhost", 8000)
        headers = {"Content-Type": "application/json"}
        body = json.dumps(data)
        
        print(f"发送POST请求到: {url}")
        print(f"数据: {data}")
        
        conn.request("POST", url, body, headers)
        response = conn.getresponse()
        
        print(f"状态码: {response.status}")
        print(f"状态: {response.reason}")
        
        data = response.read().decode('utf-8')
        print(f"响应: {data}")
        
        conn.close()
        return response.status
        
    except Exception as e:
        print(f"错误: {e}")
        return 0

def test_get(url):
    """测试GET请求"""
    try:
        conn = http.client.HTTPConnection("localhost", 8000)
        
        print(f"发送GET请求到: {url}")
        
        conn.request("GET", url)
        response = conn.getresponse()
        
        print(f"状态码: {response.status}")
        print(f"状态: {response.reason}")
        
        data = response.read().decode('utf-8')
        print(f"响应: {data}")
        
        conn.close()
        return response.status
        
    except Exception as e:
        print(f"错误: {e}")
        return 0

def main():
    """主测试函数"""
    print("测试POST请求")
    print("=" * 50)
    
    # 测试创建会话
    print("\n1. 测试创建会话")
    test_post("/api/v1/conversations", {"title": "测试会话"})
    
    # 测试发送消息
    print("\n2. 测试发送消息")
    test_post("/api/v1/conversations/1/messages", {"content": "今天北京的天气怎么样？"})
    
    # 测试获取消息
    print("\n3. 测试获取消息")
    test_get("/api/v1/conversations/1/messages")
    
    print("\n" + "=" * 50)
    print("测试完成！")

if __name__ == "__main__":
    main()