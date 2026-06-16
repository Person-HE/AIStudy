from openai import OpenAI
import httpx

KEY = 'sk-dd31pFk0beGTWFeasld17K1CzmBmfHJT9gisz5XE6nK76geY'

# 尝试不同的 base_url
urls = [
    'https://api.agnes-ai.com/api/v1',
    'https://api.agnes-ai.com/v1',
]

# 尝试不同的 model names
models = [
    'agnes-2.0-flash',
    'Agnes-2.0-Flash',
    'agnes-2.0',
    'agnes-1.5-flash',
    'agnes-flash',
]

async def test():
    async with httpx.AsyncClient(timeout=15) as c:
        for base_url in urls:
            for model in models:
                url = f"{base_url.rstrip('/')}/chat/completions"
                headers = {'Authorization': f'Bearer {KEY}', 'Content-Type': 'application/json'}
                data = {'model': model, 'messages': [{'role': 'user', 'content': 'hi'}], 'max_tokens': 10}
                try:
                    r = await c.post(url, headers=headers, json=data)
                    if r.status_code != 401:
                        print(f"FOUND: {url} model={model} status={r.status_code}")
                        print(f"  Body: {r.text[:200]}")
                except Exception as e:
                    print(f"ERR: {url} model={model}: {e}")
    print("Done trying all combinations.")

import asyncio
asyncio.run(test())
