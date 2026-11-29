"""Optional background music ducking mixer using FFmpeg."""

from __future__ import annotations

import subprocess
from pathlib import Path

from aevora_studio.core.hardware import find_ffmpeg


class AudioMixEngine:
    """Mixes licensed background music quietly beneath primary narration."""

    def mix_with_ducked_music(
        self,
        narration_wav: Path,
        music_audio: Path,
        output_wav: Path,
        music_volume: float = 0.08,
    ) -> Path:
        """Mix narration with looped, ducked background music without distorting voice."""
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            raise RuntimeError("FFmpeg executable not found.")
        if not narration_wav.is_file():
            raise FileNotFoundError(f"Narration WAV not found: {narration_wav}")
        if not music_audio.is_file():
            raise FileNotFoundError(f"Background music file not found: {music_audio}")

        output_wav.parent.mkdir(parents=True, exist_ok=True)
        filter_complex = (
            f"[1:a]volume={music_volume:.3f},aloop=loop=-1:size=2e+09[bg];"
            f"[0:a][bg]amix=inputs=2:duration=first:dropout_transition=2,loudnorm=I=-16:TP=-1.5:LRA=11[out]"
        )
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-i",
                str(narration_wav),
                "-i",
                str(music_audio),
                "-filter_complex",
                filter_complex,
                "-map",
                "[out]",
                "-ar",
                "44100",
                "-ac",
                "1",
                str(output_wav),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        return output_wav
