import httpx
import asyncio

KEY = 'sk-dd31pFk0beGTWFeasld17K1CzmBmfHJT9gisz5XE6nK76geY'
BASE_URL = 'https://api.agnes-ai.com/api/v1'

async def main():
    url = f"{BASE_URL}/chat/completions"
    data = {'model': 'agnes-2.0-flash', 'messages': [{'role': 'user', 'content': 'hi'}], 'max_tokens': 10}

    async with httpx.AsyncClient(timeout=30) as client:
        # 尝试用 api_key query param
        params = {'api_key': KEY}
        r = await client.post(url, json=data, params=params)
        print(f"api_key as param: {r.status_code} - {r.text[:200]}")

asyncio.run(main())
