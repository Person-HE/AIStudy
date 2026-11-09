# 临时脚本：列出后端全部路由（UTF-8 输出，规避 PowerShell 引号问题）
import glob
import re
import io

rows = []
for p in glob.glob(r"D:\project\OpenAPP\AIStudy\backend\app\modules\*\router.py"):
    txt = io.open(p, encoding="utf-8").read()
    for m in re.finditer(r'@router\.(get|post)\("([^"]+)"', txt):
        rows.append(m.group(1).upper() + " " + m.group(2))

out = io.open(r"D:\project\OpenAPP\AIStudy\.dd\_work\ux\routes.txt", "w", encoding="utf-8")
out.write("\n".join(sorted(rows)))
out.close()
print(len(rows))
