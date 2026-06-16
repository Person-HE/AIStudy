from openai import OpenAI

client = OpenAI(
    api_key='sk-dd31pFk0beGTWFeasld17K1CzmBmfHJT9gisz5XE6nK76geY',
    base_url='https://api.agnes-ai.com/api/v1'
)

try:
    res = client.chat.completions.create(
        model='agnes-2.0-flash',
        messages=[{'role': 'user', 'content': 'hi'}],
        max_tokens=10
    )
    print('SUCCESS!')
    print(res.choices[0].message.content)
except Exception as e:
    print(f'ERROR: {type(e).__name__}: {e}')
