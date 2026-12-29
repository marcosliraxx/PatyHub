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
$ollama=Check 'Instalar e configurar Ollama (IA local; baixa o que faltar)' 25 263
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
function Find-Python {
    $candidates=@()
    $localPython=Join-Path $script:data 'python314\python.exe'
    if(Test-Path -LiteralPath $localPython -PathType Leaf){$candidates+=@([pscustomobject]@{exe=$localPython;prefix=@()})}
    $py=Get-Command py.exe -ErrorAction SilentlyContinue
    if($py){$candidates+=@([pscustomobject]@{exe=$py.Source;prefix=@('-3')})}
    foreach($base in @((Join-Path $env:LOCALAPPDATA 'Programs\Python'),$env:ProgramFiles)){
        foreach($v in @('315','314','313','312','311')){
            $exe=Join-Path $base "Python$v\python.exe"
            if(Test-Path -LiteralPath $exe -PathType Leaf){$candidates+=@([pscustomobject]@{exe=$exe;prefix=@()})}
        }
    }
    $p=Get-Command python.exe -ErrorAction SilentlyContinue
    if($p -and $p.Source -notmatch '\\WindowsApps\\'){$candidates+=@([pscustomobject]@{exe=$p.Source;prefix=@()})}
    foreach($c in $candidates){
        try{
            $prefix=$c.prefix
            $result=& $c.exe @prefix -c 'import sys; sys.version_info >= (3,11) and print(sys.executable)' 2>$null
            if($LASTEXITCODE -eq 0 -and $result -and (Test-Path -LiteralPath ([string]$result[-1]) -PathType Leaf)){
                return [string]$result[-1]
            }
            # PowerShell can return a single string instead of an array.
            if($LASTEXITCODE -eq 0 -and $result -is [string] -and (Test-Path -LiteralPath $result -PathType Leaf)){return $result}
        }catch{}
    }
    return $null
}
function Run-Step([string]$Exe,[string[]]$Arguments,[string]$Name) {
    # Arguments here are fixed flags or absolute local paths, never AI-generated.
    $quoted=@($Arguments | ForEach-Object {'"'+($_ -replace '"','\"')+'"'})
    $p=Start-Process -FilePath $Exe -ArgumentList ($quoted -join ' ') -PassThru -WindowStyle Hidden
    while(!$p.HasExited){Start-Sleep -Milliseconds 150;[Windows.Forms.Application]::DoEvents();$p.Refresh()}
    if($p.ExitCode -ne 0){Add-Content -LiteralPath $script:log -Value ('PROCESSO_EXIT='+$p.ExitCode) -Encoding UTF8;throw "$Name falhou (código $($p.ExitCode))."}
}
# Optional Ollama setup. Official docs: https://docs.ollama.com/windows
# The official signed installer is not a PowerShell script and runs in this user's profile.
function Find-OllamaApp {
    $bases=@((Join-Path $env:LOCALAPPDATA 'Programs\Ollama'),(Join-Path $env:LOCALAPPDATA 'Ollama'))
    if($env:ProgramFiles){$bases+=Join-Path $env:ProgramFiles 'Ollama'}
    foreach($base in $bases){
        $candidate=Join-Path $base 'ollama app.exe'
        if(Test-Path -LiteralPath $candidate -PathType Leaf){return $candidate}
    }
    return $null
}
function Start-OllamaLocal([string]$AppExe) {
    # Scope bind address to the launched process, not persistent Windows settings.
    $previous=$env:OLLAMA_HOST
    try {
        $env:OLLAMA_HOST='127.0.0.1:11434'
        Start-Process -FilePath $AppExe -ArgumentList @('--hide','--fast-startup') -WindowStyle Hidden
    }finally{$env:OLLAMA_HOST=$previous}
}
function Invoke-OllamaHelper([string]$Venv,[string]$Mode,[int]$Seconds=60,[int]$Percent=95){
    if($Mode -notin @('--probe','--configure','--download')){throw 'Ação Ollama inválida.'}
    $stdout=Join-Path $script:data ('ollama-'+[Guid]::NewGuid().ToString('N')+'.out')
    $stderr=$stdout+'.err'
    $p=$null;$seen=0
    try {
        $p=Start-Process -FilePath $Venv -ArgumentList @('-X','utf8','-m','patyhub.ollama_setup',$Mode) -WorkingDirectory $script:app -RedirectStandardOutput $stdout -RedirectStandardError $stderr -PassThru -WindowStyle Hidden
        $null=$p.Handle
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
        return $p.ExitCode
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
function Install-OllamaLocal([string]$Venv){
    # The base Central is already committed. Failure here is explicitly nonfatal.
    try {
        Status 'Verificando se o Ollama local já está disponível...' 93
        $probe=Invoke-OllamaHelper $Venv '--probe' 15 93
        $binary=Find-OllamaApp
        if($probe -eq 11 -and $binary){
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
        # A caixa marcada na tela de instalação já é a autorização do download.
        $ram=$null
        try{$ram=(Get-CimInstance -ClassName Win32_ComputerSystem -OperationTimeoutSec 5).TotalPhysicalMemory}catch{}
        if($ram -and $ram -lt 4GB){throw 'Memória inferior a 4 GB; preparação local adiada para não sobrecarregar o Windows.'}
        if($probe -eq 11){
            $drive=[IO.DriveInfo]::new([IO.Path]::GetPathRoot($script:data))
            if($drive.AvailableFreeSpace -lt 8GB){throw 'Espaço insuficiente para instalar o Ollama; reserve 8 GB.'}
            $download=Join-Path $script:data ('OllamaSetup-'+[Guid]::NewGuid().ToString('N')+'.exe')
            $previous=$env:OLLAMA_HOST
            $proc=$null
            try {
                [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
                Status 'Ollama: baixando instalador oficial e verificando assinatura...' 94
                Get-OllamaSetup $download
                Status 'Ollama: assinatura digital verificada. Instalando no teu perfil...' 95
                $env:OLLAMA_HOST='127.0.0.1:11434'
                $proc=Start-Process -FilePath $download -ArgumentList @('/VERYSILENT','/NORESTART','/SUPPRESSMSGBOXES') -PassThru -WindowStyle Hidden
                $watch=[Diagnostics.Stopwatch]::StartNew()
                while(!$proc.HasExited){
                    if($watch.Elapsed.TotalMinutes -gt 10){Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue;throw 'Tempo limite do instalador Ollama.'}
                    Start-Sleep -Milliseconds 250;[Windows.Forms.Application]::DoEvents();$proc.Refresh()
                }
                if($proc.ExitCode -ne 0){throw 'Instalação opcional do Ollama falhou.'}
            }finally{
                $env:OLLAMA_HOST=$previous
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
        foreach($item in @('app.py','patyhub\engine.py','patyhub\server.py','web\index.html','web\app.js','Iniciar.cmd')){
            if(!(Test-Path -LiteralPath (Join-Path $PSScriptRoot $item) -PathType Leaf)){throw 'Pacote incompleto: extraia todo o ZIP.'}
        }
        # Atualização: reaproveita o ambiente que já funciona.
        $python=$null
        $current=Join-Path $script:runtime 'Scripts\python.exe'
        if(Test-Path -LiteralPath $current -PathType Leaf){
            try{& $current -c 'import sys,sqlite3; sys.exit(0 if sys.version_info >= (3,11) else 1)' 2>$null; if($LASTEXITCODE -eq 0){$python=$current}}catch{}
        }
        if(!$python){$python=Find-Python}
        if(!$python){
            Status 'Python ausente. Baixando instalador oficial verificado...' 12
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
                Run-Step $download @('/quiet','InstallAllUsers=0','Include_launcher=0','Include_pip=1','Include_test=0','PrependPath=0',('TargetDir='+$pythonHome)) 'Instalação Python'
                $python=Join-Path $pythonHome 'python.exe'
                if(!(Test-Path -LiteralPath $python -PathType Leaf)){throw 'Python não localizado após instalação.'}
            } finally {if(Test-Path -LiteralPath $download){Remove-Item -LiteralPath $download -Force -ErrorAction SilentlyContinue}}
        }
        Status 'Python compatível localizado. Preparando ambiente isolado...' 28
        $venv=Join-Path $script:runtime 'Scripts\python.exe'
        $valid=$false
        if(Test-Path -LiteralPath $venv){
            try{& $venv -c 'import sys,sqlite3; sys.exit(0 if sys.version_info >= (3,11) else 1)' 2>$null; $valid=$LASTEXITCODE -eq 0}catch{}
        }
        if(!$valid){
            if(Test-Path -LiteralPath $script:runtime){$script:runtime=Join-Path $script:data ('runtime-'+[Guid]::NewGuid().ToString('N'))}
            Run-Step $python @('-m','venv',$script:runtime) 'Ambiente Python'
            $venv=Join-Path $script:runtime 'Scripts\python.exe'
        }
        if($playwright.Checked){
            Status 'Instalando Playwright e Chromium. Aguarde o download...' 45
            $env:PLAYWRIGHT_BROWSERS_PATH=$script:browser
            Run-Step $venv @('-m','pip','--isolated','install','--index-url','https://pypi.org/simple','playwright') 'Playwright'
            Run-Step $venv @('-m','playwright','install','chromium') 'Chromium'
        }
        Status 'Preparando controle de janelas compatíveis...' 59
        # Não usar 2>$null aqui: no PowerShell 5.1 o erro do Python vira exceção e pulava a instalação.
        & $venv -c 'import importlib.util,sys; sys.exit(0 if importlib.util.find_spec(''pywinauto'') else 1)'
        if($LASTEXITCODE -ne 0){Run-Step $venv @('-m','pip','--isolated','install','--index-url','https://pypi.org/simple','pywinauto') 'Automação de janelas (pywinauto)'}
        Run-Step $venv @('-c','import pywinauto') 'Verificação do pywinauto'
        $pythonw=Join-Path $script:runtime 'Scripts\pythonw.exe'
        if(!(Test-Path -LiteralPath $pythonw -PathType Leaf)){throw 'Python sem suporte a inicialização gráfica. Reinstale Python oficial.'}
        Status 'Encerrando a Central anterior, se estiver aberta...' 66
        Run-Step $venv @((Join-Path $PSScriptRoot 'app.py'),'--stop') 'Encerramento da Central anterior'
        Status 'Copiando componentes da Central...' 70
        $parent=[IO.Path]::GetDirectoryName($script:app);[void][IO.Directory]::CreateDirectory($parent)
        $stage=Join-Path $parent ('PatyHub-stage-'+[Guid]::NewGuid().ToString('N'))
        [void][IO.Directory]::CreateDirectory($stage)
        foreach($item in @('app.py','patyhub','web','tests','LEIA-ME.txt','COMECE_AQUI.txt','VALIDACAO.txt','Iniciar.cmd','Iniciar.ps1','Diagnostico.cmd','Testar.cmd','Instalar_Navegador_IA.cmd','Instalador.ps1','INSTALAR.cmd')){
            Copy-Item -LiteralPath (Join-Path $PSScriptRoot $item) -Destination $stage -Recurse -Force
        }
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
        if($ollama.Checked){Install-OllamaLocal $venv}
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
