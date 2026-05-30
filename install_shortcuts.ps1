# Creates Desktop + Start Menu shortcuts for GPU Monitor (windowless launch).
$proj   = "C:\Projects\PycharmProjects\gpu-monitor"
$pyw    = "C:\Program Files\Python311\pythonw.exe"
$icon   = "$proj\assets\gpu-monitor.ico"
$desktop = [Environment]::GetFolderPath("Desktop")
$startmenu = [Environment]::GetFolderPath("Programs")

function New-Shortcut($path) {
    $ws = New-Object -ComObject WScript.Shell
    $sc = $ws.CreateShortcut($path)
    $sc.TargetPath = $pyw
    $sc.Arguments = "-m gpu_monitor.main"
    $sc.WorkingDirectory = $proj
    $sc.IconLocation = $icon
    $sc.Description = "Lightweight GPU monitor widget"
    $sc.WindowStyle = 7
    $sc.Save()
    Write-Output "created $path"
}

New-Shortcut "$desktop\GPU Monitor.lnk"
New-Shortcut "$startmenu\GPU Monitor.lnk"
