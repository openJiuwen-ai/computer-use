# Copyright (c) Huawei Technologies Co., Ltd. 2026. All rights reserved.
"""Select one continuous waveform before transcription. No speaker identity survives a phrase."""

import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from time import monotonic

import numpy as np

from .pcm import RATE

# Bound inference even for a minute-long utterance. The shared part of consecutive
# windows lets us follow the same voice when the separator swaps its output order.
_WINDOW = 3 * RATE
_CONTEXT = RATE
_FADE = RATE // 100


@dataclass(frozen=True)
class Selection:
    pcm: bytes
    uncertain: bool


def _level(samples):
    frames = np.pad(samples, (0, -samples.size % 640)).reshape(-1, 640)
    rms = np.sqrt(np.mean(frames**2, axis=1))
    active = rms[rms > 0.05 * rms.max()]
    return float(np.percentile(active, 90)) if active.size else 0.0


def _similarity(reference, tracks):
    ref = reference - reference.mean()
    clips = tracks[:, : len(ref)]
    scale = np.linalg.norm(clips, axis=1) * np.linalg.norm(ref)
    return np.abs(clips @ ref) / np.maximum(scale, 1e-8)


def choose_track(mixture, tracks, reference=None, embedding=None):
    """Undo arbitrary gain and polarity before comparing active, not total, energy."""
    gains, _, rank, _ = np.linalg.lstsq(tracks.T, mixture, rcond=1e-4)
    sources = tracks * gains[:, None] if rank == 2 else tracks
    if reference is not None and len(reference) >= RATE // 10:
        score = _similarity(reference, sources)
        if max(score) >= 0.35 and abs(score[0] - score[1]) > 0.1:
            return sources[score.argmax()], False
    if embedding is not None:
        index = embedding(sources)
        if index is not None:
            return sources[index], False
    levels = [_level(x) for x in sources]
    # About 3 dB. A tie can use a little more context, never a second transcript.
    return sources[np.argmax(levels)], min(levels) * 1.41 >= max(levels)


def _samples(pcm):
    return np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768


