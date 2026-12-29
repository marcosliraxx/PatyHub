"""Windows foreground browser search, narrowly scoped to a blank Google search.

Independent implementation of the GesTIX native input technique (Win32 SendInput).
No screen capture, profile/debug access, elevated helpers or arbitrary model actions.
Unsupported accessibility layouts stop without further input. Public source checks
remain independent and never claim that unverified on-screen navigation succeeded.
"""
from __future__ import annotations
import base64
import json
import os
import subprocess
import time
from .operator_tools import OperatorError, _typed

# Static code; the user query is JSON on stdin, never executable PowerShell text.
_SCRIPT = r'''
$ErrorActionPreference='Stop'
try {
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class PatyVisual {
 [StructLayout(LayoutKind.Sequential)] public struct Point {public int X,Y;}
 [StructLayout(LayoutKind.Sequential)] public struct Mouse {public int x,y;public uint data,flags,time;public UIntPtr extra;}
 [StructLayout(LayoutKind.Sequential)] public struct Key {public ushort vk,scan;public uint flags,time;public UIntPtr extra;}
 [StructLayout(LayoutKind.Explicit)] public struct Union {[FieldOffset(0)]public Mouse m;[FieldOffset(0)]public Key k;}
 [StructLayout(LayoutKind.Sequential)] public struct Input {public uint type;public Union u;}
 [DllImport("user32.dll")]public static extern bool SetProcessDPIAware();
 [DllImport("user32.dll")]public static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")]public static extern uint GetWindowThreadProcessId(IntPtr h,out uint p);
 [DllImport("user32.dll")]public static extern IntPtr WindowFromPoint(Point p);
 [DllImport("user32.dll")]public static extern IntPtr GetAncestor(IntPtr h,uint flags);
 [DllImport("user32.dll")]public static extern bool GetCursorPos(out Point p);
 [DllImport("user32.dll")]public static extern bool SetCursorPos(int x,int y);
 [DllImport("user32.dll")]public static extern short GetAsyncKeyState(int key);
 [DllImport("user32.dll")]static extern uint SendInput(uint count,Input[] inputs,int size);
 static void Send(Input a,Input b){if(SendInput(2,new[]{a,b},Marshal.SizeOf(typeof(Input)))!=2)throw new Exception("input refused");}
 public static void Click(){Input a=new Input(),b=new Input();a.u.m.flags=2;b.u.m.flags=4;Send(a,b);}
 public static void Character(ushort c){Input a=new Input(),b=new Input();a.type=b.type=1;a.u.k.scan=b.u.k.scan=c;a.u.k.flags=4;b.u.k.flags=6;Send(a,b);}
 public static void Enter(){Input a=new Input(),b=new Input();a.type=b.type=1;a.u.k.vk=b.u.k.vk=13;b.u.k.flags=2;Send(a,b);}
 public static void SelectAll(){Input a=new Input(),b=new Input(),c=new Input(),d=new Input();a.type=b.type=c.type=d.type=1;a.u.k.vk=d.u.k.vk=17;b.u.k.vk=c.u.k.vk=65;c.u.k.flags=d.u.k.flags=2;if(SendInput(4,new[]{a,b,c,d},Marshal.SizeOf(typeof(Input)))!=4)throw new Exception("input refused");}
}
"@
[void][PatyVisual]::SetProcessDPIAware()
[Console]::InputEncoding=[Text.Encoding]::UTF8
$arg=([Console]::In.ReadToEnd() | ConvertFrom-Json)
$query=[string]$arg.query
$marker=[string]$arg.marker
if($marker -notmatch '^[a-f0-9]{16}$'){throw 'invalid tab marker'}
if (!$query -or $query.Length -gt 240 -or $query -match '[\x00-\x1f]') {throw 'invalid query'}
$ae=[System.Windows.Automation.AutomationElement]
$ts=[System.Windows.Automation.TreeScope]
$ct=[System.Windows.Automation.ControlType]
$walker=[System.Windows.Automation.TreeWalker]::ControlViewWalker
function StopIfEscape {if(([PatyVisual]::GetAsyncKeyState(27) -band 0x8000) -ne 0){throw 'cancelled'}}
function ValueOf($element){$p=$null;if($element.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern,[ref]$p)){return [string]$p.Current.Value};$p=$null;if($element.TryGetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern,[ref]$p)){return ([string]$p.DocumentRange.GetText(241)).TrimEnd([char[]]@([char]13,[char]10))};throw 'unreadable edit'}
function Rid($element){return ($element.GetRuntimeId() -join ':')}
function UnderDocument($element){$p=$element;for($n=0;$n -lt 25 -and $null -ne $p;$n++){if($p.Current.ControlType -eq $ct::Document){return $true};$p=$walker.GetParent($p)};return $false}
function Address($element){$v=ValueOf $element;if($v -match '^https://'){return $v};if($v -match '^((www\.)?google\.com|(www\.)?bing\.com|duckduckgo\.com)(?:/|$)'){return 'https://'+$v};return ''}
function Home($v){return $v -match ('^https://(www\.)?google\.com/\?patyhub_view='+$marker+'$')}
$editCondition=[System.Windows.Automation.OrCondition]::new([System.Windows.Automation.Condition[]]@([System.Windows.Automation.PropertyCondition]::new($ae::ControlTypeProperty,$ct::Edit),[System.Windows.Automation.PropertyCondition]::new($ae::ControlTypeProperty,$ct::ComboBox)))
$documentCondition=[System.Windows.Automation.PropertyCondition]::new($ae::ControlTypeProperty,$ct::Document)
$target=$null;$address=$null;$window=[IntPtr]::Zero;$id=$null;$useAddress=$false;$typingAddress=$false;$activeDoc=$null;$docId=$null;$matchedAddress=$false
# Only identify the foreground default browser, not other windows or tabs.
for($attempt=0;$attempt -lt 24;$attempt++){
 StopIfEscape
 try {
  $h=[PatyVisual]::GetForegroundWindow();[uint32]$processId=0;[void][PatyVisual]::GetWindowThreadProcessId($h,[ref]$processId)
  $proc=Get-Process -Id $processId
  if($proc.ProcessName -notmatch '^(chrome|msedge|firefox|brave|opera|vivaldi)$'){throw 'not browser'}
  $root=$ae::FromHandle($h)
  $edits=$root.FindAll($ts::Descendants,$editCondition)
  $addresses=@();$searches=@();$documents=@()
  foreach($e in $edits){
   try {
    if($e.Current.IsOffscreen -or !$e.Current.IsEnabled -or $e.Current.IsPassword){continue}
    $name=[string]$e.Current.Name;$aid=[string]$e.Current.AutomationId
    $under=UnderDocument $e
    # Exact nonce in a non-document browser control is stronger than a
    # locale-dependent name. Do not expose any observed control values.
    if(!$under -and (Home (Address $e))){$addresses+=,$e;continue}
    if($under -and ($name -match '^(Pesquisar|Pesquisa|Search|Buscar|Pesquisar no Google|Search Google|Pesquisa Google|Caixa de pesquisa)$' -or $aid -in @('APjFqb','q'))){
     if((ValueOf $e).Trim() -eq ''){$searches+=,$e}
    }
   } catch {continue}
  }
  if($addresses.Count -gt 1){$exact=@($addresses | Where-Object {$_.Current.ControlType -eq $ct::Edit});if($exact.Count -eq 1){$addresses=$exact}}
  if($searches.Count -gt 1){$exact=@($searches | Where-Object {$_.Current.ControlType -eq $ct::Edit});if($exact.Count -eq 1){$searches=$exact}}
  if($addresses.Count -eq 1){
   $matchedAddress=$true
   if($searches.Count -eq 1){$window=$h;$address=$addresses[0];$target=$searches[0];$id=Rid $target;break}
   # Modern Google can expose its search as a combobox or omit a page edit.
   # Fall back to the actual address/search bar only when the active public
   # document is also uniquely identifiable; bind both during every keystroke.
   if($attempt -ge 5){
    foreach($d in $root.FindAll($ts::Descendants,$documentCondition)){
     try {if(!$d.Current.IsOffscreen -and $d.Current.Name -match '^Google(?:$|\s*[-–—])'){$documents+=,$d}} catch {}
    }
    if($documents.Count -eq 1){$window=$h;$address=$addresses[0];$target=$address;$id=Rid $target;$activeDoc=$documents[0];$docId=Rid $activeDoc;$useAddress=$true;break}
   }
  }
 } catch {}
 Start-Sleep -Milliseconds 350
}
if($null -eq $target){if(!$matchedAddress){throw 'no marked browser address'};throw 'no verified blank search field'}
function CheckWindow {
 StopIfEscape
 if([PatyVisual]::GetForegroundWindow() -ne $window -or (!$typingAddress -and !(Home (Address $address))) -or $target.Current.IsOffscreen -or !$target.Current.IsEnabled -or $target.Current.IsPassword -or (Rid $target) -ne $id){throw 'focus or page changed'}
 if($useAddress -and ($activeDoc.Current.IsOffscreen -or (Rid $activeDoc) -ne $docId -or $activeDoc.Current.Name -notmatch '^Google(?:$|\s*[-–—])')){throw 'active document changed'}
}
function CheckFocus {CheckWindow;if((Rid ($ae::FocusedElement)) -ne $id){throw 'search focus changed'}}
CheckWindow
$rect=$target.Current.BoundingRectangle
if($rect.IsEmpty -or $rect.Width -lt 10 -or $rect.Height -lt 8){throw 'invalid field bounds'}
$x=[int]($rect.Left+$rect.Width/2);$y=[int]($rect.Top+$rect.Height/2)
$at=New-Object PatyVisual+Point;$at.X=$x;$at.Y=$y
if([PatyVisual]::GetAncestor([PatyVisual]::WindowFromPoint($at),2) -ne $window){throw 'field obscured'}
$start=New-Object PatyVisual+Point;if(![PatyVisual]::GetCursorPos([ref]$start)){throw 'no cursor'}
$lastX=$start.X;$lastY=$start.Y
for($i=1;$i -le 14;$i++){
 CheckWindow
 $current=New-Object PatyVisual+Point;[void][PatyVisual]::GetCursorPos([ref]$current)
 if([Math]::Abs($current.X-$lastX) -gt 3 -or [Math]::Abs($current.Y-$lastY) -gt 3){throw 'operator moved cursor'}
 $lastX=[int]($start.X+($x-$start.X)*$i/14);$lastY=[int]($start.Y+($y-$start.Y)*$i/14)
 if(![PatyVisual]::SetCursorPos($lastX,$lastY)){throw 'cursor refused'}
 Start-Sleep -Milliseconds 22
}
CheckWindow
$r=$target.Current.BoundingRectangle
$current=New-Object PatyVisual+Point;[void][PatyVisual]::GetCursorPos([ref]$current)
if(!$r.Contains($x,$y) -or $current.X -ne $x -or $current.Y -ne $y -or [PatyVisual]::GetAncestor([PatyVisual]::WindowFromPoint($at),2) -ne $window){throw 'field moved or obscured'}
[PatyVisual]::Click();Start-Sleep -Milliseconds 180;CheckFocus
if($useAddress){CheckFocus;[PatyVisual]::SelectAll();Start-Sleep -Milliseconds 100;CheckFocus}
elseif((ValueOf $target).Trim() -ne ''){throw 'field not empty'}
$typed=''
foreach($ch in $query.ToCharArray()){
 CheckFocus
 if(!$useAddress){if((ValueOf $target) -ne $typed){throw 'search text changed'}}
 # Omnibox can temporarily display inline autocomplete. Never submit unless
 # the final observed value is the exact user query; focus and document remain bound.
 $typingAddress=$useAddress

 [PatyVisual]::Character([uint16]$ch);$typed+=$ch;Start-Sleep -Milliseconds 45
}
CheckFocus;if((ValueOf $target) -ne $query){throw 'text not confirmed'}
[PatyVisual]::Enter()
# Prove only that this exact query arrived in the browser address bar; do not
# claim listings or read page contents. Stop if the foreground window changes.
for($j=0;$j -lt 18;$j++){
 StopIfEscape
 if([PatyVisual]::GetForegroundWindow() -ne $window){throw 'focus changed after search'}
 try {
  $v=Address $address
  if($v -match '^https://((www\.)?google\.com/search\?|(www\.)?bing\.com/search\?|duckduckgo\.com/\?)'){
   $part=([Uri]$v).Query.TrimStart('?').Split('&') | Where-Object {$_ -like 'q=*'} | Select-Object -First 1
   if($part -and [Uri]::UnescapeDataString($part.Substring(2).Replace('+',' ')) -eq $query){if($useAddress){[Console]::WriteLine('PATY_VISUAL_OK_ADDRESS')}else{[Console]::WriteLine('PATY_VISUAL_OK')};exit 0}
  }
 } catch {}
 Start-Sleep -Milliseconds 350
}
throw 'search navigation not verified'
} catch {
 $reason=switch -Regex ($_.Exception.Message) {
  'no marked browser address' {'NO_ADDRESS';break}
  'no verified blank search field' {'NO_FIELD';break}
  'focus|page changed|field obscured|field moved|document changed' {'FOCUS';break}
  'cursor' {'CURSOR';break}
  'text changed|text not confirmed|field not empty' {'TEXT';break}
  'search navigation not verified' {'NAVIGATION';break}
  'cancelled' {'CANCELLED';break}
  default {'UNAVAILABLE'}
 }
 [Console]::WriteLine('PATY_VISUAL_STOP '+$reason);exit 2
}
'''


