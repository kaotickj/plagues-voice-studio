# Captions (Voice Studio plugin API 1)

Open **Plugins → Captions**, choose a local audio or video recording, choose
**Generate captions**, then edit the text/timing and **Export SRT**. It does not
modify the recording or upload anything.

## Where the words and timings come from

- **Typed script:** Choose the finalized WAV and its matching Voice Studio
  JSON, or paste the exact spoken script. Captions verifies the JSON against the
  WAV's SHA-256 and uses `spoken_text` (or `script`). The English Broadcast
  Station CPU forced aligner measures that wording against the final WAV.
  It rejects missing/mismatched checksums and weak alignments. Uncheck **Use
  matching WAV JSON** to ignore an old sidecar and transcribe instead.
- **Speak As without a typed script:** If the verified JSON has a machine
  `transcript`, the text is an editable draft even when timed by forced
  alignment. If a verified original recording is available, Captions can
  transcribe it and align the draft against the final converted WAV. Otherwise
  it transcribes the final recording itself. If draft realignment is
  unavailable/unsuitable, it uses only Whisper timings from the final
  recording, never microphone timestamps as replacement final timings.
- **Optional Cohere GPU recognition:** When the local Handy executable and
  Cohere Transcribe Q8 model are already installed, select **Use installed
  Cohere Transcribe (GPU)**. Captions requests Vulkan device 0 and rejects a
  CPU binding. Cohere returns words without timestamps, so the installed CPU
  forced aligner must produce valid timings before Captions offers an SRT.
  If alignment fails or is outside its limits, no timed draft is published.
- Review wording and timing against playback before publishing. An acoustic
  score is not proof of accuracy. The last successful draft for the same
  selected file remains available after a failure or cancellation.

## Local runtimes and explicit export

FFmpeg and an installed local runtime are required; nothing is downloaded.
Whisper supports English and multilingual auto-detection with compatible
existing weights. The optional Cohere Q8 route uses Handy's local headless
transcription command with its already downloaded model; it is off by default.
The optional English Broadcast Station forced aligner uses
four CPU threads, a local wav2vec2 checkpoint and installed Torch/TorchAudio.
This bounded pass supports up to two minutes and 1,800 script characters.
Outside those limits, unassisted recognition can still provide a draft;
authoritative supplied text is never spread across invented timings. Set
`PVS_CAPTIONS_CTC_PYTHON`, `PVS_CAPTIONS_CTC_SITE`, `PVS_CAPTIONS_CTC_SRC`,
and `PVS_CAPTIONS_CTC_MODEL` only to already trusted compatible local paths.
The optional shared/source path setup is verified on Debian; Windows
forced-alignment packaging/runtime has not been verified.

An explicit export integration can run `python3 -I -B captions_export.py
--audio recording.wav [--sidecar recording.json | --ignore-sidecar |
--script-file exact.txt | --draft-file mic-asr.txt] [--engine cohere]` on a separate worker. It saves a new sibling SRT
without replacing an existing file and reports audio SHA-256 and
text/timing provenance as JSON on stdout (no transcript text). `build_captions`
returns the actual validated cue objects, and `save_new_srt` can publish
them separately. This never runs for previews or starts during playback.
Tool intermediates are private and deleted. The Voice Studio JSON is
never changed.

Upload reference: [YouTube supported caption formats](https://support.google.com/youtube/answer/2734698), [Rumble supported caption formats](https://rumble.support/help/closed-captioning-subtitles-accepted-formats). This is not live captioning.
