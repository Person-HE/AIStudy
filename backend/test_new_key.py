import httpx, asyncio

KEY = 'sk-8kSamVtiwJJDmbPxvKsYptqdEEfbDLXY2DkHrH5p5QcyVgZR'
URL = 'https://api.agnes-ai.com/api/v1/chat/completions'

async def main():
    headers = {'Authorization': f'Bearer {KEY}', 'Content-Type': 'application/json'}
    data = {'model': 'agnes-2.0-flash', 'messages': [{'role': 'user', 'content': 'hi'}], 'max_tokens': 10}
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(URL, headers=headers, json=data)
        print(f'Status: {r.status_code}')
        print(f'Body: {r.text[:400]}')

asyncio.run(main())
