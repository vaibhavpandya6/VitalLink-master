"""
Lightweight NLP Processing Module (No Heavy ML Models)
Works with Python 3.14, minimal dependencies, fast startup
Uses regex + NLTK only - no BERT models required
"""

import re
import nltk
from typing import List, Dict, Optional
from collections import Counter

from utils.logger import setup_logger
from config import settings

logger = setup_logger(__name__)

# Download required NLTK data on first import
try:
    nltk.data.find('tokenizers/punkt')
except LookupError:
    logger.info("📥 Downloading NLTK punkt tokenizer...")
    nltk.download('punkt', quiet=True)
    try:
        nltk.download('punkt_tab', quiet=True)
    except:
        pass  # punkt_tab might not be needed in all NLTK versions


class TextPreprocessor:
    """Handles text cleaning and preprocessing"""
    
    @staticmethod
    def clean_text(text: str) -> str:
        """
        Clean and normalize text
        
        Args:
            text: Raw text string
            
        Returns:
            Cleaned text
        """
        if not text:
            return ""
        
        # Remove extra whitespace
        text = re.sub(r'\s+', ' ', text)
        
        # Remove special characters but keep punctuation for sentence segmentation
        text = re.sub(r'[^\w\s\.,!?;:\-\(\)]', '', text)
        
        # Remove URLs
        text = re.sub(r'http\S+|www\.\S+', '', text)
        
        # Remove email addresses
        text = re.sub(r'\S+@\S+', '', text)
        
        # Normalize quotes
        text = text.replace('"', '"').replace('"', '"')
        text = text.replace(''', "'").replace(''', "'")
        
        # Strip leading/trailing whitespace
        text = text.strip()
        
        return text
    
    @staticmethod
    def segment_sentences(text: str) -> List[str]:
        """
        Segment text into sentences using NLTK
        
        Args:
            text: Cleaned text
            
        Returns:
            List of sentences
        """
        if not text:
            return []
        
        try:
            # Use NLTK's punkt tokenizer for sentence segmentation
            sentences = nltk.sent_tokenize(text)
            sentences = [sent.strip() for sent in sentences if sent.strip()]
            return sentences
        except Exception as e:
            logger.warning(f"Sentence segmentation failed: {e}")
            # Fallback: simple split on punctuation
            sentences = re.split(r'[.!?]+', text)
            return [s.strip() for s in sentences if s.strip()]


class LocationExtractor:
    """Extracts locations using regex and pattern matching"""
    
    def __init__(self):
        """Initialize location extraction patterns"""
        logger.info("🔧 Initializing location extractor (regex-based)...")
        
        # Comprehensive list of major cities worldwide
        self.major_cities = [
            # India
            "Mumbai", "Delhi", "New Delhi", "Bengaluru", "Bangalore", "Chennai", 
            "Kolkata", "Hyderabad", "Pune", "Ahmedabad", "Surat", "Jaipur",
            "Lucknow", "Kanpur", "Nagpur", "Indore", "Thane", "Bhopal",
            "Visakhapatnam", "Pimpri-Chinchwad", "Patna", "Vadodara", "Ghaziabad",
            "Ludhiana", "Agra", "Nashik", "Faridabad", "Meerut", "Rajkot",
            "Kalyan-Dombivali", "Vasai-Virar", "Varanasi", "Srinagar", "Aurangabad",
            "Dhanbad", "Amritsar", "Navi Mumbai", "Allahabad", "Ranchi", "Howrah",
            "Coimbatore", "Jabalpur", "Gwalior", "Vijayawada", "Jodhpur", "Madurai",
            "Raipur", "Kota", "Guwahati", "Chandigarh", "Solapur", "Hubli-Dharwad",
            "Mysore", "Tiruchirappalli", "Bareilly", "Aligarh", "Tiruppur", "Moradabad",
            
            # International
            "London", "Paris", "New York", "Los Angeles", "Chicago", "Houston",
            "Tokyo", "Dubai", "Singapore", "Hong Kong", "Sydney", "Melbourne",
            "Toronto", "Vancouver", "Berlin", "Munich", "Madrid", "Barcelona",
            "Rome", "Milan", "Moscow", "Beijing", "Shanghai", "Seoul",
            "Bangkok", "Kuala Lumpur", "Jakarta", "Manila", "Istanbul",
            "Cairo", "Cape Town", "Johannesburg", "Nairobi", "Lagos",
            "São Paulo", "Rio de Janeiro", "Buenos Aires", "Mexico City",
            "Amsterdam", "Brussels", "Vienna", "Prague", "Warsaw",
            "Copenhagen", "Stockholm", "Oslo", "Helsinki", "Athens",
            "Lisbon", "Dublin", "Edinburgh", "Manchester", "Birmingham"
        ]
        
        self.city_pattern = re.compile(
            r'\b(' + '|'.join(re.escape(city) for city in self.major_cities) + r')\b', 
            re.IGNORECASE
        )
        
        logger.info(f"✅ Location extractor initialized ({len(self.major_cities)} cities)")
        self.model_loaded = True
    
    def extract_locations(self, text: str) -> List[str]:
        """
        Extract location entities from text
        
        Args:
            text: Input text
            
        Returns:
            List of extracted location names
        """
        locations = []
        
        # Method 1: Direct city name matching
        regex_matches = self.city_pattern.findall(text)
        locations.extend(regex_matches)
        
        # Method 2: Pattern matching for "in <location>" or "near <location>"
        location_patterns = [
            r'\bin\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)',
            r'\bnear\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)',
            r'\bat\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)',
            r'([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+(?:area|district|region|city|town)',
        ]
        
        for pattern in location_patterns:
            matches = re.findall(pattern, text)
            locations.extend(matches)
        
        # Remove duplicates while preserving order
        seen = set()
        unique_locations = []
        for loc in locations:
            loc_clean = loc.strip()
            # Filter out common words that might be matched
            if (loc_clean and 
                loc_clean.lower() not in seen and 
                len(loc_clean) > 2 and
                loc_clean.lower() not in ['the', 'and', 'for', 'with', 'from']):
                seen.add(loc_clean.lower())
                unique_locations.append(loc_clean)
        
        return unique_locations
    
    def get_primary_location(self, text: str) -> str:
        """
        Get the most likely primary location from text
        
        Args:
            text: Input text
            
        Returns:
            Primary location name or "Unknown"
        """
        locations = self.extract_locations(text)
        
        if not locations:
            return "Unknown"
        
        # Return the first (usually most relevant) location
        return locations[0]


