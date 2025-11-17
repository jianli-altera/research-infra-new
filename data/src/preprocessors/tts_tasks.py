"""Preprocessor for tts_tasks: Process flattened TTS task directories."""

from data.src.preprocessors.common import preprocess_flattened_tts_directories


def preprocess(input_dir: str, output_dir: str) -> dict:
    """Process flattened TTS task directories."""
    return preprocess_flattened_tts_directories(input_dir, output_dir)
