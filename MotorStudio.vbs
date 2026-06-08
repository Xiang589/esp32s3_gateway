Option Explicit

Dim shell
Dim fso
Dim root
Dim command
Dim exitCode
Dim logPath

Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

root = fso.GetParentFolderName(WScript.ScriptFullName)
logPath = root & "\tools\motor_studio\motor_studio_launcher.log"
command = "cmd.exe /d /c " & Chr(34) & Chr(34) & root & "\MotorStudio-Debug.cmd" & Chr(34) & " --hidden" & Chr(34)

exitCode = shell.Run(command, 0, True)
If exitCode <> 0 Then
    MsgBox "Motor Studio failed to start. See:" & vbCrLf & logPath, vbExclamation, "Motor Studio"
End If
