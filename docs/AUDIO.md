# Local speech tools

The `audio_ops` MCP server provides two local tools:

- `transcribe_audio` transcribes an audio file under `workspace/` with
  `faster-whisper`. It does not record from a microphone or modify the source
  audio. The default model runs on the CPU; inference stays local after its
  first-use download from Hugging Face.
- `speak_text` synthesizes a WAV file with a locally installed Piper voice. It
  only writes new files under `workspace/`; it does not overwrite existing
  files.

## Setup and use

Rebuild the mcpo image after installing the audio dependency:

```bash
docker compose build mcpo
docker compose up -d mcpo
```

Download the default Piper voice into the workspace:

```bash
docker compose exec mcpo python -m piper_tts.download_voices en_US-lessac-medium --data-dir /workspace/voices
```

Place an audio file in `workspace/` and call `transcribe_audio` with its path as
seen inside the mcpo container, for example `/workspace/meeting.wav`. Supported
formats are FLAC, M4A, MP3, OGG, WAV, and WebM. The default maximum file size is
25 MiB. An optional language code such as `en` can be provided.

Call `speak_text` with text and a new output path, for example
`/workspace/speech/answer.wav`. The output directory must already exist and
the output filename must be new.

## Configuration and limits

The mcpo configuration sets `AUDIO_DIRS=/workspace`,
`AUDIO_MAX_BYTES=26214400`, `HF_HOME=/workspace/.cache/huggingface`,
`WHISPER_MODEL=small`, `WHISPER_DEVICE=cpu`, and
`WHISPER_COMPUTE_TYPE=int8`. Piper uses
`PIPER_MODEL=/workspace/voices/en_US-lessac-medium.onnx` and
`PIPER_MAX_OUTPUT_BYTES=52428800`. Both tools resolve symlinks before checking
that paths stay inside an allowed directory. Do not mount directories
containing private recordings unless you intend to transcribe them. Whisper
model files are cached under `workspace/.cache/huggingface` and persist across
container rebuilds.

The first request downloads the configured Whisper model. If the endpoint is
offline and that model is not cached, transcription fails with an explicit
error. CPU transcription speed varies with audio duration and hardware. Piper
voice model files are not downloaded automatically; install the voice you want
and review its model card and license before use. The Piper package is GPL-3.0.

The returned transcript is model-generated and may contain recognition errors;
review it before relying on it.
