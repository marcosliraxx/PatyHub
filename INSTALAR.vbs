Option Explicit
Dim shell, fso, base, script, command, ps, dataDir, logPath, rc, errCode
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
script = fso.BuildPath(base, "PatyHubPremium\Instalador.ps1")
dataDir = shell.ExpandEnvironmentStrings("%LOCALAPPDATA%") & "\PatyHubPremium"
logPath = dataDir & "\launcher.log"
On Error Resume Next
If Not fso.FolderExists(dataDir) Then fso.CreateFolder dataDir
On Error GoTo 0
Sub LogLine(message)
    Dim out
    On Error Resume Next
    Set out = fso.OpenTextFile(logPath, 8, True)
    If Err.Number = 0 Then
        out.WriteLine Now & " | " & message
        out.Close
    End If
    Err.Clear
    On Error GoTo 0
End Sub
LogLine "INSTALADOR INICIADO"
If Not fso.FileExists(script) Then
    LogLine "PACOTE INCOMPLETO"
    MsgBox "Extraia todo o ZIP antes de instalar.", 48, "PatyHub Premium"
    WScript.Quit 2
End If
ps = shell.ExpandEnvironmentStrings("%SystemRoot%") & "\System32\WindowsPowerShell\v1.0\powershell.exe"
If Not fso.FileExists(ps) Then
    LogLine "POWERSHELL AUSENTE"
    MsgBox "Windows PowerShell nao encontrado. Abra a pasta PatyHubPremium e execute INSTALAR.cmd.", 48, "PatyHub Premium"
    WScript.Quit 3
End If
' SW_SHOWNORMAL applies to the new process; PowerShell hides only its console.
' Wait for installation to finish, so startup errors are never silently ignored.
command = """" & ps & """ -NoLogo -NoProfile -WindowStyle Hidden -STA -ExecutionPolicy Bypass -File """ & script & """ -AutoInstall"
On Error Resume Next
Err.Clear
rc = shell.Run(command, 1, True)
errCode = Err.Number
On Error GoTo 0
If errCode <> 0 Then
    LogLine "FALHA AO ABRIR GUI: " & errCode
    MsgBox "Nao foi possivel abrir o instalador. Consulte launcher.log na pasta de dados do PatyHubPremium.", 48, "PatyHub Premium"
    WScript.Quit 1
End If
LogLine "INSTALADOR EXIT=" & rc
If rc <> 0 Then
    MsgBox "A instalacao nao concluiu (codigo " & rc & "). Consulte launcher.log e instalacao.log na pasta de dados do PatyHubPremium.", 48, "PatyHub Premium"
End If
WScript.Quit rc
