Option Explicit
Dim shell, fso, root, scriptName, command, exitCode
If WScript.Arguments.Count < 1 Or WScript.Arguments.Count > 2 Then WScript.Quit 2
If WScript.Arguments.Count = 2 Then
    If WScript.Arguments(1) <> "--probe" Then WScript.Quit 2
End If
scriptName = WScript.Arguments(0)
Select Case scriptName
    Case "run_scheduled_scan.ps1", "run_scheduled_chancellor.ps1", "run_scheduled_activation.ps1", "run_scheduled_upstream.ps1"
    Case Else
        WScript.Quit 2
End Select
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
root = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
shell.CurrentDirectory = root
command = """" & shell.ExpandEnvironmentStrings("%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe") & """ -NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File """ & root & "\" & scriptName & """"
If WScript.Arguments.Count = 2 Then command = command & " -Probe"
exitCode = shell.Run(command, 0, True)
WScript.Quit exitCode
