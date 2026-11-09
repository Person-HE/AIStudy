import json
d = json.load(open(r"D:\project\OpenAPP\AIStudy\backend\cov.json", encoding="utf-8"))
targets = ["kbs" + chr(92) + "router", "check" + chr(92) + "router", "data" + chr(92) + "service", "core" + chr(92) + "webpush", "check" + chr(92) + "complete", "ai_core" + chr(92) + "llm", "ai_core" + chr(92) + "schema"]
for f, v in d["files"].items():
    if any(t.lower() in f.lower() for t in targets):
        print("==", f, "missing:", sorted(v["missing_lines"])[:60])
