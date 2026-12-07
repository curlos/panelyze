"""
Data models for manga, chapters, and configuration.
"""

import re
from dataclasses import dataclass, field
from typing import Optional
from enum import Enum


def _safe_path_component(value: str, max_length: int, fallback: str) -> str:
    """Return a filesystem-safe path component."""
    # Panelyze patch: only the characters a folder name can't have are removed; everything else (case, "#", "!", accents) stays as the site has it.
    safe = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", value)
    safe = re.sub(r"\s+", " ", safe).strip().strip(" .")
    # Panelyze patch: a name that's too long ends with "…" (one letter; Windows drops dots at the end of a folder name), so it's clear it was cut.
    if len(safe) > max_length:
        safe = safe[: max_length - 1].rstrip(" .") + "…"
    return safe or fallback


class OutputFormat(str, Enum):
    """Supported output formats."""
    IMAGES = "images"
    PDF = "pdf"
    CBZ = "cbz"


@dataclass(frozen=True)
class MangaSummary:
    """Compact manga row used by discovery/search views."""

    manga_id: Optional[int] = None
    manga_code: str = ""
    title: str = "Unknown"
    poster_url: str = ""
    manga_type: Optional[str] = None
    status: Optional[str] = None
    year: Optional[int] = None
    latest_chapter: Optional[str] = None
    rated_avg: Optional[float] = None
    content_rating: str = "safe"
    canonical_url: str = ""


@dataclass(frozen=True)
class MangaBrowsePage:
    """A page of manga summaries returned by the Comix catalog."""

    items: list[MangaSummary] = field(default_factory=list)
    page: int = 1
    last_page: int = 1
    total: int = 0

    @property
    def has_next(self) -> bool:
        return self.page < self.last_page

    @property
    def has_previous(self) -> bool:
        return self.page > 1


@dataclass
class MangaInfo:
    """Manga information from API."""
    manga_id: Optional[int] = None
    hash_id: Optional[str] = None
    title: str = "Unknown"
    alt_titles: list[str] = field(default_factory=list)
    slug: Optional[str] = None
    rank: Optional[int] = None
    manga_type: Optional[str] = None
    poster_url: Optional[str] = None
    original_language: Optional[str] = None
    status: Optional[str] = None
    final_chapter: Optional[str] = None
    latest_chapter: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    rated_avg: Optional[float] = None
    rated_count: Optional[int] = None
    follows_total: Optional[int] = None
    is_nsfw: bool = False
    year: Optional[int] = None
    genres: list = field(default_factory=list)
    description: str = ""
    
    def get_safe_title(self) -> str:
        """Get filesystem-safe title."""
        # Panelyze patch: 60 letters (was 100), so a panel's full path stays under Windows' 260-letter limit.
        return _safe_path_component(self.title, 60, "Unknown")


@dataclass
class Chapter:
    """Chapter information."""
    chapter_id: int
    number: str
    title: Optional[str] = None
    volume: Optional[str] = None
    votes: Optional[int] = None
    group_name: Optional[str] = None
    pages_count: int = 0
    # Panelyze patch: an official upload (e.g. VIZ Media), shown with a checkmark on comix.to.
    official: bool = False
    
    def get_display_name(self) -> str:
        """Get chapter display name."""
        name = f"Chapter {self.number}"
        if self.title:
            name += f": {self.title}"
        return name
    
    def get_safe_folder_name(self) -> str:
        """Get filesystem-safe folder name."""
        # Panelyze patch: the number comes from the chapter's link, so it mustn't be able to name another folder (e.g. "1/../..").
        name = f"Chapter_{_safe_path_component(str(self.number), 50, '')}"
        if self.title:
            safe_title = _safe_path_component(self.title, 40, "")
            if safe_title:
                name += f"_{safe_title}"
        return name.rstrip(" .")


@dataclass
class DownloadConfig:
    """Download configuration."""
    output_format: OutputFormat = OutputFormat.IMAGES
    keep_images: bool = False
    enable_logs: bool = False
    max_chapter_workers: int = 3
    max_image_workers: int = 5
    download_path: str = "downloads"
    retry_count: int = 3
    retry_delay: float = 2.0
    headless: bool = True
