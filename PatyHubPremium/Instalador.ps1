#requires -Version 5.1
param([switch]$AutoInstall,[switch]$RegisterUninstall,[switch]$Uninstall,[switch]$UninstallDryRun)
$ErrorActionPreference='Stop'
# Desinstalação por usuário, registrada em Aplicativos Instalados do Windows.
# Estes caminhos são fixos; nenhuma opção permite escolher outro diretório.
function Get-UninstallPaths {
    $local=[IO.Path]::GetFullPath([Environment]::GetFolderPath('LocalApplicationData'))
    $data=Join-Path $local 'PatyHubPremium'
    $app=Join-Path $local 'Programs\PatyHubPremium'
    return [pscustomobject]@{Local=$local;Data=$data;App=$app;
        Script=(Join-Path $data 'desinstalador.ps1');Inventory=(Join-Path $data 'app-owned-files.json');
        Registry='HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\PatyHubPremium';
        Startup='HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'}
}
function Assert-PlainUninstallPath([string]$Path) {
    # Não segue junctions, links simbólicos ou reparse points, inclusive pais.
    $full=[IO.Path]::GetFullPath($Path)
    $cursor=$full
    while($cursor){
        $entry=Get-Item -LiteralPath $cursor -Force -ErrorAction SilentlyContinue
        if($entry -and ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint)){
            throw 'Local da desinstalação contém um link ou redirecionamento. Nada será removido por esse caminho.'
        }
        $parent=[IO.Path]::GetDirectoryName($cursor)
        if(!$parent -or $parent -eq $cursor){break};$cursor=$parent
    }
}
function Get-OwnedRelativePath([string]$Relative) {
    if(!$Relative -or $Relative.Length -gt 260 -or $Relative -match '[/\x00-\x1f:]' -or
       $Relative -notmatch '^[A-Za-z0-9_][A-Za-z0-9_.-]*(?:\\[A-Za-z0-9_][A-Za-z0-9_.-]*)*$'){return $false}
    foreach($part in $Relative.Split('\')){
        if($part.EndsWith('.') -or $part -match '^(?i:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)'){return $false}
    }
    $root=@('app.py','Instalador.ps1','INSTALAR.cmd','Iniciar.cmd','Iniciar.ps1','Diagnostico.cmd','Testar.cmd',
        'Instalar_Navegador_IA.cmd','Abrir_PatyHub.cmd','COMECE_AQUI.txt','LEIA-ME.txt','NOVIDADES.txt','VALIDACAO.txt','COMPARATIVO_PROJETO.txt')
    if($Relative -notmatch '\\'){return $root -contains $Relative}
    return ($Relative -match '^(?i:(patyhub|web|tests)\\)' -and
            [IO.Path]::GetExtension($Relative).ToLowerInvariant() -in @('.py','.pyc','.js','.html','.css','.svg','.png','.jpg','.jpeg','.webp','.ico','.woff2','.json'))
}
function Get-PlainTree([string]$Root) {
    Assert-PlainUninstallPath $Root
    if(!(Test-Path -LiteralPath $Root -PathType Container)){return @()}
    $stack=New-Object 'System.Collections.Generic.Stack[string]';$stack.Push($Root)
    $items=New-Object 'System.Collections.Generic.List[object]'
    while($stack.Count -gt 0){
        $dir=$stack.Pop()
        foreach($entry in @(Get-ChildItem -LiteralPath $dir -Force -ErrorAction Stop)){
            if($entry.Attributes -band [IO.FileAttributes]::ReparsePoint){
                throw 'Há um link em componentes instalados; essa pasta será preservada.'
            }
            $items.Add($entry)
            if($entry.PSIsContainer){$stack.Push($entry.FullName)}
            if($items.Count -gt 100000){throw 'A estrutura encontrada excede o limite de segurança.'}
        }
    }
    return $items.ToArray()
}
function Get-RegisteredRuntime($Paths) {
    $marker=Join-Path $Paths.Data 'runtime-current.txt'
    Assert-PlainUninstallPath $marker
    if(!(Test-Path -LiteralPath $marker -PathType Leaf)){return $null}
    if((Get-Item -LiteralPath $marker).Length -gt 128){return $null}
    $runtime=(Get-Content -LiteralPath $marker -Raw).Trim()
    if($runtime -notmatch '^runtime(?:-[a-fA-F0-9]{32})?$'){return $null}
    $dir=Join-Path $Paths.Data $runtime
    Assert-PlainUninstallPath $dir
    # Apenas o venv particular da Central; Python do Windows, Ollama,
    # Tailscale, navegadores e qualquer outro programa ficam intactos.
    if(!(Test-Path -LiteralPath (Join-Path $dir 'pyvenv.cfg') -PathType Leaf)){return $null}
    Assert-PlainUninstallPath (Join-Path $dir 'pyvenv.cfg')
    if(!(Test-Path -LiteralPath (Join-Path $dir 'Scripts\python.exe') -PathType Leaf)){return $null}
    Assert-PlainUninstallPath (Join-Path $dir 'Scripts\python.exe')
    return $runtime
}
function Get-PatyStartupState($Paths) {
    $startupName='PatyHubPremiumAutonomy'
    $p=Get-ItemProperty -LiteralPath $Paths.Startup -Name $startupName -ErrorAction SilentlyContinue
    if(!$p){return [pscustomobject]@{Present=$false;Owned=$false}}
    $value=$p.$startupName
    try{$key=Get-Item -LiteralPath $Paths.Startup -ErrorAction Stop;$kind=$key.GetValueKind($startupName)}
    catch{return [pscustomobject]@{Present=$true;Owned=$false}}
    if($value -isnot [string] -or $kind -ne [Microsoft.Win32.RegistryValueKind]::String){return [pscustomobject]@{Present=$true;Owned=$false}}
    # Accept only the historical explicit --data-dir and the new headless
    # startup command, using this user's private install paths. No arbitrary
    # command, additional switches, program, or other registry value.
    $runtime=[regex]::Escape($Paths.Data)+'\\runtime(?:-[a-fA-F0-9]{32})?\\Scripts\\pythonw?\.exe'
    $app=[regex]::Escape((Join-Path $Paths.App 'app.py'))
    $data=[regex]::Escape($Paths.Data)
    $pattern='^(?:"'+$runtime+'"|'+$runtime+')\s+(?:"'+$app+'"|'+$app+')\s+(?:--start-at-login\s+--no-browser|--no-browser\s+--data-dir\s+(?:"'+$data+'"|'+$data+'))$'
    return [pscustomobject]@{Present=$true;Owned=($value -match $pattern)}
}

function Read-UninstallInventory($Paths) {
    Assert-PlainUninstallPath $Paths.Inventory
    if(!(Test-Path -LiteralPath $Paths.Inventory -PathType Leaf)){return $null}
    if((Get-Item -LiteralPath $Paths.Inventory).Length -gt 3000000){throw 'Registro de componentes inválido.'}
    $record=Get-Content -LiteralPath $Paths.Inventory -Raw | ConvertFrom-Json
    if($record.format -ne 1 -or $record.version -notmatch '^\d+\.\d+\.\d+$' -or
       @($record.files).Count -gt 10000){throw 'Registro de componentes inválido.'}
    $seen=@{}
    foreach($file in @($record.files)){
        $relative=[string]$file.path
        if(!(Get-OwnedRelativePath $relative) -or $file.sha256 -notmatch '^[a-fA-F0-9]{64}$' -or $seen.ContainsKey($relative)){throw 'Registro de componentes inválido.'}
        $seen[$relative]=$true
    }
    return $record
}
function Get-UninstallCommand($Paths) {
    $powershell=Join-Path ([Environment]::SystemDirectory) 'WindowsPowerShell\v1.0\powershell.exe'
    return [pscustomobject]@{Exe=$powershell;Args=('-NoProfile -ExecutionPolicy Bypass -File "'+$Paths.Script+'" -Uninstall')}
}
function Register-PatyHubUninstall {
    $p=Get-UninstallPaths
    Assert-PlainUninstallPath $p.App
    Assert-PlainUninstallPath $p.Data
    $source=Join-Path $p.App 'Instalador.ps1'
    Assert-PlainUninstallPath $source
    if(![string]::Equals([IO.Path]::GetFullPath($PSCommandPath),$source,[StringComparison]::OrdinalIgnoreCase)){
        throw 'Registre apenas a instalação oficial.'
    }
    if(!(Test-Path -LiteralPath (Join-Path $p.App 'app.py') -PathType Leaf)){throw 'Instalação não encontrada.'}
    $versionMatch=[regex]::Match((Get-Content -LiteralPath (Join-Path $p.App 'app.py') -Raw),'(?m)^VERSION\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"\s*$')
    if(!$versionMatch.Success){throw 'Versão instalada não reconhecida.'}
    $version=$versionMatch.Groups[1].Value
    [void][IO.Directory]::CreateDirectory($p.Data)
    $record=Read-UninstallInventory $p
    # Não resnapshotar arquivos editados/adicionados pelo usuário a cada início.
    if(!$record -or $record.version -ne $version){
        $files=New-Object 'System.Collections.Generic.List[object]'
        $rootPath=$p.App.TrimEnd('\')+'\'
        foreach($entry in @(Get-PlainTree $p.App)){
            if($entry.PSIsContainer){continue}
            $relative=$entry.FullName.Substring($rootPath.Length)
            if(Get-OwnedRelativePath $relative){
                $files.Add([pscustomobject]@{path=$relative;sha256=(Get-FileHash -LiteralPath $entry.FullName -Algorithm SHA256).Hash.ToLowerInvariant()})
            }
        }
        $record=[pscustomobject]@{format=1;version=$version;runtime=(Get-RegisteredRuntime $p);files=$files.ToArray()}
        $temp=Join-Path $p.Data ('uninstall-inventory-'+[Guid]::NewGuid().ToString('N')+'.tmp')
        $record | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $temp -Encoding UTF8
        Move-Item -LiteralPath $temp -Destination $p.Inventory -Force
    }
    Assert-PlainUninstallPath $p.Script
    # Cópia estável fora da pasta do programa, para poder remover o app
    # enquanto o desinstalador está em execução (sem tentar apagar o próprio script).
    if(!(Test-Path -LiteralPath $p.Script -PathType Leaf) -or
       (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $p.Script -Algorithm SHA256).Hash){
        Copy-Item -LiteralPath $source -Destination $p.Script -Force
    }
    $cmd=Get-UninstallCommand $p
    [void](New-Item -Path $p.Registry -Force)
    $values=@{DisplayName='PatyHub Premium';DisplayVersion=$version;Publisher='PatyHub Premium';
        InstallLocation=$p.App;UninstallString=('"'+$cmd.Exe+'" '+$cmd.Args);DisplayIcon=($cmd.Exe+',0')}
    foreach($name in $values.Keys){[void](New-ItemProperty -LiteralPath $p.Registry -Name $name -Value $values[$name] -PropertyType String -Force)}
    foreach($name in @('NoModify','NoRepair')){[void](New-ItemProperty -LiteralPath $p.Registry -Name $name -Value 1 -PropertyType DWord -Force)}
    # Atalho próprio; não requisita privilégios de administrador.
    $programs=[Environment]::GetFolderPath('Programs')
    $shortcutPath=Join-Path $programs 'Desinstalar PatyHub Premium.lnk'
    Assert-PlainUninstallPath $shortcutPath
    if(!(Test-Path -LiteralPath $shortcutPath -PathType Leaf)){
        $ws=New-Object -ComObject WScript.Shell
        $shortcut=$ws.CreateShortcut($shortcutPath)
        $shortcut.TargetPath=$cmd.Exe;$shortcut.Arguments=$cmd.Args;$shortcut.WorkingDirectory=$p.Data
        $shortcut.Description='Desinstalar PatyHub Premium';$shortcut.Save()
    }
}
function Try-LockPatyProfile($Paths) {
    $lockPath=Join-Path $Paths.Data 'instance.lock'
    Assert-PlainUninstallPath $lockPath
    $handle=$null
    try{
        $handle=[IO.File]::Open($lockPath,[IO.FileMode]::OpenOrCreate,[IO.FileAccess]::ReadWrite,[IO.FileShare]::ReadWrite)
        $handle.Lock(0,1)
        return ,$handle
    }catch{
        if($handle){$handle.Dispose()}
        return $null
    }
}
function Acquire-IdlePatyProfile($Paths) {
    $handle=Try-LockPatyProfile $Paths
    if($handle){return ,$handle}
    # Compatível com stop_existing do serviço: pedido autenticado pelo
    # nonce da sessão, seguido pelo mesmo lock de instância. Nunca mata PID.
    $recordPath=Join-Path $Paths.Data 'running.json'
    $request=Join-Path $Paths.Data 'stop.request';$denied=Join-Path $Paths.Data 'stop.denied'
    foreach($path in @($recordPath,$request,$denied)){Assert-PlainUninstallPath $path}
    if(!(Test-Path -LiteralPath $recordPath -PathType Leaf) -or (Get-Item -LiteralPath $recordPath).Length -gt 8192){throw 'A Central está ocupada. Encerre a atualização ou trabalho em curso.'}
    $record=Get-Content -LiteralPath $recordPath -Raw | ConvertFrom-Json
    $nonce=[string]$record.nonce
    if($nonce -notmatch '^[a-f0-9]{32}$'){throw 'Não foi possível confirmar a sessão ativa.'}
    if(Test-Path -LiteralPath $denied -PathType Leaf){[IO.File]::Delete($denied)}
    $temp=Join-Path $Paths.Data ('stop-uninstall-'+[Guid]::NewGuid().ToString('N')+'.tmp')
    [IO.File]::WriteAllText($temp,$nonce,[Text.Encoding]::ASCII)
    Move-Item -LiteralPath $temp -Destination $request -Force
    $watch=[Diagnostics.Stopwatch]::StartNew()
    while($watch.Elapsed.TotalSeconds -lt 30){
        Start-Sleep -Milliseconds 200
        if((Test-Path -LiteralPath $denied -PathType Leaf) -and ((Get-Content -LiteralPath $denied -Raw -ErrorAction SilentlyContinue) -eq $nonce)){
            throw 'Há uma tarefa ou ação ativa. Termine ou cancele-a antes de desinstalar.'
        }
        $handle=Try-LockPatyProfile $Paths
        if($handle){return ,$handle}
    }
    throw 'A Central não encerrou no prazo. Nada foi removido.'
}
function Get-UninstallPlan($Paths,$Record) {
    $owned=New-Object 'System.Collections.Generic.List[string]'
    foreach($file in @($Record.files)){
        $target=Join-Path $Paths.App ([string]$file.path)
        Assert-PlainUninstallPath $target
        if((Test-Path -LiteralPath $target -PathType Leaf) -and
           (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -eq $file.sha256){$owned.Add($target)}
    }
    $runtime=Get-RegisteredRuntime $Paths
    $runtimePath=$null
    if($runtime -and $runtime -eq [string]$Record.runtime){$runtimePath=Join-Path $Paths.Data $runtime}
    return [pscustomobject]@{AppFiles=$owned.ToArray();Runtime=$runtimePath;ProfilePreserved=$Paths.Data}
}
function Remove-VerifiedShortcut([string]$Path,$Paths,$Record) {
    Assert-PlainUninstallPath $Path
    if(!(Test-Path -LiteralPath $Path -PathType Leaf)){return}
    $ws=New-Object -ComObject WScript.Shell
    $link=$ws.CreateShortcut($Path)
    $appEntry=Join-Path $Paths.App 'app.py'
    $cmd=Get-UninstallCommand $Paths
    $validUninstaller=($link.TargetPath -ieq $cmd.Exe -and $link.Arguments -eq $cmd.Args)
    $validApp=$false
    $runtime=[string]$Record.runtime
    if($runtime -match '^runtime(?:-[a-fA-F0-9]{32})?$'){
        $pythonw=Join-Path (Join-Path $Paths.Data $runtime) 'Scripts\pythonw.exe'
        $validApp=($link.TargetPath -ieq $pythonw -and $link.Arguments -in @(('"'+$appEntry+'"'),('"'+$appEntry+'" --stop')))
    }
    if($validApp -or $validUninstaller){[IO.File]::Delete($Path)}
}
function Remove-EmptyOwnedDirectories([string[]]$Files,[string]$App) {
    $dirs=@{}
    foreach($file in $Files){
        $dir=[IO.Path]::GetDirectoryName($file)
        while($dir -and ($dir -ieq $App -or $dir.StartsWith($App.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase))){
            $dirs[$dir]=$true
            if($dir -ieq $App){break}
            $dir=[IO.Path]::GetDirectoryName($dir)
        }
    }
    foreach($dir in @($dirs.Keys | Sort-Object Length -Descending)){
        Assert-PlainUninstallPath $dir
        if(Test-Path -LiteralPath $dir -PathType Container){
            try{[IO.Directory]::Delete($dir,$false)}catch [IO.IOException]{}  # não recursivo: preserva qualquer conteúdo novo
        }
    }
}
function Test-RuntimeHasNoWorkspace([string]$Runtime,$Paths) {
    # Read-only SQLite inspection via the installed private interpreter.
    # On uncertainty, do not remove the runtime: user work takes precedence.
    $python=Join-Path $Runtime 'Scripts\python.exe'
    $db=Join-Path $Paths.Data 'patyhub.sqlite3'
    Assert-PlainUninstallPath $python
    Assert-PlainUninstallPath $db
    $probe="exec(__import__('base64').b64decode('aW1wb3J0IG9zLHN5cyxzcWxpdGUzLGpzb24scGF0aGxpYgpkYj1wYXRobGliLlBhdGgoc3lzLmFyZ3ZbMV0pO3J0PW9zLnBhdGgubm9ybWNhc2Uob3MucGF0aC5yZWFscGF0aChzeXMuYXJndlsyXSkpCmlmIG5vdCBkYi5pc19maWxlKCk6CiBwcmludCgnc2FmZScpO3N5cy5leGl0KDApCmNvbj1zcWxpdGUzLmNvbm5lY3QoZGIucmVzb2x2ZSgpLmFzX3VyaSgpKyc/bW9kZT1ybycsdXJpPVRydWUsdGltZW91dD01KQpmb3IgKHZhbHVlLCkgaW4gY29uLmV4ZWN1dGUoIlNFTEVDVCBkb2MgRlJPTSByZWNvcmRzIFdIRVJFIGtpbmQ9J21pc3Npb24nIik6CiB4PWpzb24ubG9hZHModmFsdWUpLmdldCgnd29ya3NwYWNlJykKIGlmIGlzaW5zdGFuY2UoeCxzdHIpIGFuZCB4OgogIHc9b3MucGF0aC5ub3JtY2FzZShvcy5wYXRoLnJlYWxwYXRoKHgpKQogIHRyeToKICAgaWYgb3MucGF0aC5jb21tb25wYXRoKFt3LHJ0XSkgaW4gW3cscnRdOgogICAgcHJpbnQoJ3ByZXNlcnZlJyk7c3lzLmV4aXQoMCkKICBleGNlcHQgVmFsdWVFcnJvcjpwYXNzCnByaW50KCdzYWZlJykK'))"
    try{
        $answer=& $python -I -c $probe $db $Runtime 2>$null
        return ($LASTEXITCODE -eq 0 -and @($answer).Count -eq 1 -and [string]$answer -eq 'safe')
    }catch{return $false}
}
function Wait-PatyDesktopClosed($Paths) {
    # A janela WebView2 roda separada e encerra ao observar a parada do servidor.
    # Aguarde a liberação do lock antes de remover seu runtime; jamais mate o processo.
    $lockPath=Join-Path $Paths.Data 'desktop-window\instance.lock'
    Assert-PlainUninstallPath $lockPath
    if(!(Test-Path -LiteralPath $lockPath -PathType Leaf)){return $true}
    $deadline=[DateTime]::UtcNow.AddSeconds(20)
    do {
        $handle=$null
        try {
            $handle=[IO.File]::Open($lockPath,[IO.FileMode]::Open,[IO.FileAccess]::ReadWrite,[IO.FileShare]::ReadWrite)
            $handle.Lock(0,1);$handle.Unlock(0,1)
            return $true
        }catch{Start-Sleep -Milliseconds 300}
        finally{if($handle){$handle.Dispose()}}
    }while([DateTime]::UtcNow -lt $deadline)
    return $false
}
function Invoke-PatyHubUninstall([switch]$DryRun) {
    $p=Get-UninstallPaths
    Assert-PlainUninstallPath $p.App
    Assert-PlainUninstallPath $p.Data
    $record=Read-UninstallInventory $p
    if(!$record){throw 'Registro de componentes não encontrado. Execute o instalador para reparar o registro de desinstalação.'}
    $plan=Get-UninstallPlan $p $record
    if($DryRun){$plan | ConvertTo-Json -Depth 3;return}  # não altera registro, arquivos ou processos
    Add-Type -AssemblyName System.Windows.Forms
    $choice=[Windows.Forms.MessageBox]::Show(
        "Remover o PatyHub Premium deste usuário do Windows?\r\n\r\nConversas, chaves, configurações, projetos e arquivos pessoais serão mantidos. Python externo, Ollama, Tailscale e outros programas não serão removidos.".Replace('\r\n',[Environment]::NewLine),
        'Desinstalar PatyHub Premium',[Windows.Forms.MessageBoxButtons]::YesNo,[Windows.Forms.MessageBoxIcon]::Question)
    if($choice -ne [Windows.Forms.DialogResult]::Yes){return}
    # A segunda confirmação é opcional, com NÃO como escolha inicial.
    # Apaga apenas os arquivos conhecidos do perfil, nunca o diretório inteiro.
    $reset=[Windows.Forms.MessageBox]::Show(
        "Deseja também começar do zero nesta máquina? Isto remove o banco local: conversas, permissões, login, chaves e associação da Conta PatyHub. Projetos em disco, arquivos pessoais e backups existentes serão preservados. A conta online não será excluída.",
        'Remover também o perfil local?',[Windows.Forms.MessageBoxButtons]::YesNo,[Windows.Forms.MessageBoxIcon]::Warning,[Windows.Forms.MessageBoxDefaultButton]::Button2)
    $resetProfile=($reset -eq [Windows.Forms.DialogResult]::Yes)
    $mutex=Acquire-IdlePatyProfile $p
    $runtimeLeft=$false
    try{
        # Revalidar tudo após a parada; nunca executar a exclusão usando uma lista antiga.
        $plan=Get-UninstallPlan $p $record
        if($plan.Runtime){
            try{
                if((Wait-PatyDesktopClosed $p) -and (Test-RuntimeHasNoWorkspace $plan.Runtime $p)){$runtimeItems=@(Get-PlainTree $plan.Runtime)}
                else{$runtimeItems=$null;$runtimeLeft=$true}
            }catch{$runtimeItems=$null;$runtimeLeft=$true}
        }else{$runtimeItems=$null}
        # Remover somente a entrada exata de inicialização pertencente a
        # esta instalação, inclusive o runtime privado anterior.
        $startupName='PatyHubPremiumAutonomy'
        $startupState=Get-PatyStartupState $p
        if($startupState.Owned){Remove-ItemProperty -LiteralPath $p.Startup -Name $startupName -ErrorAction Stop}
        foreach($folder in @([Environment]::GetFolderPath('DesktopDirectory'),[Environment]::GetFolderPath('Programs'))){
            foreach($name in @('PatyHub Premium.lnk','Encerrar PatyHub Premium.lnk','Desinstalar PatyHub Premium.lnk')){
                try{Remove-VerifiedShortcut (Join-Path $folder $name) $p $record}catch{}
            }
        }
        # De novo, validar hash antes de cada exclusão. Conteúdo alterado ou
        # não registrado, incluindo arquivos pessoais, fica na instalação.
        foreach($file in @($record.files)){
            $target=Join-Path $p.App ([string]$file.path)
            Assert-PlainUninstallPath $target
            if((Test-Path -LiteralPath $target -PathType Leaf) -and
               (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash -eq $file.sha256){[IO.File]::Delete($target)}
        }
        Remove-EmptyOwnedDirectories $plan.AppFiles $p.App
        if($null -ne $runtimeItems){
            # Venv privado exato. Não há Remove-Item -Recurse, nem exclusão da
            # pasta de dados; links são recusados antes de percorrer filhos.
            foreach($entry in @($runtimeItems | Where-Object {!$_.PSIsContainer})){
                Assert-PlainUninstallPath $entry.FullName
                [IO.File]::Delete($entry.FullName)
            }
            foreach($entry in @($runtimeItems | Where-Object {$_.PSIsContainer} | Sort-Object {$_.FullName.Length} -Descending)){
                Assert-PlainUninstallPath $entry.FullName
                [IO.Directory]::Delete($entry.FullName,$false)
            }
            [IO.Directory]::Delete($plan.Runtime,$false)
            $marker=Join-Path $p.Data 'runtime-current.txt'
            Assert-PlainUninstallPath $marker
            [IO.File]::Delete($marker)
        }
        if($resetProfile){
            # Whitelist exata; nenhuma wildcard, nenhum workspace, nenhum backup.
            foreach($leaf in @('patyhub.sqlite3','patyhub.sqlite3-wal','patyhub.sqlite3-shm','github-update.dpapi.json','github-update-status.json')){
                $target=Join-Path $p.Data $leaf
                Assert-PlainUninstallPath $target
                if(Test-Path -LiteralPath $target -PathType Leaf){[IO.File]::Delete($target)}
            }
        }
        # Registro próprio; não altera outras entradas de Aplicativos.
        if(Test-Path -LiteralPath $p.Registry){Remove-Item -LiteralPath $p.Registry -Force -ErrorAction Stop}
        $extra=''
        if((Test-Path -LiteralPath $p.App -PathType Container) -or $runtimeLeft){$extra="\r\nArquivos modificados, não registrados ou componentes de segurança foram mantidos.".Replace('\r\n',[Environment]::NewLine)}
        $result=if($resetProfile){"PatyHub Premium removido. Perfil local apagado; projetos, arquivos pessoais e backups foram preservados. Revogue a associação antiga pelo portal, se necessário."}else{"PatyHub Premium removido. Teus dados e chaves foram preservados."}
        [void][Windows.Forms.MessageBox]::Show($result+$extra,'Desinstalação concluída')
    }finally{
        if($mutex){try{$mutex.Unlock(0,1)}finally{$mutex.Dispose()}}
    }
}
# Modos de registro e remoção retornam ANTES de inicializar a interface do instalador,
# criar runtimes, baixar componentes ou tocar nas configurações pessoais.
if($RegisterUninstall -or $Uninstall -or $UninstallDryRun){
    try{
        if($RegisterUninstall){Register-PatyHubUninstall}
        else{Invoke-PatyHubUninstall -DryRun:$UninstallDryRun}
        exit 0
    }catch{
        # Registro do Windows em startup não deve bloquear a Central com popups.
        if($Uninstall -and !$UninstallDryRun){
            try{Add-Type -AssemblyName System.Windows.Forms;[void][Windows.Forms.MessageBox]::Show($_.Exception.Message,'PatyHub Premium')}catch{}
        }
        exit 1
    }
}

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
$script:freshStartup=(!(Test-Path -LiteralPath $script:app) -and !(Test-Path -LiteralPath (Join-Path $script:data 'patyhub.sqlite3')))
[void][IO.Directory]::CreateDirectory($script:data)
if ([IO.File]::Exists($script:log) -and (Get-Item -LiteralPath $script:log).Length -gt 65536) {
    Set-Content -LiteralPath $script:log -Value '' -Encoding UTF8
}
$form=New-Object Windows.Forms.Form
$form.Text='PatyHub Premium | Instalador'
$form.StartPosition='CenterScreen';$form.Size=New-Object Drawing.Size(660,612)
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
$ollama=Check 'IA local + voz + visão (até ~4,5 GB; Ollama até 4 GB)' 25 263
# Nova instalação: opção habilitada. Atualização: respeita opção anteriormente desmarcada.
$script:ollamaOptOut=Join-Path $script:data 'ollama-auto.disabled'
$ollama.Checked=!(Test-Path -LiteralPath $script:ollamaOptOut)
$startupBefore=Get-PatyStartupState (Get-UninstallPaths)
$startup=Check 'Iniciar PatyHub com o Windows (em segundo plano, após entrar)' 25 295
# Primeira instalação: ativo e visível; atualização preserva a escolha anterior.
$startup.Checked=([bool]$startupBefore.Owned -or [bool]$script:freshStartup)
if($startupBefore.Present -and !$startupBefore.Owned){$startup.Enabled=$false;$startup.Text='Inicialização: existe outra entrada; preservada sem alterações.'}
$progress=New-Object Windows.Forms.ProgressBar;$progress.Location=New-Object Drawing.Point(25,329);$progress.Size=New-Object Drawing.Size(600,20)
$box=New-Object Windows.Forms.TextBox;$box.Multiline=$true;$box.ReadOnly=$true;$box.ScrollBars='Vertical';$box.Location=New-Object Drawing.Point(25,360);$box.Size=New-Object Drawing.Size(600,137)
$install=New-Object Windows.Forms.Button;$install.Text='Instalar agora';$install.Location=New-Object Drawing.Point(25,512);$install.Size=New-Object Drawing.Size(170,38)
$close=New-Object Windows.Forms.Button;$close.Text='Fechar';$close.Location=New-Object Drawing.Point(505,512);$close.Size=New-Object Drawing.Size(120,38)
$close.Add_Click({$form.Close()})
foreach($control in @($title,$desc,$desktop,$menu,$playwright,$launch,$ollama,$startup,$progress,$box,$install,$close)){$form.Controls.Add($control)}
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
# Native authorization never captures a portal password. The official browser
# login/consent is a separate first-party step. The native device code/verifier
# are sealed by Python and never appear in process arguments or the browser URL.
function Invoke-NativeAccount([string]$Exe,[string]$Mode,[string]$Email='', [string]$Nickname='') {
    if($Mode -notin @('status','start','poll')){return [pscustomobject]@{ok=$false;message='Operação inválida.'}}
    $info=New-Object Diagnostics.ProcessStartInfo
    $info.FileName=$Exe;$info.WorkingDirectory=$script:app
    $info.Arguments=('-E -s -X utf8 -m patyhub.account_enrollment '+$Mode)
    $info.UseShellExecute=$false;$info.CreateNoWindow=$true
    $info.RedirectStandardInput=$true;$info.RedirectStandardOutput=$true;$info.RedirectStandardError=$true
    $info.StandardOutputEncoding=[Text.Encoding]::UTF8;$info.StandardErrorEncoding=[Text.Encoding]::UTF8
    $process=New-Object Diagnostics.Process;$process.StartInfo=$info
    try{
        if(!$process.Start()){throw 'Processo indisponível.'}
        $outTask=$process.StandardOutput.ReadToEndAsync();$errTask=$process.StandardError.ReadToEndAsync()
        try{
            if($Mode -eq 'start'){
                $json=@{email=$Email;device_name=$Nickname;confirmed=$true} | ConvertTo-Json -Compress
                $bytes=[Text.Encoding]::UTF8.GetBytes($json)
                $process.StandardInput.BaseStream.Write($bytes,0,$bytes.Length)
                $process.StandardInput.BaseStream.Flush()
            }
        }finally{$process.StandardInput.BaseStream.Close()}
        $watch=[Diagnostics.Stopwatch]::StartNew()
        while(!$process.WaitForExit(150)){
            [Windows.Forms.Application]::DoEvents()
            if($watch.Elapsed.TotalSeconds -ge 42){
                try{$process.Kill();$process.WaitForExit()}catch{}
                return [pscustomobject]@{ok=$false;message='O portal não respondeu. Confira a hospedagem e tente novamente.'}
            }
        }
        $process.WaitForExit()
        $out=$outTask.GetAwaiter().GetResult();[void]$errTask.GetAwaiter().GetResult()
        if($out.Length -gt 4096){throw 'Resposta inválida.'}
        $result=$out | ConvertFrom-Json
        if($result.ok -eq $true -and $process.ExitCode -eq 0){return $result}
        if($result.ok -eq $false -and $result.message -is [string] -and $result.message.Length -le 500){return $result}
        throw 'Resposta inválida.'
    }catch{
        return [pscustomobject]@{ok=$false;message='Não foi possível confirmar a autorização. Confira o portal e tente novamente.'}
    }finally{try{$process.Dispose()}catch{}}
}
function Connect-PatyHubAccount([string]$Exe) {
    $status=Invoke-NativeAccount $Exe 'status'
    if($status.ok -eq $true -and $status.verified -eq $true){
        Status 'Conta cliente licenciada e computador verificados.' 99
        return $true
    }
    $dialog=New-Object Windows.Forms.Form
    $dialog.Text='Autorizar computador pelo portal PatyHub'
    $dialog.StartPosition='CenterParent';$dialog.ClientSize=New-Object Drawing.Size(540,340)
    $dialog.FormBorderStyle='FixedDialog';$dialog.MaximizeBox=$false;$dialog.MinimizeBox=$false
    $dialog.Font=New-Object Drawing.Font('Segoe UI',10)
    $dialog.BackColor=[Drawing.Color]::FromArgb(245,248,253)
    $main=Label 'Entre no portal PatyHub' 24 18 490 32
    $main.Font=New-Object Drawing.Font('Segoe UI Semibold',16)
    $sub=Label 'A Central exige uma conta cliente com licença ativa. A senha é digitada somente no portal oficial aberto pelo navegador.' 24 55 490 64
    $eLabel=Label 'E-mail da conta' 24 119 490 23
    $email=New-Object Windows.Forms.TextBox;$email.Location=New-Object Drawing.Point(24,143);$email.Size=New-Object Drawing.Size(490,28);$email.MaxLength=254
    $nLabel=Label 'Apelido deste computador' 24 177 490 23
    $nickname=New-Object Windows.Forms.TextBox;$nickname.Location=New-Object Drawing.Point(24,201);$nickname.Size=New-Object Drawing.Size(490,28);$nickname.MaxLength=80;$nickname.Text=([string]$env:COMPUTERNAME)
    $feedback=Label 'Confirme no navegador para habilitar a Central.' 24 232 490 58
    if($status.message){$feedback.Text=$status.message}
    $submit=New-Object Windows.Forms.Button;$submit.Text='Autorizar no portal';$submit.Location=New-Object Drawing.Point(24,300);$submit.Size=New-Object Drawing.Size(180,32)
    $check=New-Object Windows.Forms.Button;$check.Text='Verificar';$check.Location=New-Object Drawing.Point(214,300);$check.Size=New-Object Drawing.Size(115,32);$check.Enabled=$false
    $cancel=New-Object Windows.Forms.Button;$cancel.Text='Cancelar';$cancel.Location=New-Object Drawing.Point(400,300);$cancel.Size=New-Object Drawing.Size(115,32)
    foreach($control in @($main,$sub,$eLabel,$email,$nLabel,$nickname,$feedback,$submit,$check,$cancel)){$dialog.Controls.Add($control)}
    $state=[pscustomobject]@{busy=$false;linked=$false;pending=$false}
    $timer=New-Object Windows.Forms.Timer;$timer.Interval=5500
    $dialog.AcceptButton=$submit;$dialog.CancelButton=$cancel
    $dialog.Add_FormClosing({param($sender,$eventArgs) if($state.busy){$eventArgs.Cancel=$true}else{$timer.Stop()}})
    $cancel.Add_Click({$dialog.Close()})
    $verify={
        if($state.busy -or !$state.pending){return}
        $timer.Stop();$state.busy=$true
        foreach($control in @($submit,$check,$cancel)){$control.Enabled=$false}
        $feedback.Text='Confirmando autorização e licença no servidor...';$dialog.Refresh()
        try{
            $answer=Invoke-NativeAccount $Exe 'poll'
            if($answer.ok -eq $true -and $answer.account_verified -eq $true -and $answer.licensed -eq $true -and $answer.pending -eq $false){
                $state.linked=$true;$state.pending=$false
            }elseif($answer.ok -eq $true -and $answer.pending -eq $true){
                $seconds=5;if($answer.retry_after -ge 1 -and $answer.retry_after -le 60){$seconds=[int]$answer.retry_after}
                $timer.Interval=1000*$seconds+300;$timer.Start()
                $feedback.Text=$answer.message
            }else{
                # A network/WAF failure stops automatic attempts and leaves
                # the same authorization available for an explicit retry.
                if($answer.PSObject.Properties.Name -contains 'pending' -and $answer.pending -eq $false){$state.pending=$false}
                $feedback.Text=$answer.message
            }
        }catch{$feedback.Text='O portal não confirmou a licença. Tente novamente.'}
        finally{
            $state.busy=$false;$submit.Enabled=$true;$check.Enabled=$state.pending;$cancel.Enabled=$true
        }
        if($state.linked){$dialog.Close()}
    }
    $timer.Add_Tick($verify);$check.Add_Click($verify)
    $submit.Add_Click({
        if($state.busy){return}
        if(!$email.Text.Trim() -or !$nickname.Text.Trim()){$feedback.Text='Preencha o e-mail e apelido.';return}
        $timer.Stop();$state.busy=$true
        foreach($control in @($email,$nickname,$submit,$check,$cancel)){$control.Enabled=$false}
        $feedback.Text='Solicitando autorização ao portal oficial...';$dialog.Refresh()
        try{
            $answer=Invoke-NativeAccount $Exe 'start' $email.Text $nickname.Text
            if($answer.ok -eq $true -and $answer.pending -eq $true -and
               [string]$answer.verification_url -match '^https://patyhub\.digital\.log\.br/\?view=native_authorize&request=[a-f0-9]{32}$'){
                $state.pending=$true
                Start-Process -FilePath ([string]$answer.verification_url)
                $feedback.Text='Autorize o computador no navegador. Aguardando confirmação...'
                $seconds=5;if($answer.retry_after -ge 1 -and $answer.retry_after -le 60){$seconds=[int]$answer.retry_after}
                $timer.Interval=1000*$seconds+300;$timer.Start()
            }else{$feedback.Text=$answer.message}
        }catch{$feedback.Text='Não foi possível abrir o portal. Confirme novamente.'}
        finally{
            $state.busy=$false;$email.Enabled=$true;$nickname.Enabled=$true;$submit.Enabled=$true
            $check.Enabled=$state.pending;$cancel.Enabled=$true
        }
    })
    try{
        [void]$dialog.ShowDialog($form)
        if($state.linked){Status 'Computador associado à conta cliente licenciada.' 99;return $true}
        Status 'A autorização da conta está pendente. A Central permanece bloqueada até o servidor verificar a licença.' 99
        return $false
    }finally{$timer.Stop();$timer.Dispose();$dialog.Dispose()}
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
    if($Mode -notin @('--probe','--configure','--download','--approved-install')){throw 'Ação de preparação inválida.'}
    # Keep the native process handle open; Refresh() after exit used to
    # discard the return code even when the local model was found.
    $info=New-Object Diagnostics.ProcessStartInfo
    $info.FileName=$Venv
    $module=if($Mode -eq '--approved-install'){'patyhub.installer_resources'}else{'patyhub.ollama_setup'}
    $info.Arguments=(@(@('-X','utf8','-m',$module,$Mode) | ForEach-Object {Quote-Native $_}) -join ' ')
    $info.WorkingDirectory=$script:app
    $info.UseShellExecute=$false;$info.CreateNoWindow=$true
    $info.RedirectStandardOutput=$true;$info.RedirectStandardError=$true
    $info.StandardOutputEncoding=[Text.Encoding]::UTF8
    $info.StandardErrorEncoding=[Text.Encoding]::UTF8
    $p=New-Object Diagnostics.Process;$p.StartInfo=$info
    try{
        if(!$p.Start()){throw 'Não foi possível iniciar a preparação do Ollama.'}
        $errors=$p.StandardError.ReadToEndAsync()
        $lineTask=$p.StandardOutput.ReadLineAsync()
        $watch=[Diagnostics.Stopwatch]::StartNew();$eof=$false
        do{
            while(!$eof -and $lineTask.IsCompleted){
                $line=$lineTask.GetAwaiter().GetResult()
                if($null -eq $line){$eof=$true;break}
                if(($line.StartsWith('Ollama:') -or $line.StartsWith('Recursos:')) -and $line.Length -le 240){Status $line $Percent}
                $lineTask=$p.StandardOutput.ReadLineAsync()
            }
            if($p.HasExited -and $eof){break}
            if($watch.Elapsed.TotalSeconds -gt $Seconds){
                try{$p.Kill();$p.WaitForExit()}catch{}
                throw 'Tempo limite na preparação dos recursos locais.'
            }
            Start-Sleep -Milliseconds 150;[Windows.Forms.Application]::DoEvents()
        }while($true)
        $p.WaitForExit();[void]$errors.GetAwaiter().GetResult()
        return [int]$p.ExitCode
    }finally{
        try{if(!$p.HasExited){$p.Kill()}}catch{}
        $p.Dispose()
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
        Assert-PlainUninstallPath $script:ollamaOptOut
        if(!$AllowDownload){
            if(!(Test-Path -LiteralPath $script:ollamaOptOut)){
                $marker=[IO.File]::Open($script:ollamaOptOut,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
                try{$bytes=[Text.Encoding]::UTF8.GetBytes("PatyHub: auto Ollama disabled`n");$marker.Write($bytes,0,$bytes.Length)}finally{$marker.Dispose()}
            }
            Status 'IA local opcional desativada. Podes preparar pela Central quando quiser.' 98
            return
        }
        if(Test-Path -LiteralPath $script:ollamaOptOut){
            # A caixa estava desmarcada pelo opt-out persistido, e só chega
            # aqui se o usuário escolher habilitar novamente durante a instalação.
            if(!(Test-Path -LiteralPath $script:ollamaOptOut -PathType Leaf)){throw 'Preferência da IA local inválida.'}
            $prior=[IO.File]::ReadAllText($script:ollamaOptOut).Trim()
            if($prior -ne 'PatyHub: auto Ollama disabled'){throw 'Preferência da IA local não reconhecida. Preserve o arquivo e configure após o login.'}
            [IO.File]::Delete($script:ollamaOptOut)
        }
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
            Status 'Modelo detectado. A configuração e o teste reais ocorrerão após entrar na conta PatyHub.' 98
            return
        }
        $ram=$null
        try{$ram=(Get-CimInstance -ClassName Win32_ComputerSystem -OperationTimeoutSec 5).TotalPhysicalMemory}catch{}
        if($ram -and $ram -lt 4GB){throw 'Memória inferior a 4 GB; preparação local adiada para não sobrecarregar o Windows.'}
        if($probe -eq 11){
            $drive=[IO.DriveInfo]::new([IO.Path]::GetPathRoot($script:data))
            if($drive.AvailableFreeSpace -lt 10GB){throw 'Espaço insuficiente para instalar o Ollama e o modelo local; reserve 10 GB.'}
            $download=Join-Path $script:data ('OllamaSetup-'+[Guid]::NewGuid().ToString('N')+'.exe')
            $previous=$env:OLLAMA_HOST;$previousCloud=$env:OLLAMA_NO_CLOUD
            $proc=$null
            try {
                [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
                Status 'Ollama: baixando instalador oficial e verificando assinatura...' 94
                Get-OllamaSetup $download
                Status 'Ollama: assinatura digital verificada. Instalando no teu perfil...' 95
                $env:OLLAMA_HOST='127.0.0.1:11434';$env:OLLAMA_NO_CLOUD='1'
                $installResult=Invoke-Native $download @('/VERYSILENT','/NORESTART','/SUPPRESSMSGBOXES') 600
                if($installResult.ExitCode -ne 0){throw ('Instalação opcional do Ollama retornou código '+$installResult.ExitCode+'.')}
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
        }else{$result=0}
        if($result -ne 0){throw 'Não foi possível concluir o modelo Ollama. Prepare a IA local na Central.'}
        Status 'Ollama local disponível. Entra na tua conta PatyHub para o teste automático.' 98
    }catch{
        Status ('Ollama opcional pendente: '+$_.Exception.GetType().Name) 98
        Status 'IA local não concluída; a Central pode preparar novamente sem chave, após o login.' 98
    }
}
function Create-Shortcut([string]$Directory,[string]$Name,[string]$Target,[string]$Arguments=""){
    [void][IO.Directory]::CreateDirectory($Directory)
    $ws=New-Object -ComObject WScript.Shell
    $shortcut=$ws.CreateShortcut((Join-Path $Directory ($Name+'.lnk')))
    $shortcut.TargetPath=$Target;$shortcut.Arguments=$Arguments;$shortcut.WorkingDirectory=$script:app
    $shortcut.Description='PatyHub Premium - Central de agentes IA'
    $shortcut.IconLocation=(Join-Path $script:app 'web\brand-default.ico')+',0'
    $shortcut.Save()
}
$install.Add_Click({
    if($script:busy){return}
    $startupActionAvailable=[bool]$startup.Enabled;$startupSelected=[bool]$startup.Checked
    $startup.Enabled=$false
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
        if(!(Invoke-PythonProbe $venv 'import importlib.metadata as m; assert m.version("pywebview") == "6.2.1"')){
            try {Run-Step $venv @('-m','pip','--isolated','install','--index-url','https://pypi.org/simple','pywebview==6.2.1','pythonnet>=3.1,<4') 'Janela própria do Windows' 120}
            catch {Status 'Janela própria pendente; a Central tentará abrir novamente após a instalação.' 64}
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
        $resourceReady=$true
        if($ollama.Checked){
            $modelReady=$false
            try{$modelReady=(Invoke-OllamaHelper $venv '--probe' 15 98) -eq 0}catch{}
            Status 'Preparando voz neural, microfone e compartilhamento de tela...' 98
            try{$voiceReady=(Invoke-OllamaHelper $venv '--approved-install' 6500 98) -eq 0}catch{$voiceReady=$false}
            $resourceReady=$modelReady -and $voiceReady
            if(!$resourceReady){Status 'Alguns recursos locais ficaram pendentes. A Central oferece o download direto ao usar cada recurso.' 98}
        }
        Set-Content -LiteralPath (Join-Path $script:data 'runtime-current.txt') -Value $runtimeName -Encoding ASCII
        # Repair a previously opted-in registration across runtime upgrades.
        # The module never creates an entry in repair mode.
        $startupHelper=Join-Path $script:app 'patyhub\windows_startup.py'
        try{Run-Step $venv @($startupHelper,'--repair') 'Verificação da inicialização do Windows' 20}catch{}
        Status 'Registrando a opção de desinstalação no Windows...' 98
        try{
            $registryTool=Join-Path ([Environment]::SystemDirectory) 'WindowsPowerShell\v1.0\powershell.exe'
            Run-Step $registryTool @('-NoProfile','-ExecutionPolicy','Bypass','-File',(Join-Path $script:app 'Instalador.ps1'),'-RegisterUninstall') 'Registro de desinstalação' 90
        }catch{Status 'Registro de desinstalação pendente. A Central tentará registrar ao iniciar.' 98}
        $accountReady=$false
        try{$accountReady=Connect-PatyHubAccount $venv}catch{Status 'Vínculo online não concluído. Confira a licença no portal.' 99}
        if(!$accountReady){
            $script:exitCode=1
            Status 'Arquivos instalados, autorização pendente. Abra a Central para concluir a conexão; não há uso sem licença ativa.' 99
            return
        }
        if((!$AutoInstall -or $script:freshStartup) -and $startupActionAvailable){
            $startupChoice=if($startupSelected){'--enable'}else{'--disable'}
            try{Run-Step $venv @($startupHelper,$startupChoice) 'Preferência de inicialização do Windows' 20}catch{Status 'Inicialização automática pendente; confira nas Configurações da PatyHub.' 99}
        }
        if($resourceReady){Status 'Instalação concluída. Conta licenciada e Central verificadas.' 100}else{Status 'Central instalada. Alguns recursos locais ainda precisam de download.' 100}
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
        $startup.Enabled=$startupActionAvailable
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
$script:installTimer.Interval=2500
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
