' Launch GPU Monitor with no console window (for Startup folder).
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = "C:\Projects\PycharmProjects\gpu-monitor"
sh.Run """C:\Program Files\Python311\pythonw.exe"" -m gpu_monitor.main", 0, False
