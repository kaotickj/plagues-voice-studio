# Captions (Voice Studio plugin API 1)

Open **Plugins → Captions**, choose a local audio or video file, and select
**Generate captions**. Edit the timed text, then choose **Export SRT**. Upload
the reviewed UTF-8 SRT wherever the publisher accepts standard SubRip captions.
The plugin does not upload anything or change the recording.

Needs FFmpeg and an already installed local Whisper runtime. English uses
existing faster-whisper/small.en when detected. Otherwise, use an installed
trusted whisper-cli and local Whisper GGML weights; browse if not detected.
The CLI also offers multilingual auto-detection. Nothing is downloaded or
bundled. CPU only, four threads, first
audio stream; no video editing. Temporary decoded audio and machine timing
files are deleted when the job finishes or is canceled. If regeneration fails,
the prior reviewed draft for the same file stays available.

The optional matching script is conservative punctuation/case recovery, not
forced alignment: every normalized word must agree, in order, with Whisper.
If it does not, the editable transcript is kept rather than distributing
script text over estimated or invented times. Whisper cue times are estimates;
review them against playback before publishing.

Upload reference: [YouTube supported caption formats](https://support.google.com/youtube/answer/2734698), [Rumble supported caption formats](https://rumble.support/help/closed-captioning-subtitles-accepted-formats). This is not live captioning.
