# Creates the speech WAV files (next to this script) with Windows' built-in text-to-speech.
# Used as the fake microphone in tests/summary.spec.ts, because the laptop mic doesn't work.
#
# Run from anywhere:  powershell -NoProfile -ExecutionPolicy Bypass -File frontend/tests/fixtures/make-speech.ps1
#
# Each file is: 8 s of silence, the sentence ONCE, then silence up to 45 s in total.
# Chrome starts playing the file when the caller turns on the mic (a few seconds BEFORE
# the call is connected and the recording starts), and plays it in a loop. So:
# - the silence BEFORE the sentence makes sure the recording has started when it is said;
# - the silence AFTER it makes sure the loop doesn't say it again during the call.
# (A sentence repeated word for word made Whisper retry with random guesses, which
# sometimes lost most of the call: see backend/app/services/ai/README.md.)
# Keep LEAD_SILENCE_SECONDS in sync with LEAD_SILENCE_MS in tests/summary.spec.ts.

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Speech

$LEAD_SILENCE_SECONDS = 8
$TOTAL_SECONDS = 45

# File name -> what is said (English only)
$speeches = [ordered]@{
    "speech.wav"       = "Hi, let's meet on Friday at 3 pm to finish the project report."
    "speech-notes.wav" = "Can you send me the lecture notes by tonight? Also, the exam is on Monday at 10 am in room 204."
    "speech-trip.wav"  = "We are going to Ooty this Saturday. Please bring warm clothes, and the bus leaves at 6 am from the college gate."
}

# WAV format Chrome accepts for a fake microphone: 48 kHz, 16-bit PCM, mono
$sampleRate = 48000
$bytesPerSecond = $sampleRate * 2 # 16-bit mono = 2 bytes per sample
$format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(
    $sampleRate,
    [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
    [System.Speech.AudioFormat.AudioChannel]::Mono
)

# Write raw 16-bit mono PCM bytes as a WAV file (standard 44-byte header)
function Write-Wav([string]$path, [byte[]]$pcm) {
    $file = [System.IO.File]::Create($path)
    $w = New-Object System.IO.BinaryWriter($file)
    try {
        $w.Write([System.Text.Encoding]::ASCII.GetBytes("RIFF")); $w.Write([int](36 + $pcm.Length))
        $w.Write([System.Text.Encoding]::ASCII.GetBytes("WAVEfmt ")); $w.Write([int]16)
        $w.Write([int16]1); $w.Write([int16]1) # PCM, mono
        $w.Write([int]$sampleRate); $w.Write([int]$bytesPerSecond)
        $w.Write([int16]2); $w.Write([int16]16) # block align, bits per sample
        $w.Write([System.Text.Encoding]::ASCII.GetBytes("data")); $w.Write([int]$pcm.Length)
        $w.Write($pcm)
    }
    finally {
        $w.Dispose()
    }
}

foreach ($fileName in $speeches.Keys) {
    $outFile = Join-Path $PSScriptRoot $fileName
    $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
    $speech = New-Object System.IO.MemoryStream
    try {
        $voices = $synth.GetInstalledVoices() | Where-Object { $_.Enabled }
        if (-not $voices) {
            throw "No text-to-speech voice is installed (Settings > Time & language > Speech)."
        }
        # Prefer a US English voice; otherwise use whatever English voice is installed
        $voice = $voices | Where-Object { $_.VoiceInfo.Culture.Name -eq "en-US" } | Select-Object -First 1
        if (-not $voice) { $voice = $voices | Where-Object { $_.VoiceInfo.Culture.Name -like "en-*" } | Select-Object -First 1 }
        if (-not $voice) { throw "No English text-to-speech voice is installed." }
        $synth.SelectVoice($voice.VoiceInfo.Name)
        $synth.Rate = -1 # a little slower than normal: easier for Whisper

        # The speech as raw PCM (no WAV header), so we can add silence around it
        $synth.SetOutputToAudioStream($speech, $format)
        $synth.Speak($speeches[$fileName])
        $speechBytes = $speech.ToArray()
    }
    finally {
        $synth.Dispose()
        $speech.Dispose()
    }

    $totalBytes = $TOTAL_SECONDS * $bytesPerSecond
    $leadBytes = $LEAD_SILENCE_SECONDS * $bytesPerSecond
    if ($leadBytes + $speechBytes.Length -gt $totalBytes) { throw "$fileName is too long for $TOTAL_SECONDS s." }
    $pcm = New-Object byte[] $totalBytes # all zeros = silence
    [Array]::Copy($speechBytes, 0, $pcm, $leadBytes, $speechBytes.Length)
    Write-Wav $outFile $pcm

    $speechSeconds = [math]::Round($speechBytes.Length / $bytesPerSecond, 1)
    Write-Host "Saved $outFile ($LEAD_SILENCE_SECONDS s silence, $speechSeconds s speech, $TOTAL_SECONDS s in total) using voice '$($voice.VoiceInfo.Name)'"
}