class InjuryExtractor:
    """Extracts injury/casualty counts using regex patterns"""
    
    def __init__(self):
        """Initialize injury extraction patterns"""
        logger.info("🔧 Initializing injury extractor (pattern-based)...")
        
        # Comprehensive regex patterns for injury/casualty extraction
        self.number_patterns = [
            # Direct injury mentions
            r'(\d+)\s*(?:people\s+)?(?:were\s+)?(?:injured|hurt|wounded|hospitalized)',
            r'(\d+)\s*(?:people\s+)?(?:were\s+)?(?:killed|dead|died|deaths|fatalities)',
            r'(\d+)\s*casualties',
            r'(\d+)\s*victims',
            r'injured\s+(\d+)',
            r'killed\s+(\d+)',
            
            # Death toll patterns
            r'death\s+toll\s+(?:of\s+)?(\d+)',
            r'toll\s+(?:of\s+)?(\d+)',
            
            # Affected/impacted
            r'(\d+)\s*(?:people\s+)?(?:were\s+)?(?:affected|impacted)',
            
            # Hospital patterns
            r'(\d+)\s*(?:people\s+)?(?:taken|rushed|admitted)\s+to\s+hospital',
            
            # Multiple casualties in one sentence
            r'(?:killed|dead)\s+(\d+).*?injured\s+(\d+)',
            r'(\d+)\s+(?:killed|dead).*?(\d+)\s+injured',
        ]
        
        # Word-to-number mappings
        self.word_to_number = {
            'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5,
            'six': 6, 'seven': 7, 'eight': 8, 'nine': 9, 'ten': 10,
            'dozen': 12, 'dozens': 24,
            'score': 20, 'scores': 40,
            'hundred': 100, 'hundreds': 100,
            'thousand': 1000, 'thousands': 1000,
            'multiple': 5, 'several': 7, 'many': 10, 'few': 3,
            'some': 3, 'numerous': 10,
        }
        
        logger.info("✅ Injury extractor initialized")
        self.model_loaded = True
    
    def extract_injury_count(self, text: str) -> int:
        """
        Extract injury/casualty count using regex patterns
        
        Args:
            text: Input text (title + description)
            
        Returns:
            Estimated injury count
        """
        if not text:
            return 0
        
        text_lower = text.lower()
        max_count = 0
        
        # Method 1: Regex pattern matching
        for pattern in self.number_patterns:
            matches = re.finditer(pattern, text_lower, re.IGNORECASE)
            for match in matches:
                try:
                    # Handle patterns with multiple groups
                    for i in range(1, len(match.groups()) + 1):
                        if match.group(i):
                            count = int(match.group(i))
                            max_count = max(max_count, count)
                except (ValueError, IndexError):
                    continue
        
        # Method 2: Word-based numbers
        for word, value in self.word_to_number.items():
            if word in text_lower:
                max_count = max(max_count, value)
        
        # Method 3: Look for combined casualty numbers
        # E.g., "15 dead and 20 injured" should return 35
        combined_pattern = r'(\d+)\s*(?:killed|dead).*?(\d+)\s*(?:injured|hurt)'
        combined_matches = re.finditer(combined_pattern, text_lower)
        for match in combined_matches:
            try:
                killed = int(match.group(1))
                injured = int(match.group(2))
                total = killed + injured
                max_count = max(max_count, total)
            except (ValueError, IndexError):
                continue
        
        return max_count


class NLPProcessor:
    """Main NLP processing coordinator (lightweight version)"""
    
    def __init__(self):
        """Initialize all NLP components"""
        logger.info("🚀 Initializing Lightweight NLP Processor...")
        logger.info("📌 Using regex-based extraction (no heavy ML models)")
        
        self.preprocessor = TextPreprocessor()
        self.location_extractor = LocationExtractor()
        self.injury_extractor = InjuryExtractor()
        
        self.models_loaded = True
        logger.info("✅ Lightweight NLP Processor initialized successfully")
    
    def process_article(self, title: str, description: str) -> Dict:
        """
        Process a news article with full NLP pipeline
        
        Args:
            title: Article title
            description: Article description
            
        Returns:
            Dictionary containing processed information
        """
        # Combine and clean text
        combined_text = f"{title}. {description}"
        cleaned_text = self.preprocessor.clean_text(combined_text)
        
        # Segment sentences
        sentences = self.preprocessor.segment_sentences(cleaned_text)
        
        # Extract location
        primary_location = self.location_extractor.get_primary_location(cleaned_text)
        all_locations = self.location_extractor.extract_locations(cleaned_text)
        
        # Extract injury count
        injury_count = self.injury_extractor.extract_injury_count(cleaned_text)
        
        return {
            "cleaned_text": cleaned_text,
            "sentences": sentences,
            "primary_location": primary_location,
            "all_locations": all_locations,
            "injury_count": injury_count,
            "original_title": title,
            "original_description": description
        }