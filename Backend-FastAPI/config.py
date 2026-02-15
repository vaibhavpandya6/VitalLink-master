"""
Configuration settings for the Accident Alert System
"""

from pydantic_settings import BaseSettings
from typing import List
import os
from pathlib import Path


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""
    
    # API Keys
    NEWS_API_KEY: str = "3471cb7865de46e4ac3e11ad34fb924c"
            
    # External Services
    NODE_API_URL: str = "http://127.0.0.1:5000/api/notifications/send-alert"
    
    # CORS Settings
    CORS_ORIGINS: List[str] = ["*"]
    
    # News API Settings
    NEWS_PAGE_SIZE: int = 20
    NEWS_QUERY: str = "accident OR crash OR collision OR disaster OR explosion OR fire OR blast"
    NEWS_LANGUAGE: str = "en"
    NEWS_SORT_BY: str = "publishedAt"
    
    # Alert Thresholds
    MIN_INJURY_THRESHOLD: int = 10
    
    # Scheduler Settings
    SCHEDULER_INTERVAL_MINUTES: int = 10
    
    # NLP Settings
    NER_MODEL: str = "dslim/bert-base-NER"
    SENTENCE_MODEL: str = "paraphrase-MiniLM-L6-v2"
    QA_MODEL: str = "deepset/bert-base-cased-squad2"
    
    # Logging
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    
    # Cache Settings
    MAX_CACHE_SIZE: int = 1000
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True


settings = Settings()