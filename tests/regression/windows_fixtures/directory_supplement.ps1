# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
# Call NativeWindowDiscovery.Supplement repeatedly against a directory worker with per-request reply delays.
param(
    [Parameter(Mandatory = $true)][string]$Driver,
    [Parameter(Mandatory = $true)][string]$Python,
    [string]$DelaySeconds = '1.5',
    [int]$Calls = 3,
    [int]$PauseMs = 0
)
$ErrorActionPreference = 'Stop'
$flags = [Reflection.BindingFlags]'NonPublic,Public,Static,Instance'
$assembly = [Reflection.Assembly]::LoadFrom($Driver)
$type = { param($name) $assembly.GetType("ComputerUse.Windows.$name", $true) }
$discovery = & $type 'NativeWindowDiscovery'
$childType = & $type 'NativeChildProcess'
$workerType = & $type 'INativeWorkerProcess'
$fake = Join-Path $PSScriptRoot 'directory_worker_fake.py'

$created = New-Object System.Collections.Generic.List[object]
$factory = {
    $child = [Activator]::CreateInstance($childType, $flags, $null, @("`"$fake`" $DelaySeconds", $Python), $null)
    $created.Add($child)
    $child
}.GetNewClosure()
$create = [System.Management.Automation.LanguagePrimitives]::ConvertTo(
    $factory, [Func``1].MakeGenericType($workerType))
$supplement = $discovery.GetMethod('Supplement', $flags)

$results = @()
try {
    for ($n = 0; $n -lt $Calls; $n++) {
        $request = [Activator]::CreateInstance((& $type 'Request'), $flags, $null,
            @([Threading.CancellationToken]::None, 10000, $false), $null)
        $notes = [System.Collections.Generic.List[string]]::new()
        $arguments = [object[]]::new(4)
        $arguments[0] = $request
        $arguments[1] = $notes
        $arguments[3] = $create
        $watch = [Diagnostics.Stopwatch]::StartNew()
        $snapshot = $supplement.Invoke($null, $arguments)
        $discovery.GetMethod('Release', $flags).Invoke($null, @()) | Out-Null
        $results += [pscustomobject]@{
            ms = $watch.ElapsedMilliseconds
            snapshot = $snapshot -ne $null
            notes = @($notes)
        }
        if ($PauseMs -gt 0) { Start-Sleep -Milliseconds $PauseMs }
    }
} finally {
    $discovery.GetMethod('Close', $flags).Invoke($null, @()) | Out-Null
}
[pscustomobject]@{ workers = $created.Count; calls = $results } | ConvertTo-Json -Compress -Depth 4
