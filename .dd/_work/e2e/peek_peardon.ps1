$lines = Get-Content -LiteralPath "D:\project\OpenAPP\AIStudy\frontend\src\components\lesson\LearnDoneBar.vue" -Encoding UTF8 -TotalCount 70
$i = 0
foreach ($l in $lines) { $i++; if ($i -ge 10 -and $i -le 40) { "$i" + ": " + $l } }
