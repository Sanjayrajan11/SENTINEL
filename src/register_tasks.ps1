# Registers SENTINEL scheduled tasks (current user, only while logged on). Does not touch any IPM task.
# Ingestion every 15 min at :13 :28 :43 :58 (IPM tasks run at :06/:21/:36/:51 and :09:30 hourly, so no overlap).
# Watchdog hourly at HH:50:30: runs ingest if the last successful run is older than 45 min.
$py = 'D:\sentinel\.venv\Scripts\pythonw.exe'
$set = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 12) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$now = Get-Date
$next = $now.Date.AddHours($now.Hour).AddMinutes(13); while($next -le $now.AddMinutes(1)){ $next = $next.AddMinutes(15) }
$t1 = New-ScheduledTaskTrigger -Once -At $next -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Days 3650)
$a1 = New-ScheduledTaskAction -Execute $py -Argument 'D:\sentinel\src\ingest.py' -WorkingDirectory 'D:\sentinel\src'
Register-ScheduledTask -TaskName 'SENTINEL Ingestion' -Action $a1 -Trigger $t1 -Settings $set -Description 'SENTINEL Module A ingestion (15 min)' -Force | Out-Null
$w = $now.Date.AddHours($now.Hour).AddMinutes(50).AddSeconds(30); if($w -le $now){ $w = $w.AddHours(1) }
$t2 = New-ScheduledTaskTrigger -Once -At $w -RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration (New-TimeSpan -Days 3650)
$a2 = New-ScheduledTaskAction -Execute $py -Argument 'D:\sentinel\src\watchdog.py' -WorkingDirectory 'D:\sentinel\src'
Register-ScheduledTask -TaskName 'SENTINEL Watchdog' -Action $a2 -Trigger $t2 -Settings $set -Description 'SENTINEL watchdog (hourly)' -Force | Out-Null
Get-ScheduledTask -TaskName 'SENTINEL*' | Get-ScheduledTaskInfo | Select-Object TaskName, NextRunTime | Format-Table -AutoSize
