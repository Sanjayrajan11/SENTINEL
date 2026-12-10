# Registers 'SENTINEL Engine' (current user): recomputes the engine snapshot (twin, blast radius, scores, decisions, SLA) every
# 15 minutes at :03 :18 :33 :48 - after SENTINEL ingestion (:13/:28/:43/:58) finishes and clear of the India Procurement tasks
# (:06/:21/:36/:51, :09:30). Power BI live pages read the newest snapshot. Does not touch any other task.
$py = 'D:\sentinel\.venv\Scripts\pythonw.exe'
$set = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$now = Get-Date; $next = $now.Date.AddHours($now.Hour).AddMinutes(3); while($next -le $now.AddMinutes(1)){ $next = $next.AddMinutes(15) }
$t = New-ScheduledTaskTrigger -Once -At $next -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Days 3650)
$a = New-ScheduledTaskAction -Execute $py -Argument 'D:\sentinel\src\engine.py --run' -WorkingDirectory 'D:\sentinel\src'
Register-ScheduledTask -TaskName 'SENTINEL Engine' -Action $a -Trigger $t -Settings $set -Description 'SENTINEL engine snapshot (15 min)' -Force | Out-Null
Get-ScheduledTask -TaskName 'SENTINEL*' | Get-ScheduledTaskInfo | Select-Object TaskName, NextRunTime | Format-Table -AutoSize
