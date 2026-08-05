' Launch VRAMHog with no console window.
'
' Self-locating: the working directory is taken from this script's own folder,
' so a copy placed in the Startup folder will NOT work -- put a shortcut to this
' file there instead (or just use "Start with Windows" in the tray menu).

Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")

root = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = root

' Resolve pythonw.exe from PATH; %COMSPEC% handles the lookup for us.
sh.Run "pythonw.exe -m vramhog.main", 0, False
