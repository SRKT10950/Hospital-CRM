param([string]$Command = 'status', [string]$TaskId = '')
$ErrorActionPreference = 'Stop'
if ($TaskId) { py -3 "$PSScriptRoot\factory.py" $Command $TaskId }
else { py -3 "$PSScriptRoot\factory.py" $Command }
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
