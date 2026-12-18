param([string]$Json,[string]$OutDir)
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice("Microsoft Hanhan Desktop")
$s.Rate = 1
New-Item -ItemType Directory -Force $OutDir | Out-Null
$scenes = Get-Content $Json -Raw -Encoding UTF8 | ConvertFrom-Json
foreach ($sc in $scenes) {
  $s.SetOutputToWaveFile((Join-Path $OutDir ($sc.id + ".wav")))
  $s.Speak($sc.text)
}
$s.Dispose()
