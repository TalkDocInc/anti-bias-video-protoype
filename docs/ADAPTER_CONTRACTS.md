# External Model Adapter Contracts

The prototype does not vendor PersonaLive or Seed-VC. Instead, it loads small adapter modules from the Python environment.

## PersonaLive Video Adapter

Set `PERSONALIVE_DIR` to the external checkout for diagnostics, then set `ANTIBIAS_PERSONALIVE_ADAPTER` to an importable Python module.

The module must expose:

```python
def create_renderer(payload: dict) -> object:
    ...
```

The returned object must expose:

```python
name = "personalive-custom"

def render(frame):
    # frame is antibias.media.VideoFrame
    # return antibias.media.VideoFrame with RGB frame data
    ...
```

The payload contains `target`, `privacy`, `video`, and `audio` keys from `configs/prototype.yaml`.

## Seed-VC Audio Adapter

Set `SEED_VC_DIR` to the external checkout for diagnostics, then set `ANTIBIAS_SEEDVC_ADAPTER` to an importable Python module.

The module must expose:

```python
def create_converter(payload: dict) -> object:
    ...
```

The returned object must expose:

```python
name = "seedvc-custom"

def convert(chunk):
    # chunk is antibias.media.AudioChunk
    # return antibias.media.AudioChunk with converted PCM samples
    ...
```

Adapters must not persist raw frames, raw microphone samples, speaker embeddings, or transcripts unless the config explicitly enables a future audited storage mode.
