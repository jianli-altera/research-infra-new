"""Preprocessor for tts_drills: Extract drill_*/ folders from TTS categories."""

from data.src.preprocessors.common import preprocess_flattened_tts_directories


def preprocess(input_dir: str, output_dir: str) -> dict:
    """Process flattened TTS drill directories."""
    return preprocess_flattened_tts_directories(input_dir, output_dir)
