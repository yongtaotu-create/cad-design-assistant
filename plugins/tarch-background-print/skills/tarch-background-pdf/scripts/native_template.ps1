$ErrorActionPreference='Stop'
Add-Type -TypeDefinition @'
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class DesktopProbe {
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint p);
 [DllImport("user32.dll")] public static extern IntPtr GetThreadDesktop(uint t);
 [DllImport("user32.dll", CharSet=CharSet.Unicode, SetLastError=true)] public static extern bool GetUserObjectInformation(IntPtr h, int index, StringBuilder name, uint length, out uint needed);
}
'@
$before=@(Get-Process acad -ErrorAction SilentlyContinue | ForEach-Object {$_.Id})
$app=$null;$pidValue=0
try {
 $app=New-Object -ComObject AutoCAD.Application.23.1
 $new=@(Get-Process acad -ErrorAction SilentlyContinue | Where-Object {$before -notcontains $_.Id})
 if($new.Count -ne 1){throw ('Cannot uniquely identify new process: '+$new.Count)}
 $pidValue=$new[0].Id
 $cmd=(Get-CimInstance Win32_Process -Filter "ProcessId=$pidValue").CommandLine
 if($cmd -notmatch '/Automation'){throw 'New process is not the automation instance'}
 $names=@()
 foreach($t in $new[0].Threads){
  $desk=[DesktopProbe]::GetThreadDesktop([uint32]$t.Id);$buf=New-Object System.Text.StringBuilder 256;$needed=[uint32]0
  if([DesktopProbe]::GetUserObjectInformation($desk,2,$buf,512,[ref]$needed)){$names+= $buf.ToString()}
 }
 $result='before='+($before -join ',')+'; appPid='+$pidValue+'; desktops='+($names | Select-Object -Unique)+'; command='+$cmd
 Set-Content -LiteralPath __LOG__ -Value $result -Encoding UTF8
 if(-not ($names | Where-Object {$_.StartsWith('CodexJinhai_')})){throw 'New CAD process is not on the isolated desktop'}
 Start-Sleep -Seconds 12
 Add-Content -LiteralPath __LOG__ -Value 'ADD-START' -Encoding UTF8
 $doc=$app.Documents.Add('C:\Tangent\TArchT20V7\sys23x64\acad.dwt')
 $doc.SaveAs(__ANCHOR__)
 Add-Content -LiteralPath __LOG__ -Value ('ANCHOR-SAVED '+$doc.Name) -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value ('ADD-OK '+$doc.Name) -Encoding UTF8
 $doc.SetVariable('FILEDIA',0);$doc.SetVariable('CMDDIA',0)
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-00-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_kernal.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-00-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-01-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_utility.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-01-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-02-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_initstart.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-02-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-03-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_UIFrame.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-03-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-04-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_common.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-04-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-05-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch3_kernal.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-05-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-06-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_kerncmd.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-06-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-07-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_annotate.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-07-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-08-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_toolcmd.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-08-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-09-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_elevation.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-09-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-10-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_pipewire.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-10-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-11-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_pipebase.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-11-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-12-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_collision.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-12-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-13-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_structure.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-13-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-14-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_siteplan.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-14-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-15-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_public.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-15-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-16-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_blklib.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-16-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-17-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_elevation.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-17-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-18-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_3dsolids.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-18-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-19-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_interior.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-19-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-20-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_TgEdit.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-20-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-21-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_TgInterior.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-21-SENT' -Encoding UTF8
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-22-START' -Encoding UTF8
 $doc.SendCommand('(setq bg-result (arxload "C:/Tangent/TArchT20V7/sys23x64/tch_TgTool.arx" "LOAD-FAILED"))'+"`n")
 Add-Content -LiteralPath __LOG__ -Value 'MODULE-22-SENT' -Encoding UTF8
 Start-Sleep -Seconds 8
 Add-Content -LiteralPath __LOG__ -Value 'MODULES-READY' -Encoding UTF8
 $all=Get-Content -LiteralPath __PLAN__ -Raw -Encoding UTF8 | ConvertFrom-Json
 $fontMap=Get-Content -LiteralPath __FONTMAP__ -Raw -Encoding UTF8 | ConvertFrom-Json
 $previous='';$target=$null
 foreach($job in $all){
  if($job.file -ne $previous){
   Add-Content -LiteralPath __LOG__ -Value ('OPEN-DOCUMENTS-BEFORE '+$app.Documents.Count) -Encoding UTF8
   Add-Content -LiteralPath __LOG__ -Value ('OPEN '+$job.file) -Encoding UTF8
   $target=$app.Documents.Open($job.file,$true);$target.Activate()
   Add-Content -LiteralPath __LOG__ -Value ('OPEN-DOCUMENTS-AFTER '+$app.Documents.Count+' ACTIVE '+$app.ActiveDocument.Name+' PID '+$pidValue) -Encoding UTF8
   if(-not $job.native_verified){
    $proxies=0;foreach($e in $target.ModelSpace){if($e.ObjectName -eq 'AcDbProxyEntity'){$proxies++}}
    Add-Content -LiteralPath __LOG__ -Value ('PROXIES='+$proxies) -Encoding UTF8
    if($proxies -gt 0){throw 'Unresolved proxy objects'}
   } else {Add-Content -LiteralPath __LOG__ -Value 'SOURCE-HASH-MATCH verified original native DWG' -Encoding UTF8}
   foreach($style in $target.TextStyles){
    foreach($entry in $fontMap.PSObject.Properties){
     if([System.IO.Path]::GetFileName([string]$style.FontFile) -ieq $entry.Name){
      $style.FontFile=[string]$entry.Value
      Add-Content -LiteralPath __LOG__ -Value ('FONT-FALLBACK '+$style.Name+' '+$entry.Name+' -> '+$entry.Value) -Encoding UTF8
     }
    }
   }
   $target.SetVariable('BACKGROUNDPLOT',0)
   $previous=$job.file
  }
  $layout=$target.Layouts.Item($job.layout);$target.ActiveLayout=$layout
  if($job.layout -ne 'Model'){$target.MSpace=$false}
  $layout.ConfigName=__PC3NAME__;$layout.RefreshPlotDeviceInfo();$layout.CanonicalMediaName=$job.media
  $layout.PaperUnits=1;$layout.PlotRotation=0
  $lower=[double[]]@($job.window[0],$job.window[1]);$upper=[double[]]@($job.window[2],$job.window[3])
  $layout.SetWindowToPlot($lower,$upper);$layout.PlotType=4;$layout.UseStandardScale=$false
  $layout.SetCustomScale([double]$job.width,([double]$job.window[2]-[double]$job.window[0]))
  $layout.CenterPlot=$true;$layout.StyleSheet=$job.style;$layout.PlotWithPlotStyles=$true;$layout.PlotWithLineweights=$true;$layout.ScaleLineweights=$false
  $target.Regen(1)
  Add-Content -LiteralPath __LOG__ -Value ('PLOT-START '+$job.sheet) -Encoding UTF8
  $ok=$target.Plot.PlotToFile($job.output)
  Add-Content -LiteralPath __LOG__ -Value ('PLOT-RESULT '+$job.sheet+' '+$ok) -Encoding UTF8
  if(-not $ok -or -not (Test-Path -LiteralPath $job.output)){throw ('Plot failed '+$job.sheet)}
 }
 Add-Content -LiteralPath __LOG__ -Value ('DOCUMENTS-AT-END '+$app.Documents.Count+' PID '+$pidValue) -Encoding UTF8
 foreach($opened in @($app.Documents)){try {$opened.Close($false)} catch {}}
 Add-Content -LiteralPath __LOG__ -Value 'BATCH-COMPLETE' -Encoding UTF8
} catch {Add-Content -LiteralPath __LOG__ -Value ('ERROR: '+$_.Exception.ToString()+' LINE '+$_.ScriptStackTrace) -Encoding UTF8;exit 1}
finally {if($app -and $pidValue -ne 0 -and $before -notcontains $pidValue){try {$app.Quit()}catch{};Stop-Process -Id $pidValue -Force -ErrorAction SilentlyContinue}}
