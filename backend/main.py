import os
import json
import asyncio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import uvicorn
from openai import OpenAI
from dotenv import load_dotenv
from prompts import PLANNER_PROMPT, EXECUTOR_PROMPT, VERIFY_PROMPT
from tools import web_search

# 加载环境变量
load_dotenv()

app = FastAPI()

# 配置 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 初始化 DeepSeek 客户端
api_key = os.getenv("DEEPSEEK_API_KEY")
client = OpenAI(
    api_key=api_key,
    base_url="https://api.deepseek.com"
)

class MessageRequest(BaseModel):
    message: str

def call_deepseek(prompt, user_content):
    """调用 DeepSeek 模型的辅助函数"""
    try:
        response = client.chat.completions.create(
            model="deepseek-reasoner",
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": user_content}
            ]
        )
        return response.choices[0].message.content, response.choices[0].message.reasoning_content
    except Exception as e:
        print(f"DeepSeek 调用失败: {e}")
        return None, None

def clean_json_string(s):
    """清理 Markdown 标记，提取 JSON 字符串"""
    s = s.strip()
    if s.startswith("```json"):
        s = s[7:]
    if s.startswith("```"):
        s = s[3:]
    if s.endswith("```"):
        s = s[:-3]
    return s.strip()

async def chat_generator(user_message: str):
    """生成器函数，处理整个对话流程并流式返回"""
    
    # 1. Planner 阶段
    yield json.dumps({"type": "status", "content": "正在规划任务..."}) + "\n"
    
    print(f"\n=== Planner 阶段: {user_message} ===")
    plan_content, plan_reasoning = call_deepseek(PLANNER_PROMPT, user_message)
    
    if not plan_content:
        yield json.dumps({"type": "error", "content": "Planner 生成失败"}) + "\n"
        return

    print(f"Planner 推理: {plan_reasoning}")
    print(f"Planner 结果: {plan_content}")

    try:
        # 解析 Planner 返回的 JSON 列表
        todos = json.loads(clean_json_string(plan_content))
        if not isinstance(todos, list):
            raise ValueError("Planner output is not a list")
    except Exception as e:
        print(f"解析 Planner 结果失败: {e}")
        # 降级处理
        todos = [user_message]

    # 发送 Todo 列表给前端
    yield json.dumps({"type": "todos", "content": todos}) + "\n"

    # 2. Executor 阶段
    final_context = [] # 用于收集执行结果，供最后生成回答
    
    for i, todo in enumerate(todos):
        print(f"\n>>> 执行子任务 [{i+1}/{len(todos)}]: {todo}")
        
        # 通知前端开始执行该任务
        yield json.dumps({"type": "step_start", "index": i}) + "\n"
        
        # 调用 Executor 分析
        exec_content, exec_reasoning = call_deepseek(EXECUTOR_PROMPT, todo)
        
        print(f"Executor 推理: {exec_reasoning}")
        print(f"Executor 结果: {exec_content}")
        
        tool_result = "无需工具调用"
        
        try:
            exec_plan = json.loads(clean_json_string(exec_content))
            tool_name = exec_plan.get("tool")
            tool_args = exec_plan.get("args", {})
            
            if tool_name == "web_search":
                query = tool_args.get("query", "")
                if query:
                    # 真实调用工具
                    print(f"[工具执行] web_search: {query}")
                    search_res = web_search(query)
                    tool_result = f"搜索结果:\n{search_res}"
                    print(f"[工具结果] {len(search_res)} chars")
                else:
                    tool_result = "工具调用参数缺失"
            else:
                print("*** 逻辑处理步骤，跳过工具调用 ***")
                tool_result = "逻辑分析完成"
                
        except Exception as e:
            print(f"Executor 执行出错: {e}")
            tool_result = f"执行出错: {str(e)}"

        final_context.append(f"任务: {todo}\n结果: {tool_result}")
        
        # 通知前端该任务完成
        yield json.dumps({"type": "step_finish", "index": i}) + "\n"

    # 3. 最终回复生成阶段 (Draft Answer)
    yield json.dumps({"type": "status", "content": "正在整理初步回答..."}) + "\n"
    
    final_prompt = f"""
    用户问题: {user_message}
    
    任务执行记录:
    {json.dumps(final_context, ensure_ascii=False, indent=2)}
    
    请根据以上执行记录，回答用户的问题。如果执行记录中有搜索结果，请引用相关信息。
    """

    print(f"\n=== 生成初步回答 (Draft Answer) ===")
    print(f"输入给模型的 Prompt (包含 Executor 结果):")
    print("-" * 20)
    print(final_prompt)
    print("-" * 20)
    
    draft_answer, _ = call_deepseek("你是一个助手，请根据提供的任务执行记录回答用户问题。", final_prompt)
    
    if not draft_answer:
        draft_answer = "抱歉，生成初步回答时出现问题。"

    # 4. Verify 阶段
    yield json.dumps({"type": "status", "content": "正在进行最终校验..."}) + "\n"

    verify_input = f"""
    原始问题: {user_message}

    执行过程上下文 (Context):
    {json.dumps(final_context, ensure_ascii=False, indent=2)}

    初步回答 (Draft Answer):
    {draft_answer}
    """

    print(f"\n=== Verify 阶段 ===")
    verified_answer, verify_reasoning = call_deepseek(VERIFY_PROMPT, verify_input)

    print(f"Verifier 推理: {verify_reasoning}")
    print(f"Verifier 最终结果: {verified_answer}")

    if not verified_answer:
        verified_answer = draft_answer # 降级使用初步回答

    # 发送最终回复
    yield json.dumps({"type": "answer", "content": verified_answer}) + "\n"


@app.post("/chat")
async def chat(request: MessageRequest):
    return StreamingResponse(chat_generator(request.message), media_type="application/x-ndjson")

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
