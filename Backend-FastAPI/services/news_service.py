"""
News Service Module
Handles news fetching, processing, and alert generation
"""

import requests
from typing import List, Dict, Optional
from datetime import datetime
from collections import deque

from nlp.processor_lightweight import NLPProcessor
from utils.logger import setup_logger
from config import settings

logger = setup_logger(__name__)


class NewsService:
    """Service for fetching and processing news articles"""
    
    def __init__(self):
        """Initialize news service"""
        self.nlp_processor = NLPProcessor()
        
        # Duplicate detection cache (using deque for automatic size management)
        self.processed_articles = deque(maxlen=settings.MAX_CACHE_SIZE)
        
        # Statistics
        self.stats = {
            "total_processed": 0,
            "alerts_sent": 0,
            "duplicates_skipped": 0,
            "errors": 0,
            "last_run": None
        }
        
        logger.info("✅ News Service initialized")
    
    def _is_duplicate(self, title: str) -> bool:
        """
        Check if article has already been processed
        
        Args:
            title: Article title
            
        Returns:
            True if duplicate, False otherwise
        """
        normalized_title = title.lower().strip()
        
        if normalized_title in self.processed_articles:
            return True
        
        self.processed_articles.append(normalized_title)
        return False
    
    def _fetch_news_articles(self) -> List[Dict]:
        """
        Fetch news articles from NewsAPI
        
        Returns:
            List of article dictionaries
        """
        logger.info("📰 Fetching latest accident news from NewsAPI...")
        
        try:
            response = requests.get(
                "https://newsapi.org/v2/everything",
                params={
                    "q": settings.NEWS_QUERY,
                    "language": settings.NEWS_LANGUAGE,
                    "sortBy": settings.NEWS_SORT_BY,
                    "pageSize": settings.NEWS_PAGE_SIZE,
                    "apiKey": settings.NEWS_API_KEY,
                },
                timeout=15,
            )
            
            if response.status_code != 200:
                logger.error(f"❌ NewsAPI error: {response.status_code} - {response.text}")
                return []
            
            data = response.json()
            articles = data.get("articles", [])
            
            logger.info(f"✅ Fetched {len(articles)} articles from NewsAPI")
            return articles
            
        except requests.exceptions.Timeout:
            logger.error("❌ NewsAPI request timeout")
            return []
        except requests.exceptions.RequestException as e:
            logger.error(f"❌ NewsAPI request failed: {e}")
            return []
        except Exception as e:
            logger.error(f"❌ Unexpected error fetching news: {e}")
            return []
    
    def _send_alert(self, alert_data: Dict) -> bool:
        """
        Send alert to Node.js backend
        
        Args:
            alert_data: Alert information dictionary
            
        Returns:
            True if successful, False otherwise
        """
        try:
            logger.info(f"🚨 Sending alert for: {alert_data['title']}")
            logger.debug(f"Alert payload: {alert_data}")
            
            response = requests.post(
                settings.NODE_API_URL,
                json=alert_data,
                timeout=10
            )
            
            if response.status_code == 200:
                logger.info(f"✅ Alert sent successfully: {response.status_code}")
                return True
            else:
                logger.warning(f"⚠️ Alert sent but received status {response.status_code}: {response.text}")
                return False
                
        except requests.exceptions.Timeout:
            logger.error("❌ Alert sending timeout")
            return False
        except requests.exceptions.RequestException as e:
            logger.error(f"❌ Failed to send alert: {e}")
            return False
        except Exception as e:
            logger.error(f"❌ Unexpected error sending alert: {e}")
            return False
    
    def _determine_blood_types_needed(self, injury_count: int) -> List[str]:
        """
        Determine which blood types are needed based on injury count
        
        Args:
            injury_count: Number of injured people
            
        Returns:
            List of blood type strings
        """
        # Universal donor and most common types
        base_types = ["O+", "O-", "A+", "B+"]
        
        # Add more types for severe accidents
        if injury_count >= 50:
            return ["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"]
        elif injury_count >= 25:
            return ["O+", "O-", "A+", "A-", "B+", "B-"]
        else:
            return base_types
    
    def process_news(self):
        """
        Main news processing pipeline
        Fetches articles, processes them with NLP, and sends alerts
        """
        logger.info("🔄 Starting news processing cycle...")
        
        try:
            # Update stats
            self.stats["last_run"] = datetime.now().isoformat()
            
            # Fetch articles
            articles = self._fetch_news_articles()
            
            if not articles:
                logger.warning("⚠️ No articles to process")
                return
            
            # Process each article
            for article in articles:
                try:
                    self._process_single_article(article)
                except Exception as e:
                    logger.error(f"❌ Error processing article: {e}")
                    self.stats["errors"] += 1
                    continue
            
            logger.info(f"✅ News processing cycle complete. Processed: {len(articles)} articles")
            
        except Exception as e:
            logger.error(f"❌ Critical error in news processing: {e}")
            self.stats["errors"] += 1
    
    def _process_single_article(self, article: Dict):
        """
        Process a single news article
        
        Args:
            article: Article dictionary from NewsAPI
        """
        title = article.get("title", "")
        description = article.get("description", "")
        source_name = article.get("source", {}).get("name", "Unknown Source")
        url = article.get("url", "")
        published_at = article.get("publishedAt", "")
        
        # Skip if no title
        if not title:
            return
        
        # Check for duplicates
        if self._is_duplicate(title):
            logger.debug(f"⚠️ Duplicate article skipped: {title[:50]}...")
            self.stats["duplicates_skipped"] += 1
            return
        
        # Process with NLP pipeline
        processed = self.nlp_processor.process_article(title, description)
        
        injury_count = processed["injury_count"]
        primary_location = processed["primary_location"]
        
        logger.info(
            f"📊 Article: {title[:60]}... | "
            f"Location: {primary_location} | "
            f"Injuries: {injury_count}"
        )
        
        self.stats["total_processed"] += 1
        
        # Check if alert threshold is met
        if injury_count >= settings.MIN_INJURY_THRESHOLD:
            alert_data = {
                "title": title,
                "description": description,
                "city": primary_location,
                "all_locations": processed["all_locations"],
                "patientsAffected": injury_count,
                "bloodNeeded": self._determine_blood_types_needed(injury_count),
                "source": source_name,
                "url": url,
                "publishedAt": published_at,
                "processed_at": datetime.now().isoformat()
            }
            
            if self._send_alert(alert_data):
                self.stats["alerts_sent"] += 1
    
    def get_statistics(self) -> Dict:
        """
        Get service statistics
        
        Returns:
            Dictionary of statistics
        """
        return {
            **self.stats,
            "cache_size": len(self.processed_articles)
        }
    
    def clear_cache(self):
        """Clear the duplicate detection cache"""
        self.processed_articles.clear()
        logger.info("🗑️ Article cache cleared")