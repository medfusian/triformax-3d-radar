#!/usr/bin/env python3
"""
Пакет парсеров для различных площадок
"""

from .base import Scraper, ModelItem
# LLMAnalysis используется в llm.analyzer, а не в scrapers.base
from .makerworld import MakerWorldScraper
from .thingiverse import ThingiverseScraper
from .grand3dtoday import Grand3dtodayScraper
from .cults3d import Cults3dScraper
from .grabcad import GrabCADScraper
from .fallback_sources import get_test_models, scrape_all_fallback_sources

__all__ = [
    'Scraper',
    'ModelItem',
    'MakerWorldScraper',
    'ThingiverseScraper',
    'Grand3dtodayScraper',
    'Cults3dScraper',
    'GrabCADScraper',
    'get_test_models',
    'scrape_all_fallback_sources',
]