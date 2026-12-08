import contextlib
import os
import threading
from typing import Any

EMOTION_MODEL_NAME = "j-hartmann/emotion-english-distilroberta-base"
# The exact version of the model, so a change to it on Hugging Face can't change the voice styles (like "MAGI_MODEL_REVISION" in magi.py).
EMOTION_MODEL_REVISION = "0e1cd914e3d46199ed785853e12b57304e04178b"
# Its folder in the Hugging Face cache (shown in Settings → Storage).
EMOTION_CACHE_FOLDER = "models--j-hartmann--emotion-english-distilroberta-base"

# For each emotion the model can find, the Azure voice styles that fit it, best first. Not every Azure voice has every style, so the first one the voice actually has is used.
AZURE_STYLES_BY_EMOTION = {
    "anger": ["angry", "shouting", "disgruntled", "unfriendly", "envious"],
    "disgust": ["disgruntled", "unfriendly", "embarrassed", "envious"],
    "fear": [
        "terrified",
        "fearful",
        "shouting",
        "sorry",
        "shy",
        "whispering",
        "envious",
    ],
    "joy": [
        "cheerful",
        "excited",
        "affectionate",
        "gentle",
        "friendly",
        "relieved",
        "hopeful",
        "empathetic",
        "sports-commentary-excited",
        "lyrical",
    ],
    "neutral": [
        "calm",
        "serious",
        "chat",
        "newscast",
        "assistant",
        "customerservice",
        "narration-professional",
        "newscast-casual",
        "newscast-formal",
        "conversation",
        "poetry-reading",
        "chat-casual",
        "narration-relaxed",
        "sports-commentary",
        "documentary-narration",
        "livecommercial",
        "story",
        "advertisement-upbeat",
    ],
    "sadness": ["depressed", "sad", "sorry", "shy"],
    "surprise": ["excited", "embarrassed", "sports-commentary-excited"],
}


# How sure the model has to be before a line gets a voice style. Plain, emotionless sentences often get a low-confidence guess (e.g. "The meeting starts at noon." was 43% "fear"), and those are better read in the normal voice.
MIN_EMOTION_CONFIDENCE = 0.5


def get_emotion_model_device(magi_device):
    """
    Where the emotion model runs: the GPU Magi picked ("magi_device", see "magi.get_device"). On its own, transformers takes the first GPU, which can be one PyTorch can't run on (e.g. a PC's built-in graphics). On a Mac it runs on the CPU.
    """
    return magi_device if magi_device.startswith("cuda") else "cpu"


def load_emotion_pipeline():
    # Imported here so that transformers only loads when emotions are actually used.
    from huggingface_hub import try_to_load_from_cache
    from transformers import pipeline

    from panelyze.gui_classes.ProgressPanel import (
        DOWNLOAD_ONCE_DETAIL,
        format_size,
        show_extra_stage,
    )
    from panelyze.magi import get_device
    from panelyze.storage import EMOTION_DOWNLOAD_BYTES, get_hugging_face_cache
    from panelyze.utils import check_free_space, report_folder_download

    print(
        f"Loading the emotion model (the first time, this downloads {format_size(EMOTION_DOWNLOAD_BYTES)})..."
    )
    is_downloaded = isinstance(
        try_to_load_from_cache(
            EMOTION_MODEL_NAME,
            "pytorch_model.bin",
            revision=EMOTION_MODEL_REVISION,
            cache_dir=get_hugging_face_cache(),
        ),
        str,
    )
    if not is_downloaded:
        check_free_space(
            get_hugging_face_cache(), EMOTION_DOWNLOAD_BYTES, "the emotion model"
        )
    # Like Magi's download (see "load_full_magi_model" in magi.py): a step of its own in the Status view, with its progress.
    with (
        contextlib.nullcontext()
        if is_downloaded
        else show_extra_stage(
            "Downloading the emotion model (one time only)", DOWNLOAD_ONCE_DETAIL
        ),
        report_folder_download(
            "the emotion model",
            os.path.join(get_hugging_face_cache(), EMOTION_CACHE_FOLDER),
            EMOTION_DOWNLOAD_BYTES,
        ),
    ):
        return pipeline(
            "text-classification",
            model=EMOTION_MODEL_NAME,
            revision=EMOTION_MODEL_REVISION,
            device=get_emotion_model_device(get_device()),
        )


class EmotionAnalyzer:
    """
    Finds the emotion of a line of text (anger, joy, sadness, etc.) so Azure Text-to-Speech can read it in a matching voice style. Only used with Azure's "Auto (emotion of each line)" voice style.

    The emotion model (331 MB) is only loaded the first time it's needed. The first time ever, it's downloaded from Hugging Face automatically.
    """

    def __init__(self):
        self._emotion_pipeline = None
        self._loading_lock = threading.Lock()

    @property
    def emotion_pipeline(self):
        # A video makes several voice-over lines at the same time, and they'd all start loading the model at once, which breaks it ("Cannot copy out of meta tensor"). So the first one loads it and the others wait for it.
        with self._loading_lock:
            if self._emotion_pipeline is None:
                from panelyze.gui_classes.ProgressPanel import (
                    PYTORCH_LOAD_DETAIL,
                    show_extra_stage,
                )

                with show_extra_stage(
                    "Loading the emotion model into PyTorch", PYTORCH_LOAD_DETAIL
                ):
                    self._emotion_pipeline = load_emotion_pipeline()

        return self._emotion_pipeline

    def get_emotion(self, text):
        """
        The text's strongest emotion and how sure the model is (0 to 1).
        """
        # The model only reads about 512 words at a time. Longer text is cut off instead of raising an error.
        # A list with one {"label": ..., "score": ...} (its type isn't known to the type checker with every transformers version).
        result: Any = self.emotion_pipeline(text, truncation=True)
        return result[0]["label"], result[0]["score"]

    def get_voice_style(self, text, voice_styles):
        """
        The best Azure voice style for the text's emotion that the voice has (one of "voice_styles"), or "" (the normal voice) if none fits or the model isn't sure about the emotion.
        """
        emotion, confidence = self.get_emotion(text)

        if confidence < MIN_EMOTION_CONFIDENCE:
            return ""

        for style in AZURE_STYLES_BY_EMOTION.get(emotion, []):
            if style in voice_styles:
                return style

        return ""


# Made right away (it loads its model only when first used), so voice-over lines made at the same time can't each make their own.
_shared_emotion_analyzer = EmotionAnalyzer()


def get_emotion_analyzer():
    """
    The one EmotionAnalyzer the app shares, so its model is only loaded once.
    """
    return _shared_emotion_analyzer
