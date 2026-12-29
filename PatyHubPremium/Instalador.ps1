#requires -Version 5.1
param([switch]$AutoInstall)
$ErrorActionPreference='Stop'
# Startup failures (before the form appears) are visible and also return nonzero.
trap {
    try {
        $failureDir=Join-Path $env:LOCALAPPDATA 'PatyHubPremium'
        [void][IO.Directory]::CreateDirectory($failureDir)
        Add-Content -LiteralPath (Join-Path $failureDir 'instalacao.log') -Value ('GUI_BOOT_ERROR: '+$_.Exception.GetType().Name) -Encoding UTF8
        $hostShell=New-Object -ComObject WScript.Shell
        [void]$hostShell.Popup('Falha ao abrir o instalador. Consulte instalacao.log na pasta PatyHubPremium.',0,'PatyHub Premium',48)
    } catch {}
    exit 1
}
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
$script:data=Join-Path $env:LOCALAPPDATA 'PatyHubPremium'
$script:app=Join-Path $env:LOCALAPPDATA 'Programs\PatyHubPremium'
$script:runtime=Join-Path $script:data 'runtime'
$script:browser=Join-Path $script:data 'browsers'
$script:log=Join-Path $script:data 'instalacao.log'
[void][IO.Directory]::CreateDirectory($script:data)
if ([IO.File]::Exists($script:log) -and (Get-Item -LiteralPath $script:log).Length -gt 65536) {
    Set-Content -LiteralPath $script:log -Value '' -Encoding UTF8
}
$form=New-Object Windows.Forms.Form
$form.Text='PatyHub Premium | Instalador'
$form.StartPosition='CenterScreen';$form.Size=New-Object Drawing.Size(660,580)
$form.FormBorderStyle='FixedDialog';$form.MaximizeBox=$false
$form.Font=New-Object Drawing.Font('Segoe UI',10)
$form.BackColor=[Drawing.Color]::FromArgb(245,248,253)
function Label($t,$x,$y,$w,$h){$v=New-Object Windows.Forms.Label;$v.Text=$t;$v.Location=New-Object Drawing.Point($x,$y);$v.Size=New-Object Drawing.Size($w,$h);return $v}
function Check($t,$x,$y){$v=New-Object Windows.Forms.CheckBox;$v.Text=$t;$v.Location=New-Object Drawing.Point($x,$y);$v.Size=New-Object Drawing.Size(610,30);$v.Checked=$true;return $v}
$title=Label 'PATYHUB PREMIUM' 25 19 600 40;$title.Font=New-Object Drawing.Font('Segoe UI Semibold',23)
$desc=Label "Instalação no teu perfil Windows, sem alterar dados existentes.`r`nPode baixar Python e componentes oficiais pela internet." 25 70 600 56
$desktop=Check 'Criar atalho na Área de Trabalho' 25 135
$menu=Check 'Criar atalho no Menu Iniciar' 25 167
$playwright=Check 'Instalar navegador IA (Playwright + Chromium; download maior)' 25 199
$launch=Check 'Abrir Central assim que terminar' 25 231
$ollama=Check 'Preparar IA local (Ollama: modelo ~1,3 GB + programa até 4 GB)' 25 263
$ollama.Checked=$true
$progress=New-Object Windows.Forms.ProgressBar;$progress.Location=New-Object Drawing.Point(25,297);$progress.Size=New-Object Drawing.Size(600,20)
$box=New-Object Windows.Forms.TextBox;$box.Multiline=$true;$box.ReadOnly=$true;$box.ScrollBars='Vertical';$box.Location=New-Object Drawing.Point(25,328);$box.Size=New-Object Drawing.Size(600,137)
$install=New-Object Windows.Forms.Button;$install.Text='Instalar agora';$install.Location=New-Object Drawing.Point(25,480);$install.Size=New-Object Drawing.Size(170,38)
$close=New-Object Windows.Forms.Button;$close.Text='Fechar';$close.Location=New-Object Drawing.Point(505,480);$close.Size=New-Object Drawing.Size(120,38)
$close.Add_Click({$form.Close()})
foreach($control in @($title,$desc,$desktop,$menu,$playwright,$launch,$ollama,$progress,$box,$install,$close)){$form.Controls.Add($control)}
$script:busy=$false
$script:exitCode=0
$form.Add_FormClosing({param($sender,$e) if($script:busy){$e.Cancel=$true}})
function Status([string]$Message,[int]$Percent=0) {
    $box.AppendText($Message+"`r`n");$progress.Value=$Percent
    Add-Content -LiteralPath $script:log -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss')+' | '+$Message) -Encoding UTF8
    [Windows.Forms.Application]::DoEvents()
}
# Use .NET directly: preserve process handle and exit code without Refresh.
function Quote-Native([string]$Value) {
    $escaped=[regex]::Replace($Value,'(\\*)"', '$1$1\"')
    $escaped=[regex]::Replace($escaped,'(\\+)$','$1$1')
    return ('"'+$escaped+'"')
}
function Invoke-Native([string]$Exe,[string[]]$Arguments,[int]$Seconds=120,[switch]$Capture) {
    $info=New-Object Diagnostics.ProcessStartInfo
    $info.FileName=$Exe
    $info.Arguments=(@($Arguments | ForEach-Object {Quote-Native $_}) -join ' ')
    $info.UseShellExecute=$false
    $info.CreateNoWindow=$true
    $info.RedirectStandardOutput=[bool]$Capture
    $info.RedirectStandardError=[bool]$Capture
    if($Capture){
        $info.StandardOutputEncoding=[Text.Encoding]::UTF8
        $info.StandardErrorEncoding=[Text.Encoding]::UTF8
    }
    $process=New-Object Diagnostics.Process
    $process.StartInfo=$info
    try{
        if(!$process.Start()){throw 'Não foi possível iniciar o processo local.'}
        if($Capture){$outTask=$process.StandardOutput.ReadToEndAsync();$errTask=$process.StandardError.ReadToEndAsync()}
        $watch=[Diagnostics.Stopwatch]::StartNew()
        while(!$process.WaitForExit(150)){
            [Windows.Forms.Application]::DoEvents()
            if($watch.Elapsed.TotalSeconds -ge $Seconds){
                try{$process.Kill();$process.WaitForExit()}catch{}
                throw 'Tempo limite do processo local.'
            }
        }
        $process.WaitForExit()
        $exitCode=[int]$process.ExitCode
        $lines=@()
        if($Capture){
            $stdout=$outTask.GetAwaiter().GetResult()
            [void]$errTask.GetAwaiter().GetResult()
            $lines=@($stdout -split '\r?\n' | Where-Object {$_ -ne ''})
        }
        return [pscustomobject]@{ExitCode=$exitCode;Lines=$lines}
    }finally{$process.Dispose()}
}
function Invoke-PythonProbe([string]$Exe,[string]$Code,[string[]]$Prefix=@(),[int]$Seconds=12) {
    if(!$Exe -or !(Test-Path -LiteralPath $Exe -PathType Leaf) -or $Exe -match '\\WindowsApps\\'){return $null}
    try{
        $result=Invoke-Native $Exe (@($Prefix)+@('-I','-X','utf8','-c',$Code)) $Seconds -Capture
        if($result.ExitCode -eq 0){return $result}
    }catch{}
    return $null
}
function Get-RuntimeCandidates {
    $result=@()
    # Prefer the runtime used by the installed Central, rather than an old
    # recovered default. Only extract a strictly validated directory name;
    # never execute the previous launcher or accept arbitrary paths.
    $marker=Join-Path $script:data 'runtime-current.txt'
    $launcher=Join-Path $script:app 'Abrir_PatyHub.cmd'
    if(Test-Path -LiteralPath $marker -PathType Leaf){
        $name=(Get-Content -LiteralPath $marker -Raw -ErrorAction SilentlyContinue)
        if($name -and $name.Trim() -match '^runtime(?:-[a-fA-F0-9]{32})?$'){$result+=@(Join-Path $script:data ($name.Trim()))}
    }
    if(Test-Path -LiteralPath $launcher -PathType Leaf){
        $old=(Get-Content -LiteralPath $launcher -Raw -ErrorAction SilentlyContinue)
        if($old -match 'PatyHubPremium\\(runtime(?:-[a-fA-F0-9]{32})?)\\Scripts\\python\.exe'){
            $result+=@(Join-Path $script:data $Matches[1])
        }
    }
    $result+=@($script:runtime)
    $other=@(Get-ChildItem -LiteralPath $script:data -Directory -ErrorAction SilentlyContinue |
        Where-Object {$_.Name -match '^runtime-[a-fA-F0-9]{32}$' -and !($_.Attributes -band [IO.FileAttributes]::ReparsePoint)} |
        Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 12)
    foreach($item in $other){$result+=@($item.FullName)}
    return @($result | Select-Object -Unique)
}
function Find-ExistingRuntime {
    foreach($runtime in @(Get-RuntimeCandidates)){
        if(!(Test-Path -LiteralPath $runtime -PathType Container) -or ((Get-Item -LiteralPath $runtime).Attributes -band [IO.FileAttributes]::ReparsePoint)){continue}
        $exe=Join-Path $runtime 'Scripts\python.exe'
        $gui=Join-Path $runtime 'Scripts\pythonw.exe'
        if(!(Test-Path -LiteralPath $gui -PathType Leaf)){continue}
        $probe=Invoke-PythonProbe $exe 'import sys,sqlite3,venv; print(sys.executable); print(sys.prefix); print(sys.base_prefix); print(sys._base_executable); sys.exit(0 if sys.version_info >= (3,11) else 1)'
        if($probe -and $probe.Lines.Count -eq 4 -and $probe.Lines[0] -ieq $exe -and $probe.Lines[1] -ieq $runtime -and $probe.Lines[1] -ine $probe.Lines[2]){
            return [pscustomobject]@{Runtime=$runtime;Python=$exe;Base=$probe.Lines[3]}
        }
    }
    return $null
}
function Find-Python {
    $candidates=@()
    $localPython=Join-Path $script:data 'python314\python.exe'
    $candidates+=@([pscustomobject]@{Exe=$localPython;Prefix=@()})
    # Recover the original base interpreter from our existing environment
    # configuration if an old venv is damaged but Python itself still works.
    foreach($runtime in @(Get-RuntimeCandidates)){
        if(!(Test-Path -LiteralPath $runtime -PathType Container) -or ((Get-Item -LiteralPath $runtime).Attributes -band [IO.FileAttributes]::ReparsePoint)){continue}
        $cfg=Join-Path $runtime 'pyvenv.cfg'
        if(!(Test-Path -LiteralPath $cfg -PathType Leaf)){continue}
        foreach($line in @(Get-Content -LiteralPath $cfg -ErrorAction SilentlyContinue)){
            if($line -match '^\s*(home|executable)\s*=\s*(.+?)\s*$'){
                $value=$Matches[2].Trim()
                if([IO.Path]::IsPathRooted($value)){
                    if($Matches[1] -eq 'home'){$value=Join-Path $value 'python.exe'}
                    if([IO.Path]::GetFileName($value) -ieq 'python.exe'){$candidates+=@([pscustomobject]@{Exe=$value;Prefix=@()})}
                }
            }
        }
    }
    foreach($base in @((Join-Path $env:LOCALAPPDATA 'Programs\Python'),$env:ProgramFiles,${env:ProgramFiles(x86)})){
        if(!$base){continue}
        foreach($v in @('315','314','313','312','311')){
            $candidates+=@([pscustomobject]@{Exe=(Join-Path $base "Python$v\python.exe");Prefix=@()})
        }
    }
    # Recover Python registered by official installers (PEP 514).
    foreach($key in @('HKCU:\Software\Python\PythonCore','HKLM:\Software\Python\PythonCore','HKLM:\Software\WOW6432Node\Python\PythonCore')){
        foreach($versionKey in @(Get-ChildItem -LiteralPath $key -ErrorAction SilentlyContinue)){
            $installKey=Join-Path $versionKey.PSPath 'InstallPath'
            try{
                $registered=Get-Item -LiteralPath $installKey -ErrorAction Stop
                $exe=$registered.GetValue('ExecutablePath')
                if(!$exe){$folder=$registered.GetValue('');if($folder){$exe=Join-Path $folder 'python.exe'}}
                if($exe -and [IO.Path]::IsPathRooted([string]$exe) -and [IO.Path]::GetFileName([string]$exe) -ieq 'python.exe'){
                    $candidates+=@([pscustomobject]@{Exe=[string]$exe;Prefix=@()})
                }
            }catch{}
        }
    }
    $py=Get-Command py.exe -ErrorAction SilentlyContinue
    if($py){$candidates+=@([pscustomobject]@{Exe=$py.Source;Prefix=@('-3')})}
    $p=Get-Command python.exe -ErrorAction SilentlyContinue
    if($p){$candidates+=@([pscustomobject]@{Exe=$p.Source;Prefix=@()})}
    $seen=@{}
    foreach($candidate in $candidates){
        if(!$candidate.Exe -or $seen.ContainsKey($candidate.Exe)){continue}
        $seen[$candidate.Exe]=$true
        $probe=Invoke-PythonProbe $candidate.Exe 'import sys,sqlite3,venv,ensurepip; print(sys._base_executable); sys.exit(0 if sys.version_info >= (3,11) else 1)' $candidate.Prefix
        if($probe -and $probe.Lines.Count -eq 1){
            $baseExe=[string]$probe.Lines[0]
            if([IO.Path]::IsPathRooted($baseExe) -and (Test-Path -LiteralPath $baseExe -PathType Leaf) -and $baseExe -notmatch '\\WindowsApps\\'){
                return $baseExe
            }
        }
    }
    return $null
}
function Run-Step([string]$Exe,[string[]]$Arguments,[string]$Name,[int]$Seconds=1800) {
    $result=Invoke-Native $Exe $Arguments $Seconds
    if($result.ExitCode -ne 0){
        $code=$result.ExitCode
        Add-Content -LiteralPath $script:log -Value ('PROCESSO_EXIT='+$code) -Encoding UTF8
        throw "$Name falhou (código $code)."
    }
}
# Optional Ollama setup. Official docs: https://docs.ollama.com/windows
# The official signed installer is not a PowerShell script and runs in this user's profile.
function Find-OllamaApp {
    $script:ollamaFoundUnverified=$false
    $bases=@((Join-Path $env:LOCALAPPDATA 'Programs\Ollama'),(Join-Path $env:LOCALAPPDATA 'Ollama'))
    if($env:ProgramFiles){$bases+=Join-Path $env:ProgramFiles 'Ollama'}
    foreach($base in $bases){
        foreach($name in @('ollama app.exe','ollama.exe')){
            $candidate=Join-Path $base $name
            if(Test-Path -LiteralPath $candidate -PathType Leaf){
                $sig=Get-AuthenticodeSignature -LiteralPath $candidate
                if($sig.Status -eq 'Valid' -and $sig.SignerCertificate -and $sig.SignerCertificate.Subject -match '(^|,\s*)O=Ollama Inc\.(,|$)'){return $candidate}
                $script:ollamaFoundUnverified=$true
            }
        }
    }
    return $null
}
function Start-OllamaLocal([string]$AppExe) {
    # Scope bind address to the launched process, not persistent Windows settings.
    $previous=$env:OLLAMA_HOST;$previousCloud=$env:OLLAMA_NO_CLOUD
    try {
        $env:OLLAMA_HOST='127.0.0.1:11434';$env:OLLAMA_NO_CLOUD='1'
        if([IO.Path]::GetFileName($AppExe) -ieq 'ollama.exe'){Start-Process -FilePath $AppExe -ArgumentList @('serve') -WindowStyle Hidden}
        else{Start-Process -FilePath $AppExe -ArgumentList @('--hide','--fast-startup') -WindowStyle Hidden}
    }finally{$env:OLLAMA_HOST=$previous;$env:OLLAMA_NO_CLOUD=$previousCloud}
}
function Invoke-OllamaHelper([string]$Venv,[string]$Mode,[int]$Seconds=60,[int]$Percent=95){
    if($Mode -notin @('--probe','--configure','--download')){throw 'Ação Ollama inválida.'}
    $stdout=Join-Path $script:data ('ollama-'+[Guid]::NewGuid().ToString('N')+'.out')
    $stderr=$stdout+'.err'
    $p=$null;$seen=0
    try {
        $p=Start-Process -FilePath $Venv -ArgumentList @('-X','utf8','-m','patyhub.ollama_setup',$Mode) -WorkingDirectory $script:app -RedirectStandardOutput $stdout -RedirectStandardError $stderr -PassThru -WindowStyle Hidden
        $watch=[Diagnostics.Stopwatch]::StartNew()
        do {
            if(Test-Path -LiteralPath $stdout){
                $lines=@(Get-Content -LiteralPath $stdout -Encoding UTF8 -ErrorAction SilentlyContinue)
                for($i=$seen;$i -lt $lines.Count;$i++){
                    $line=[string]$lines[$i]
                    if($line.StartsWith('Ollama:') -and $line.Length -le 240){Status $line $Percent}
                }
                $seen=$lines.Count
            }
            if($p.HasExited){break}
            if($watch.Elapsed.TotalSeconds -gt $Seconds){
                Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
                throw 'Tempo limite na preparação local do Ollama.'
            }
            Start-Sleep -Milliseconds 300
            [Windows.Forms.Application]::DoEvents()
            $p.Refresh()
        }while($true)
        $p.WaitForExit();$p.Refresh()
        if($null -eq $p.ExitCode){return 11}
        return [int]$p.ExitCode
    }finally{
        if($p -and !$p.HasExited){Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue}
        foreach($file in @($stdout,$stderr)){Remove-Item -LiteralPath $file -Force -ErrorAction SilentlyContinue}
    }
}
function Wait-OllamaLocal([string]$Venv){
    $watch=[Diagnostics.Stopwatch]::StartNew()
    do {
        $result=Invoke-OllamaHelper $Venv '--probe' 15 94
        if($result -eq 0 -or $result -eq 10){return $result}
        [Windows.Forms.Application]::DoEvents()
        Start-Sleep -Milliseconds 500
    }while($watch.Elapsed.TotalSeconds -lt 30)
    return 11
}
function Get-OllamaSetup([string]$Target) {
    # The official stable URL may redirect to official release storage. HTTPS
    # and valid exact Ollama Inc. Authenticode are required before execution.
    $request=[Net.HttpWebRequest]::Create('https://ollama.com/download/OllamaSetup.exe')
    $request.AllowAutoRedirect=$true;$request.MaximumAutomaticRedirections=5
    $request.Timeout=30000;$request.ReadWriteTimeout=30000
    $watch=[Diagnostics.Stopwatch]::StartNew();$response=$null;$stream=$null;$file=$null
    try {
        $response=$request.GetResponse()
        if($response.ResponseUri.Scheme -ne 'https'){throw 'Download do Ollama não protegido por HTTPS.'}
        $length=$response.ContentLength
        $max=4GB
        if($length -gt $max){throw 'Instalador Ollama excedeu o limite de tamanho.'}
        $stream=$response.GetResponseStream();$file=[IO.File]::Open($Target,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
        $buf=New-Object byte[] 65536
        $total=[long]0;$next=[long]0
        while(($read=$stream.Read($buf,0,$buf.Length)) -gt 0){
            $total+=$read
            if($total -gt $max -or $watch.Elapsed.TotalMinutes -gt 20){throw 'Download do Ollama excedeu o limite.'}
            $file.Write($buf,0,$read)
            if($total -ge $next){
                if($length -gt 0){Status ("Ollama: baixando instalador oficial ({0}%)..." -f [math]::Min(100,[math]::Floor(100*$total/$length))) 94}
                else{Status ("Ollama: {0} MiB baixados..." -f [math]::Round($total/1MB)) 94}
                $next=$total+64MB
            }
            [Windows.Forms.Application]::DoEvents()
        }
        if($total -eq 0 -or ($length -gt 0 -and $total -ne $length)){throw 'Download do Ollama incompleto.'}
    }finally{
        if($file){$file.Dispose()}
        if($stream){$stream.Dispose()}
        if($response){$response.Dispose()}
    }
    $sig=Get-AuthenticodeSignature -LiteralPath $Target
    if($sig.Status -ne 'Valid' -or !$sig.SignerCertificate -or $sig.SignerCertificate.Subject -notmatch '(^|,\s*)O=Ollama Inc\.(,|$)'){
        throw 'Assinatura digital do instalador Ollama não verificada.'
    }
}
function Install-OllamaLocal([string]$Venv,[bool]$AllowDownload=$false){
    # The base Central is already committed. Failure here is explicitly nonfatal.
    try {
        Status 'Verificando se o Ollama local já está disponível...' 93
        $probe=Invoke-OllamaHelper $Venv '--probe' 15 93
        $binary=Find-OllamaApp
        if($probe -eq 11 -and !$binary -and $script:ollamaFoundUnverified){Status 'Ollama encontrado, mas executável não verificado. Abra o Ollama pelo Menu Iniciar e use a Central.' 98;return}
        if($probe -eq 11 -and $binary -and $AllowDownload){
            Status 'Iniciando Ollama existente, sem novo download...' 94
            Start-OllamaLocal $binary
            $probe=Wait-OllamaLocal $Venv
            if($probe -eq 11){throw 'Ollama instalado, mas o serviço local não respondeu. Abra pelo menu Iniciar.'}
        }
        if($probe -notin @(0,10,11)){throw 'Não foi possível identificar o Ollama local.'}
        if($probe -eq 0){
            Status 'Aproveitando o modelo local existente...' 97
            $result=Invoke-OllamaHelper $Venv '--configure' 100 98
            if($result -ne 0){throw 'O modelo local existente não respondeu ao teste.'}
            return
        }
        # A caixa opcional, desmarcada por padrão, é a única autorização
        # de download. O instalador nunca faz um download grande não pedido.
        if(!$AllowDownload){
            Status 'Ollama opcional adiado. Prepare pela Central quando quiser.' 98
            return
        }
        $ram=$null
        try{$ram=(Get-CimInstance -ClassName Win32_ComputerSystem -OperationTimeoutSec 5).TotalPhysicalMemory}catch{}
        if($ram -and $ram -lt 4GB){throw 'Memória inferior a 4 GB; preparação local adiada para não sobrecarregar o Windows.'}
        if($probe -eq 11){
            $drive=[IO.DriveInfo]::new([IO.Path]::GetPathRoot($script:data))
            if($drive.AvailableFreeSpace -lt 8GB){throw 'Espaço insuficiente para instalar o Ollama; reserve 8 GB.'}
            $download=Join-Path $script:data ('OllamaSetup-'+[Guid]::NewGuid().ToString('N')+'.exe')
            $previous=$env:OLLAMA_HOST;$previousCloud=$env:OLLAMA_NO_CLOUD
            $proc=$null
            try {
                [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
                Status 'Ollama: baixando instalador oficial e verificando assinatura...' 94
                Get-OllamaSetup $download
                Status 'Ollama: assinatura digital verificada. Instalando no teu perfil...' 95
                $env:OLLAMA_HOST='127.0.0.1:11434';$env:OLLAMA_NO_CLOUD='1'
                $proc=Start-Process -FilePath $download -ArgumentList @('/VERYSILENT','/NORESTART','/SUPPRESSMSGBOXES') -PassThru -WindowStyle Hidden
                $watch=[Diagnostics.Stopwatch]::StartNew()
                while(!$proc.HasExited){
                    if($watch.Elapsed.TotalMinutes -gt 10){Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue;throw 'Tempo limite do instalador Ollama.'}
                    Start-Sleep -Milliseconds 250;[Windows.Forms.Application]::DoEvents();$proc.Refresh()
                }
                if($proc.ExitCode -ne 0){throw 'Instalação opcional do Ollama falhou.'}
            }finally{
                $env:OLLAMA_HOST=$previous;$env:OLLAMA_NO_CLOUD=$previousCloud
                Remove-Item -LiteralPath $download -Force -ErrorAction SilentlyContinue
            }
            $probe=Wait-OllamaLocal $Venv
            if($probe -eq 11){
                $binary=Find-OllamaApp
                if($binary){Start-OllamaLocal $binary;$probe=Wait-OllamaLocal $Venv}
            }
        }
        if($probe -notin @(0,10)){throw 'Ollama não respondeu na porta local 11434.'}
        if($probe -eq 10){
            Status 'Ollama: preparando modelo de IA local. O download pode demorar...' 96
            $result=Invoke-OllamaHelper $Venv '--download' 1900 97
        }else{
            $result=Invoke-OllamaHelper $Venv '--configure' 100 98
        }
        if($result -ne 0){throw 'Não foi possível confirmar o modelo Ollama. Abra o guia na Central.'}
    }catch{
        Status ('Ollama opcional pendente: '+$_.Exception.GetType().Name) 98
        [void][Windows.Forms.MessageBox]::Show($form,('PatyHub foi instalado. A configuração opcional do Ollama ficou pendente.'+"`r`n"+$_.Exception.Message+"`r`nUse o guia de provedores da Central para concluir."),'Ollama local',[Windows.Forms.MessageBoxButtons]::OK,[Windows.Forms.MessageBoxIcon]::Information)
    }
}
function Create-Shortcut([string]$Directory,[string]$Name,[string]$Target,[string]$Arguments=""){
    [void][IO.Directory]::CreateDirectory($Directory)
    $ws=New-Object -ComObject WScript.Shell
    $shortcut=$ws.CreateShortcut((Join-Path $Directory ($Name+'.lnk')))
    $shortcut.TargetPath=$Target;$shortcut.Arguments=$Arguments;$shortcut.WorkingDirectory=$script:app
    $shortcut.Description='PatyHub Premium - Central de agentes IA'
    $shortcut.IconLocation="$env:SystemRoot\System32\shell32.dll,14"
    $shortcut.Save()
}
$install.Add_Click({
    if($script:busy){return}
    $script:busy=$true;foreach($c in @($install,$close,$desktop,$menu,$playwright,$launch,$ollama)){$c.Enabled=$false}
    $stage=$null;$backup=$null;$committed=$false;$success=$false
    try{
        Status 'Verificando pacote e ambiente...' 5
        foreach($item in @('app.py','patyhub\engine.py','patyhub\server.py','web\index.html','web\app.js','web\ollama_inapp.js','patyhub\ollama_inapp.py','Iniciar.cmd')){
            if(!(Test-Path -LiteralPath (Join-Path $PSScriptRoot $item) -PathType Leaf)){throw 'Pacote incompleto: extraia todo o ZIP.'}
        }
        Status 'Procurando ambiente Python já instalado...' 8
        $existing=Find-ExistingRuntime
        $python=$null;$venv=$null
        if($existing){
            $script:runtime=$existing.Runtime;$venv=$existing.Python
            Status 'Ambiente existente encontrado. Reaproveitando Python e dependências...' 28
        }else{
            $python=Find-Python
        }
        if(!$venv -and !$python){
            Status 'Nenhum Python compatível respondeu aos testes locais. Baixando instalador oficial verificado...' 12
            # Release SHA-256 published at https://www.python.org/downloads/release/python-31411/
            $arch=$env:PROCESSOR_ARCHITEW6432
            if(!$arch){$arch=$env:PROCESSOR_ARCHITECTURE}
            switch($arch){
                'AMD64' {$filename='python-3.14.11-amd64.exe';$hash='6151191bc5710e215e92edd214056313415330105e563c8028b78054539dabae'}
                'ARM64' {$filename='python-3.14.11-arm64.exe';$hash='8cdefcf24ce2315a4c36d39a635fa89662d361abcf8a4f9409b45643d5e2742e'}
                'x86' {$filename='python-3.14.11.exe';$hash='b25337568e107d111c8129b66fb1fb2f264e45149dc4979da00c3212eb670577'}
                default {throw 'Arquitetura Windows não reconhecida.'}
            }
            $download=Join-Path $script:data ([Guid]::NewGuid().ToString('N')+'.exe')
            $pythonHome=Join-Path $script:data 'python314'
            try {
                [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
                Invoke-WebRequest -UseBasicParsing -Uri ('https://www.python.org/ftp/python/3.14.11/'+$filename) -OutFile $download -TimeoutSec 180
                if((Get-FileHash -LiteralPath $download -Algorithm SHA256).Hash.ToLowerInvariant() -ne $hash){throw 'Hash do instalador Python não corresponde ao oficial.'}
                $sig=Get-AuthenticodeSignature -LiteralPath $download
                if($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'Python Software Foundation'){throw 'Assinatura digital do instalador Python não verificada.'}
                Status 'Integridade e assinatura do Python verificadas. Instalando no perfil atual...' 20
                $installResult=Invoke-Native $download @('/quiet','InstallAllUsers=0','Include_launcher=0','Include_pip=1','Include_test=0','PrependPath=0',('TargetDir='+$pythonHome)) 900
                $python=Find-Python
                if(!$python){
                    $candidate=Join-Path $pythonHome 'python.exe'
                    if(Invoke-PythonProbe $candidate 'import sys,sqlite3,venv,ensurepip; sys.exit(0 if sys.version_info >= (3,11) else 1)'){$python=$candidate}
                }
                if(!$python){
                    Add-Content -LiteralPath $script:log -Value ('PYTHON_INSTALL_EXIT='+$installResult.ExitCode) -Encoding UTF8
                    throw ('Não foi possível localizar Python utilizável após o instalador (código '+$installResult.ExitCode+'). Os dados permanecem intactos.')
                }
                if($installResult.ExitCode -ne 0){Status ('Python existente recuperado; instalador retornou '+$installResult.ExitCode+'.') 25}
            } finally {if(Test-Path -LiteralPath $download){Remove-Item -LiteralPath $download -Force -ErrorAction SilentlyContinue}}
        }
        if(!$venv){
            Status 'Python compatível localizado. Preparando ambiente isolado...' 28
            # Never replace/move an existing environment. A broken one is
            # retained so the current installation can still be inspected.
            if(Test-Path -LiteralPath $script:runtime){$script:runtime=Join-Path $script:data ('runtime-'+[Guid]::NewGuid().ToString('N'))}
            $venv=Join-Path $script:runtime 'Scripts\python.exe'
            Run-Step $python @('-m','venv',$script:runtime) 'Ambiente Python'
            if(!(Invoke-PythonProbe $venv 'import sys,sqlite3,venv; sys.exit(0 if sys.version_info >= (3,11) else 1)')){throw 'Novo ambiente Python não respondeu ao teste.'}
        }
        if($playwright.Checked){
            $env:PLAYWRIGHT_BROWSERS_PATH=$script:browser
            # Required by the current browser operator. Do not reinstall a
            # package that already exposes the necessary API.
            $package=Invoke-PythonProbe $venv "from playwright.sync_api import BrowserContext; assert hasattr(BrowserContext,'route_web_socket')"
            if(!$package){
                Status 'Componente Playwright ausente ou incompatível. Instalando...' 43
                Run-Step $venv @('-m','pip','--isolated','install','--index-url','https://pypi.org/simple','--upgrade','playwright') 'Playwright'
            }else{Status 'Playwright já instalado e compatível. Reaproveitando...' 43}
            $chromium=Invoke-PythonProbe $venv 'from playwright.sync_api import sync_playwright; p=sync_playwright().start(); b=p.chromium.launch(headless=True,timeout=12000); b.close(); p.stop()' @() 25
            if(!$chromium){
                Status 'Chromium ausente ou não respondeu. Preparando componente...' 45
                Run-Step $venv @('-m','playwright','install','chromium') 'Chromium'
            }else{Status 'Chromium existente verificado. Nenhum novo download necessário.' 45}
        }
        try {
            $automation=Invoke-PythonProbe $venv 'import pywinauto,win32com.client'
            if(!$automation){
                Status 'Preparando controle de janelas compatíveis...' 59
                Run-Step $venv @('-m','pip','--isolated','install','--index-url','https://pypi.org/simple','pywinauto') 'Automação de janelas'
            }else{Status 'Controle de janelas existente. Reaproveitando...' 59}
        } catch {Status 'Controle extra de janelas indisponível; a Central seguirá instalada.' 62}
        $pythonw=Join-Path $script:runtime 'Scripts\pythonw.exe'
        if(!(Test-Path -LiteralPath $pythonw -PathType Leaf)){throw 'Python sem suporte a inicialização gráfica. Reinstale Python oficial.'}
        Status 'Conferindo componentes do Estúdio...' 64
        if(!(Invoke-PythonProbe $venv 'import reportlab,openpyxl,pptx')){
            try {Run-Step $venv @('-m','pip','--isolated','install','--index-url','https://pypi.org/simple','reportlab>=4.2,<5','openpyxl>=3.1,<4','python-pptx>=1,<2') 'Estúdio de documentos'}
            catch {Status 'Documentos avançados pendentes: a Central será instalada; consulte o guia.' 64}
        }
        if(!(Invoke-PythonProbe $venv 'import imageio_ffmpeg')){
            try {Run-Step $venv @('-m','pip','--isolated','install','--index-url','https://pypi.org/simple','imageio-ffmpeg>=0.5,<1') 'Vídeo local'}
            catch {Status 'Criação de vídeo pendente; demais recursos continuam disponíveis.' 64}
        }
        if(!(Invoke-PythonProbe $venv 'import aiortc,cryptography')){
            try {Run-Step $venv @('-m','pip','--isolated','install','--index-url','https://pypi.org/simple','aiortc>=1.10,<2','pyee>=13,<14','cryptography>=42') 'Vídeo privado e cofre'}
            catch {Status 'WebRTC/cofre opcional pendente; painel privado de tarefas continua disponível.' 64}
        }
        Status 'Encerrando a Central anterior, se estiver aberta...' 66
        Run-Step $venv @((Join-Path $PSScriptRoot 'app.py'),'--stop') 'Encerramento da Central anterior'
        Run-Step $venv @((Join-Path $PSScriptRoot 'patyhub\storage\backup.py'),$script:data) 'Backup SQLite verificado'
        Status 'Copiando componentes da Central...' 70
        $parent=[IO.Path]::GetDirectoryName($script:app);[void][IO.Directory]::CreateDirectory($parent)
        $stage=Join-Path $parent ('PatyHub-stage-'+[Guid]::NewGuid().ToString('N'))
        [void][IO.Directory]::CreateDirectory($stage)
        foreach($item in @('app.py','patyhub','web','tests','LEIA-ME.txt','COMECE_AQUI.txt','VALIDACAO.txt','NOVIDADES.txt','Iniciar.cmd','Iniciar.ps1','Diagnostico.cmd','Testar.cmd','Instalar_Navegador_IA.cmd','Instalador.ps1','INSTALAR.cmd')){
            Copy-Item -LiteralPath (Join-Path $PSScriptRoot $item) -Destination $stage -Recurse -Force
        }
        if(Test-Path -LiteralPath (Join-Path $PSScriptRoot 'COMPARATIVO_PROJETO.txt') -PathType Leaf){Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'COMPARATIVO_PROJETO.txt') -Destination $stage -Force}
        # Runtime is deliberately separate from staged app; no venv relocation.
        $runtimeName=Split-Path -Leaf $script:runtime
        $cmd="@echo off`r`nsetlocal`r`nset `"PLAYWRIGHT_BROWSERS_PATH=%LOCALAPPDATA%\PatyHubPremium\browsers`"`r`n`"%LOCALAPPDATA%\PatyHubPremium\$runtimeName\Scripts\python.exe`" -u `"%~dp0app.py`" %*`r`nif errorlevel 1 pause`r`n"
        [IO.File]::WriteAllText((Join-Path $stage 'Abrir_PatyHub.cmd'),$cmd,[Text.Encoding]::ASCII)
        [IO.File]::WriteAllText((Join-Path $stage 'Iniciar.cmd'),"@echo off`r`ncall `"%~dp0Abrir_PatyHub.cmd`" %*`r`n",[Text.Encoding]::ASCII)
        [IO.File]::WriteAllText((Join-Path $stage 'Diagnostico.cmd'),"@echo off`r`ncall `"%~dp0Abrir_PatyHub.cmd`" --check --no-browser`r`npause`r`n",[Text.Encoding]::ASCII)
        $testCmd="@echo off`r`ncd /d `"%~dp0`"`r`n`"%LOCALAPPDATA%\PatyHubPremium\$runtimeName\Scripts\python.exe`" -m unittest discover -s tests -v`r`npause`r`n"
        [IO.File]::WriteAllText((Join-Path $stage 'Testar.cmd'),$testCmd,[Text.Encoding]::ASCII)

        Status 'Verificando servidor, banco temporário e interface...' 83
        $checkArgs=@((Join-Path $stage 'app.py'),'--check','--no-browser')
        if($playwright.Checked){$checkArgs+= '--check-browser'}
        Run-Step $venv $checkArgs 'Verificação da Central'
        if(Test-Path -LiteralPath $script:app){
            $backup=Join-Path $parent ('PatyHub-anterior-'+[Guid]::NewGuid().ToString('N'))
            Move-Item -LiteralPath $script:app -Destination $backup
        }
        Move-Item -LiteralPath $stage -Destination $script:app;$stage=$null;$committed=$true
        Status 'Criando os atalhos escolhidos...' 91
        $entry=Join-Path $script:app 'app.py'
        $entryArgs='"'+$entry+'"'
        if($desktop.Checked){Create-Shortcut ([Environment]::GetFolderPath('DesktopDirectory')) 'PatyHub Premium' $pythonw $entryArgs}
        if($menu.Checked){
            Create-Shortcut ([Environment]::GetFolderPath('Programs')) 'PatyHub Premium' $pythonw $entryArgs
            Create-Shortcut ([Environment]::GetFolderPath('Programs')) 'Encerrar PatyHub Premium' $pythonw ($entryArgs+' --stop')
        }
        Install-OllamaLocal $venv $ollama.Checked
        Set-Content -LiteralPath (Join-Path $script:data 'runtime-current.txt') -Value $runtimeName -Encoding ASCII
        Status 'Instalação concluída. Central verificada localmente.' 100
        if($launch.Checked){Start-Process -FilePath $pythonw -ArgumentList $entryArgs}
        $script:exitCode=0
        $success=$true
    }catch{
        $script:exitCode=1
        if(!$committed -and $backup -and (Test-Path -LiteralPath $backup) -and !(Test-Path -LiteralPath $script:app)){
            Move-Item -LiteralPath $backup -Destination $script:app
        }
        # Only sanitized error class in persistent log; show detail in this local GUI.
        Status ('Instalação incompleta: '+$_.Exception.GetType().Name) $progress.Value
        $box.AppendText($_.Exception.Message+[Environment]::NewLine)
        [void][Windows.Forms.MessageBox]::Show($_.Exception.Message+"`r`nDados existentes preservados. Consulte instalacao.log na pasta de dados.",'PatyHub Premium')
    }finally{
        if($stage -and (Test-Path -LiteralPath $stage)){Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue}
        $script:busy=$false;foreach($c in @($install,$close,$desktop,$menu,$playwright,$launch,$ollama)){$c.Enabled=$true}
        if($AutoInstall -and $success){$form.Close()}
    }
})
try {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public class PatyInstallerWindow {
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd,int nCmdShow);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
}
'@
} catch {}
$script:installTimer=New-Object Windows.Forms.Timer
$script:installTimer.Interval=350
$script:installTimer.Add_Tick({
    $script:installTimer.Stop()
    $form.Refresh()
    $form.TopMost=$false
    if($AutoInstall -and !$script:busy){$install.PerformClick()}
})
$form.Add_Shown({
    # Ensure the actual progress form is visible first, even from a hidden-console host.
    $form.WindowState='Normal'
    $form.TopMost=$true
    try {
        [void][PatyInstallerWindow]::ShowWindow($form.Handle,5)
        [void][PatyInstallerWindow]::SetForegroundWindow($form.Handle)
    } catch {}
    $form.BringToFront()
    $form.Activate()
    $form.Refresh()
    [Windows.Forms.Application]::DoEvents()
    $script:installTimer.Start()
})

[void]$form.ShowDialog()
$script:installTimer.Dispose()
exit $script:exitCode
