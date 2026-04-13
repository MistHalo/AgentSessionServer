#!/usr/bin/env python3
"""
简单测试脚本 - 验证 Agent Session Server 基本功能
"""

import http.client
import json

def test_health():
    """测试健康检查"""
    print("测试健康检查...")
    try:
        conn = http.client.HTTPConnection("localhost", 8000)
        conn.request("GET", "/health")
        response = conn.getresponse()
        data = response.read().decode('utf-8')
        print(f"状态码: {response.status}")
        print(f"响应: {data}")
        conn.close()
        return True
    except Exception as e:
        print(f"错误: {e}")
        return False

def test_create_conversation():
    """测试创建会话"""
    print("\n测试创建会话...")
    try:
        conn = http.client.HTTPConnection("localhost", 8000)
        body = json.dumps({"title": "测试会话"})
        headers = {"Content-Type": "application/json"}
        conn.request("POST", "/api/v1/conversations", body, headers)
        response = conn.getresponse()
        data = response.read().decode('utf-8')
        print(f"状态码: {response.status}")
        print(f"响应: {data}")
        conn.close()
        return True
    except Exception as e:
        print(f"错误: {e}")
        return False

def main():
    """主测试函数"""
    print("开始测试 Agent Session Server")
    print("=" * 50)
    
    # 测试健康检查
    if not test_health():
        print("服务器可能未启动")
        return
    
    # 测试创建会话
    test_create_conversation()
    
    print("\n" + "=" * 50)
    print("测试完成！")

if __name__ == "__main__":
    main()