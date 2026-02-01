import json
import requests
from bs4 import BeautifulSoup
import concurrent.futures
from urllib.parse import urlparse, parse_qs, unquote
import time
import random

# 定义工具列表结构（供 Planner 参考）
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "使用搜索引擎查找互联网上的实时信息、新闻、百科知识等。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "需要搜索的关键词或问题"
                    }
                },
                "required": ["query"]
            }
        }
    }
]

def get_tools_description():
    """
    将工具列表转换为字符串描述，以便放入 Prompt 中
    """
    return json.dumps(TOOLS, ensure_ascii=False, indent=2)

def fetch_page_content(url):
    """
    抓取单个页面的标题和摘要
    """
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
        }
        response = requests.get(url, headers=headers, timeout=5)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # 获取标题
        title = soup.title.string if soup.title else "无标题"
        
        # 获取正文文本（简单清洗）
        # 移除 script 和 style 元素
        for script in soup(["script", "style", "nav", "footer", "header", "aside"]):
            script.decompose()
            
        text = soup.get_text(separator=' ', strip=True)
        # 截取前 800 个字符作为摘要
        summary = text[:800] + "..." if len(text) > 800 else text
        
        return {
            "title": title.strip(),
            "body": summary,
            "href": url
        }
    except Exception as e:
        # print(f"抓取页面失败 {url}: {e}")
        return None

def search_duckduckgo_html(query, max_results=3):
    """
    直接解析 DuckDuckGo HTML 页面，无需 API Key
    """
    url = "https://html.duckduckgo.com/html/"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
        "Referer": "https://html.duckduckgo.com/"
    }
    data = {"q": query}
    
    try:
        response = requests.post(url, data=data, headers=headers, timeout=10)
        response.raise_for_status()
        
        soup = BeautifulSoup(response.text, 'html.parser')
        results = []
        
        # 查找所有结果链接
        # DuckDuckGo HTML 版的结果通常在 div.result 中
        for result in soup.find_all('div', class_='result'):
            if len(results) >= max_results:
                break
                
            link_tag = result.find('a', class_='result__a')
            if not link_tag:
                continue
                
            href = link_tag.get('href')
            title = link_tag.get_text(strip=True)
            snippet_tag = result.find('a', class_='result__snippet')
            snippet = snippet_tag.get_text(strip=True) if snippet_tag else ""
            
            # 处理重定向链接
            # DuckDuckGo 链接通常是 /l/?kh=-1&uddg=...
            if '/l/?' in href:
                parsed = urlparse(href)
                qs = parse_qs(parsed.query)
                if 'uddg' in qs:
                    href = qs['uddg'][0]
            
            results.append({
                "title": title,
                "body": snippet, # 先用 snippet 占位
                "href": href
            })
            
        return results
    except Exception as e:
        print(f"DuckDuckGo 搜索失败: {e}")
        return []

def web_search(query: str, max_results: int = 3) -> str:
    """
    执行 Web 搜索：
    1. 使用 DuckDuckGo HTML 获取链接
    2. 并发抓取页面内容
    """
    try:
        # 1. 获取搜索结果链接
        search_results = search_duckduckgo_html(query, max_results=max_results)
        
        if not search_results:
            return "未找到相关结果。"

        urls = [res['href'] for res in search_results]
        final_results = []

        # 2. 并发抓取内容
        # 如果抓取失败，则回退使用搜索页面的 snippet
        with concurrent.futures.ThreadPoolExecutor(max_workers=max_results) as executor:
            future_to_index = {executor.submit(fetch_page_content, res['href']): i for i, res in enumerate(search_results)}
            
            for future in concurrent.futures.as_completed(future_to_index):
                index = future_to_index[future]
                original_res = search_results[index]
                
                try:
                    page_data = future.result()
                    if page_data:
                        final_results.append(page_data)
                    else:
                        # 抓取失败，使用原始 snippet
                        final_results.append(original_res)
                except Exception:
                    final_results.append(original_res)

        # 格式化结果
        formatted_results = ""
        for i, res in enumerate(final_results, 1):
            title = res.get('title', '无标题')
            body = res.get('body', '无内容')
            href = res.get('href', '')
            formatted_results += f"结果 {i}:\n标题: {title}\n内容: {body}\n链接: {href}\n\n"
            
        return formatted_results.strip()
        
    except Exception as e:
        return f"搜索出错: {str(e)}"
