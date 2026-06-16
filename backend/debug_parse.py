import re

md = """# 深度学习入门

## 神经网络基础

神经网络是一种模仿人脑结构的计算模型。

### 感知机

感知机是最简单的神经网络。

### 反向传播

反向传播是训练神经网络的核心算法。

## 卷积神经网络

CNN专门用于处理图像数据。

### 卷积层

卷积层负责提取特征。

### 池化层

池化层负责降维。
"""

lines = md.split("\n")
nodes = []
current_h2 = None
current_h3 = None
content_buffer = []

def flush_content():
    global content_buffer
    text = "\n".join(content_buffer).strip()
    content_buffer = []
    return text

for i, line in enumerate(lines):
    h3_match = re.match(r"^###\s+(.+)$", line)
    h2_match = re.match(r"^##\s+(.+)$", line)
    h1_match = re.match(r"^#\s+(.+)$", line)

    if h1_match:
        continue

    if h2_match:
        text = flush_content()
        print(f"Line {i}: H2 '{h2_match.group(1)}' - flushing buffer: [{text[:60]}]")
        if current_h3 and text:
            current_h3["content"] = text
            current_h3 = None
        elif current_h2 and text:
            current_h2["content"] = text

        title = h2_match.group(1).strip()
        current_h2 = {"title": title, "content": "", "children": []}
        current_h3 = None
        nodes.append(current_h2)

    elif h3_match:
        text = flush_content()
        print(f"Line {i}: H3 '{h3_match.group(1)}' - flushing buffer: [{text[:60]}]")
        if current_h3 and text:
            current_h3["content"] = text

        title = h3_match.group(1).strip()
        current_h3 = {"title": title, "content": ""}
        if current_h2:
            current_h2["children"].append(current_h3)
        else:
            current_h2 = {"title": title, "content": "", "children": []}
            nodes.append(current_h2)
            current_h3 = None
    else:
        content_buffer.append(line)
        if line.strip():
            print(f"Line {i}: content -> buffer: [{line.strip()[:40]}]")

text = flush_content()
print(f"Final flush: [{text[:60]}]")
if current_h3 and text:
    current_h3["content"] = text
elif current_h2 and text:
    current_h2["content"] = text

print("\n=== RESULT ===")
for n in nodes:
    print(f"Node: {n['title']} -> content=[{n['content'][:60]}] children={len(n['children'])}")
    for c in n["children"]:
        print(f"  Child: {c['title']} -> content=[{c['content'][:60]}]")
