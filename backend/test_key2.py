import httpx
import asyncio

# 硬编码 key，排除任何配置文件问题
KEY = 'sk-dd31pFk0beGTWFeasld17K1CzmBmfHJT9gisz5XE6nK76geY'
BASE_URL = 'https://api.agnes-ai.com/api/v1'

async def main():
    url = f"{BASE_URL}/chat/completions"
    print(f"Key: {KEY}")
    print(f"URL: {url}")
    print(f"Key hex: {KEY.encode().hex()}")
    print(f"Key repr: {repr(KEY)}")
    print()

    headers = {
        'Authorization': f'Bearer {KEY}',
        'Content-Type': 'application/json'
    }
    data = {
        'model': 'agnes-2.0-flash',
        'messages': [{'role': 'user', 'content': 'hi'}],
        'max_tokens': 10
    }

    async with httpx.AsyncClient(timeout=30) as client:
        r = await client.post(url, headers=headers, json=data)
        print(f"Status: {r.status_code}")
        print(f"Headers sent: Authorization={headers['Authorization'][:20]}...")
        print(f"Body: {r.text}")

asyncio.run(main())
