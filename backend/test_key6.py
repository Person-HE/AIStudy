# 逐字节读取 .env 文件的 LLM_API_KEY 值
with open(r'd:\project\AIStudy\backend\.env', 'rb') as f:
    raw = f.read()

# 找到 LLM_API_KEY= 的位置
idx = raw.find(b'LLM_API_KEY=')
if idx != -1:
    line_start = raw.find(b'\n', idx)
    if line_start == -1:
        line_start = len(raw)
    line = raw[idx:line_start]
    print(f"Raw bytes: {line}")
    print(f"Hex: {line.hex()}")
    print(f"Decoded: {line.decode('utf-8')}")
    
    # 找到 key 部分
    eq_idx = line.index(b'=')
    key_bytes = line[eq_idx+1:]
    print(f"\nKey raw bytes: {key_bytes}")
    print(f"Key hex: {key_bytes.hex()}")
    key_str = key_bytes.decode('utf-8')
    print(f"Key: '{key_str}'")
    print(f"Length: {len(key_str)}")
    
    # 对比用户给的 key
    expected = 'sk-dd31pFk0beGTWFeasld17K1CzmBmfHJT9gisz5XE6nK76geY'
    print(f"\nExpected: '{expected}'")
    print(f"Expected length: {len(expected)}")
    print(f"\nMatch: {key_str == expected}")
else:
    print("LLM_API_KEY not found in .env")