def run_native_visual_search(query,cancel,checked,event,*,marker=None,process_factory=subprocess.Popen):
    """Run the static input worker only with an already-open public Google page.

    All worker output is a fixed status token, never URLs, credentials or input text.
    The parent polls authorization and cancellation while the worker runs.
    """
    query=_typed(query,240)
    if any(ord(c)<32 for c in query):raise OperatorError("Texto de pesquisa inválido.")
    checked()
    if not isinstance(marker,str) or len(marker)!=16 or any(c not in "0123456789abcdef" for c in marker):return False
    if os.name!="nt":return False
    event("Modo visual: identificando o campo de pesquisa na aba do navegador padrão. Não mexa no mouse durante a digitação; Esc interrompe.")
    ps=os.path.join(os.environ.get("SystemRoot",r"C:\Windows"),"System32","WindowsPowerShell","v1.0","powershell.exe")
    args=[ps,"-NoLogo","-NoProfile","-NonInteractive","-EncodedCommand",base64.b64encode(_SCRIPT.encode("utf-16-le")).decode("ascii")]
    proc=None
    try:
        proc=process_factory(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        data=json.dumps({"query":query,"marker":marker},ensure_ascii=False).encode("utf-8")
        deadline=time.monotonic()+45;first=True
        while True:
            checked()
            if cancel.is_set() or time.monotonic()>=deadline:raise OperatorError("Operação visual interrompida.")
            try:
                out,_=proc.communicate(input=data if first else None,timeout=.2)
                break
            except subprocess.TimeoutExpired:first=False
        checked()
        ok=proc.returncode==0 and out.strip() in (b"PATY_VISUAL_OK",b"PATY_VISUAL_OK_ADDRESS")
        reasons={b"PATY_VISUAL_STOP NO_ADDRESS":"o endereço marcado do navegador não foi reconhecido pela acessibilidade do Windows",b"PATY_VISUAL_STOP NO_FIELD":"campo de busca em branco ou documento Google ativo não identificado na aba marcada",b"PATY_VISUAL_STOP FOCUS":"janela, aba ou foco alterado",b"PATY_VISUAL_STOP CURSOR":"cursor movido ou indisponível",b"PATY_VISUAL_STOP TEXT":"texto alterado ou não confirmado",b"PATY_VISUAL_STOP NAVIGATION":"navegação não confirmada",b"PATY_VISUAL_STOP CANCELLED":"interrompido por Esc"}
        event(("Consulta digitada na barra de pesquisa do navegador e navegação confirmada." if out.strip()==b"PATY_VISUAL_OK_ADDRESS" else "Consulta digitada e navegação confirmada pelo navegador padrão.") if ok else "Operação visual pausada: "+reasons.get(out.strip(),"controle visual indisponível")+". A aba permanece aberta.")
        return ok
    except OSError:
        event("Controle visual indisponível no Windows. A aba permanece aberta.")
        return False
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill();proc.communicate()