class SpeakerSelector:
    """Warm CPU models shared by a worker, with no mutable per-utterance state."""

    def __init__(self, model: Path, cam: Path | None = None):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        options.add_session_config_entry("session.intra_op.allow_spinning", "0")
        self.session = ort.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="voice-separation")
        self.extractor = None
        if cam:
            import sherpa_onnx as sherpa

            config = sherpa.SpeakerEmbeddingExtractorConfig(model=str(cam), num_threads=2, provider="cpu")
            self.extractor = sherpa.SpeakerEmbeddingExtractor(config)

    def _embed(self, audio):
        stream = self.extractor.create_stream()
        stream.accept_waveform(RATE, np.ascontiguousarray(audio, dtype=np.float32))
        stream.input_finished()
        if not self.extractor.is_ready(stream):
            return None
        vector = np.asarray(self.extractor.compute(stream))
        return vector / max(np.linalg.norm(vector), 1e-8)

    def different_voice(self, before, after):
        """Check a VAD pause only. Lack of usable speech is not a speaker change."""
        if self.extractor is None:
            return False

        def voiced(pcm):
            signal = _samples(pcm)
            activity = np.flatnonzero(np.abs(signal) > 0.01)
            if not activity.size:
                return signal[:0]
            start, stop = activity[0], activity[-1] + 1
            return signal[start:stop]

        left, right = voiced(before), voiced(after)
        if len(right) < RATE // 2:
            return None
        if len(left) < RATE // 2:
            return False
        # A low similarity is meaningful only when both sides contain speech.
        try:
            previous_start = -2 * RATE
            prev = self._embed(left[previous_start:])
            current = self._embed(right[:RATE])
        except (ValueError, RuntimeError):
            return False
        return bool(prev is not None and current is not None and prev @ current < 0.22)

    def _match(self, clean, tracks):
        ref = self._embed(clean)
        candidates = [self._embed(track) for track in tracks]
        if ref is None or any(v is None for v in candidates):
            return None
        scores = np.stack(candidates) @ ref
        if max(scores) >= 0.35 and abs(scores[0] - scores[1]) >= 0.1:
            return int(scores.argmax())
        return None

    def select(self, pcm, first, last, previous, deadline):
        # Work on immutable snapshots. A late result has no access to live phrase
        # state, and an expired queued job never starts another inference.
        job = self.pool.submit(self._select, pcm, first, last, previous, deadline)
        try:
            return job.result(timeout=max(0, deadline - monotonic()))
        except TimeoutError:
            job.cancel()
            return None
        except Exception:
            logging.getLogger(__name__).exception("双人语音分离失败")
            # ONNX Runtime uses different exception classes for different providers.
            # Fail just this snapshot. Never substitute the known mixed waveform.
            return None

    def _select(self, pcm, first, last, previous, deadline):
        if monotonic() >= deadline:
            return None
        # A quieter speaker can continue alone after the main command ("cancel").
        # Never splice that unverified tail back onto the selected voice. Skip
        # only digital silence beyond the last voiced part of the window.
        active = np.flatnonzero(np.frombuffer(pcm, dtype="<i2"))
        end = min(len(pcm) // 2, max(last, int(active[-1]) + 1 if active.size else 0))
        # Overlap becomes audible before two independent pitches are stable.
        # Keep some clean lead-in in the window for late, loud interjections.
        first = max(RATE // 2, first - 3 * RATE // 10) if first >= RATE // 2 else first
        # A trailing silence shouldn't re-run exactly the same separator window.
        end_byte = 2 * end
        if previous and len(previous.pcm) >= end_byte and not previous.uncertain:
            return Selection(previous.pcm[:end_byte] + pcm[end_byte:], False)

        # A long first snapshot or skipped previews can leave a gap before the
        # newest window. Work backwards to the covered prefix, then select in
        # time order so every window shares audio with the preceding choice.
        covered = len(previous.pcm) // 2 if previous else first
        stops = [end]
        while stops[-1] - _WINDOW > max(0, covered - RATE // 10):
            stops.append(stops[-1] - (_WINDOW - _CONTEXT))
        for stop in reversed(stops):
            if monotonic() >= deadline:
                return None
            previous = self._select_window(pcm, first, stop, previous)
            if previous is None or len(previous.pcm) != 2 * stop or monotonic() >= deadline:
                return None
        return Selection(previous.pcm + pcm[end_byte:], previous.uncertain)

    def _select_window(self, pcm, first, end, previous):
        begin = max(0, first - _CONTEXT, end - _WINDOW)
        old = previous.pcm if previous else pcm
        first_byte, end_byte = 2 * begin, 2 * end
        mixture = _samples(pcm[first_byte:end_byte])
        x = np.pad(mixture, (0, -len(mixture) % 16))
        tracks = self.session.run(None, {"mixture": x[None]})[0][0, :, : len(mixture)]
        if tracks.shape != (2, len(mixture)) or not np.isfinite(tracks).all():
            return None
        # Only trust a pre-overlap reference if it contains independent speech.
        shared = min(len(old) // 2, end) if previous else (first if first >= RATE // 2 else 0)
        shared_end = 2 * shared
        reference = _samples(old[first_byte:shared_end]) if shared > begin else None
        embedding = None
        if self.extractor and first >= RATE // 2:

            def embedding(parts):
                ref_start, ref_end = 2 * max(0, first - RATE * 2), 2 * first
                return self._match(_samples(pcm[ref_start:ref_end]), parts)

        selected, uncertain = choose_track(mixture, tracks, reference, embedding)
        peak = float(np.max(np.abs(selected)))
        if not np.isfinite(peak) or peak < 1e-7:
            return None
        if begin == 0 and not first:
            selected = selected * (0.82 / peak)
        # Preserve the original clean prefix and the already selected part before a
        # rolling window. Cross-fade at the seam rather than concatenating onsets.
        keep = max(begin, first - RATE // 10)
        keep_bytes = 2 * keep
        start = keep - begin
        data = selected[start:].copy()
        fade = min(_FADE, len(data), len(old) // 2 - keep) if keep else 0
        if fade > 0:
            weight = np.linspace(0, 1, fade, dtype=np.float32)
            fade_end = 2 * (keep + fade)
            data[:fade] = data[:fade] * weight + _samples(old[keep_bytes:fade_end]) * (1 - weight)
        chosen = np.clip(data * 32768, -32768, 32767).astype("<i2").tobytes()
        return Selection(old[:keep_bytes] + chosen, uncertain)
