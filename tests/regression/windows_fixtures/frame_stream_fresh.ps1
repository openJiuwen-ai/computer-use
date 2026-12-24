# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
# Ask FrameStreamHost.WaitFresh whether a confirmed stream frame may stand in for pixels after an input.
param(
    [Parameter(Mandatory = $true)][string]$Driver
)
$ErrorActionPreference = 'Stop'
$flags = [Reflection.BindingFlags]'NonPublic,Public,Static,Instance'
$assembly = [Reflection.Assembly]::LoadFrom($Driver)
$type = { param($name) $assembly.GetType("ComputerUse.Windows.$name", $true) }
$hostType = & $type 'FrameStreamHost'
$native = & $type 'Native'
$epoch = New-Object DateTime 1970, 1, 1, 0, 0, 0, ([DateTimeKind]::Utc)
$utcNs = { ([DateTime]::UtcNow - $epoch).Ticks * 100 }

$name = 'cua-fresh-' + [Guid]::NewGuid().ToString('N')
$map = [IO.MemoryMappedFiles.MemoryMappedFile]::CreateNew($name, 4096)
$view = $map.CreateViewAccessor(0, 256)
try {
    $view.Write(0, [uint32]0x31465543)
    $view.Write(76, [uint32]0)
    $view.Write(32, [uint64]1)
    $frameHost = [Activator]::CreateInstance($hostType, $true)
    $started = New-Object 'System.Collections.Generic.Dictionary[string,object]'
    $started['name'] = $name
    $hostType.GetField('started', $flags).SetValue($frameHost, $started)
    $waitFresh = $hostType.GetMethod('WaitFresh', $flags)
    $wait = {
        $request = [Activator]::CreateInstance((& $type 'Request'), $flags, $null,
            @([Threading.CancellationToken]::None, 10000, $false), $null)
        [bool]$waitFresh.Invoke($frameHost, @($request))
    }

    # The only confirmed frame predates the input and no newer frame arrives.
    $view.Write(48, [long](& $utcNs) - 10000000000)
    $native.GetMethod('NoteVisualInput', $flags).Invoke($null, @()) | Out-Null
    $stale = & $wait

    # A frame confirmed after the input is the post-input picture.
    $native.GetMethod('NoteVisualInput', $flags).Invoke($null, @()) | Out-Null
    $view.Write(48, [long](& $utcNs) + 1000000000)
    $fresh = & $wait

    $hostType.GetField('mappedFile', $flags).GetValue($frameHost).Dispose()
    [pscustomobject]@{ stale = $stale; fresh = $fresh } | ConvertTo-Json -Compress
} finally {
    $view.Dispose()
    $map.Dispose()
}
