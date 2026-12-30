' Jasbee Classes Silent Desktop Launcher for Windows
' Launches the system in the background and opens your web browser.

Set WshShell = CreateObject("WScript.Shell")
Set FSO = CreateObject("Scripting.FileSystemObject")

strScriptDir = FSO.GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = strScriptDir

' 1. Check if environment is set up. If not, run one-time setup automatically
If Not FSO.FileExists(strScriptDir & "\.venv\Scripts\python.exe") And Not FSO.FileExists(strScriptDir & "\venv\Scripts\python.exe") Then
    WshShell.Run "cmd.exe /c """ & strScriptDir & "\setup_new_machine.bat""", 1, True
End If

' 2. Determine Python executable
strPython = "pythonw.exe"
If FSO.FileExists(strScriptDir & "\.venv\Scripts\pythonw.exe") Then
    strPython = """" & strScriptDir & "\.venv\Scripts\pythonw.exe"""
ElseIf FSO.FileExists(strScriptDir & "\venv\Scripts\pythonw.exe") Then
    strPython = """" & strScriptDir & "\venv\Scripts\pythonw.exe"""
ElseIf FSO.FileExists(strScriptDir & "\.venv\Scripts\python.exe") Then
    strPython = """" & strScriptDir & "\.venv\Scripts\python.exe"""
ElseIf FSO.FileExists(strScriptDir & "\venv\Scripts\python.exe") Then
    strPython = """" & strScriptDir & "\venv\Scripts\python.exe"""
End If

' 3. Ensure storage directories exist
If Not FSO.FolderExists(strScriptDir & "\backups") Then FSO.CreateFolder(strScriptDir & "\backups")
If Not FSO.FolderExists(strScriptDir & "\media") Then FSO.CreateFolder(strScriptDir & "\media")
If Not FSO.FolderExists(strScriptDir & "\logs") Then FSO.CreateFolder(strScriptDir & "\logs")
If Not FSO.FolderExists(strScriptDir & "\exports") Then FSO.CreateFolder(strScriptDir & "\exports")

' 4. Launch server in background
WshShell.Run strPython & " """ & strScriptDir & "\run_waitress.py""", 0, False

' 5. Wait 3 seconds for server initialization and open browser
WScript.Sleep 3000
WshShell.Run "http://127.0.0.1:8000/"
