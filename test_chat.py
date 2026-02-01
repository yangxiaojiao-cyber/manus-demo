import requests
import json
import sys

def simulate_chat():
    url = "http://localhost:8000/chat"
    payload = {"message": "帮我搜索一下深圳市今天的温度和湿度"}
    
    print(f"正在发送请求: {payload['message']}...\n")
    
    try:
        with requests.post(url, json=payload, stream=True) as response:
            response.raise_for_status()
            
            for line in response.iter_lines():
                if line:
                    decoded_line = line.decode('utf-8')
                    try:
                        data = json.loads(decoded_line)
                        event_type = data.get("type")
                        content = data.get("content")
                        
                        if event_type == "status":
                            print(f"[状态更新] {content}")
                        elif event_type == "todos":
                            print(f"\n[任务规划] Planner 生成了以下子任务:")
                            for i, todo in enumerate(content):
                                print(f"  {i+1}. {todo}")
                            print("-" * 30)
                        elif event_type == "step_start":
                            index = data.get("index")
                            print(f"[开始执行] 子任务 {index + 1}...")
                        elif event_type == "step_finish":
                            index = data.get("index")
                            print(f"[执行完成] 子任务 {index + 1} √")
                        elif event_type == "answer":
                            print(f"\n{'='*10} 最终回答 {'='*10}\n")
                            print(content)
                            print(f"\n{'='*30}\n")
                        elif event_type == "error":
                            print(f"[错误] {content}")
                            
                    except json.JSONDecodeError:
                        print(f"[原始数据] {decoded_line}")
                        
    except Exception as e:
        print(f"请求失败: {e}")

if __name__ == "__main__":
    simulate_chat()
