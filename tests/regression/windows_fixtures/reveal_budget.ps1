# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
# Restore a minimized window through the driver's NativeWindowDocument.Reveal with too little request budget.
param([Parameter(Mandatory = $true)][string]$Driver, [int]$BudgetMs = 100)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -Namespace Probe -Name User32 -MemberDefinition @'
[DllImport("user32.dll")] public static extern bool ShowWindow(System.IntPtr h, int cmd);
[DllImport("user32.dll")] public static extern bool IsIconic(System.IntPtr h);
'@
$flags = [Reflection.BindingFlags]'NonPublic,Public,Static,Instance'
$assembly = [Reflection.Assembly]::LoadFrom($Driver)
$type = { param($name) $assembly.GetType("ComputerUse.Windows.$name", $true) }

$form = New-Object System.Windows.Forms.Form
$form.ShowInTaskbar = $false
$form.Text = 'CUA reveal budget fixture'
$handle = $form.Handle
[Probe.User32]::ShowWindow($handle, 7) | Out-Null  # SW_SHOWMINNOACTIVE: visible, minimized, not activated
$minimizedBefore = [Probe.User32]::IsIconic($handle)
try {
    (& $type 'Native').GetField('GenerationTrackingAvailable', $flags).SetValue($null, $true)
    $window = [Activator]::CreateInstance((& $type 'Window'), $true)
    $windowType = $window.GetType()
    $windowType.GetField('Handle', $flags).SetValue($window, $handle)
    $windowType.GetField('Pid', $flags).SetValue($window, [uint32]$PID)
    $windowType.GetField('Started', $flags).SetValue($window, (Get-Process -Id $PID).StartTime.ToUniversalTime().Ticks)
    $request = [Activator]::CreateInstance((& $type 'Request'), $flags, $null,
        @([Threading.CancellationToken]::None, $BudgetMs, $false), $null)
    $code = $null
    try {
        (& $type 'NativeWindowDocument').GetMethod('Reveal', $flags).Invoke($null, @($window, $request)) | Out-Null
    } catch {
        $failure = $_.Exception
        while ($failure -ne $null -and $failure.GetType().FullName -ne 'ComputerUse.Windows.Failure') {
            $failure = $failure.InnerException
        }
        if ($failure -eq $null) { throw }
        $code = $failure.GetType().GetField('Code', $flags).GetValue($failure)
    }
    [pscustomobject]@{
        minimizedBefore = $minimizedBefore
        code = $code
        effect = $request.GetType().GetField('Effect', $flags).GetValue($request)
        minimizedAfter = [Probe.User32]::IsIconic($handle)
    } | ConvertTo-Json -Compress
} finally {
    $form.Dispose()
}
