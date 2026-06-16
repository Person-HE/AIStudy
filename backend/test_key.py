import httpx, json, asyncio

key = 'sk-dd31pFk0beGTWFeasld17K1CzmBmfHJT9gisz5XE6nK76geY'
url = 'https://api.agnes-ai.com/api/v1/chat/completions'

print(f"Key length: {len(key)}")
print(f"Key starts with sk-: {key.startswith('sk-')}")

async def test():
    for trail_slash in [False, True]:
        test_url = url.rstrip('/') + ('/' if trail_slash else '')
        print(f"\nTesting URL: {test_url}")
        headers = {
            'Authorization': f'Bearer {key}',
            'Content-Type': 'application/json'
        }
        data = {
            'model': 'agnes-2.0-flash',
            'messages': [{'role': 'user', 'content': 'hi'}],
            'max_tokens': 10
        }
        try:
            async with httpx.AsyncClient(timeout=30) as c:
                r = await c.post(test_url, headers=headers, json=data)
                print(f"  Status: {r.status_code}")
                print(f"  Body: {r.text[:400]}")
                if r.status_code == 200:
                    print("\n  >>> KEY IS VALID! Response:", r.json().get('choices', [{}])[0].get('message', {}).get('content', ''))
                    return True
        except Exception as e:
            print(f"  Error: {e}")
    return False

ok = asyncio.run(test())
if not ok:
    print("\n  KEY IS STILL INVALID. Please re-register at https://api.agnes-ai.com")
