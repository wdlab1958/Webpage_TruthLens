"""
threat_intel_crawler.py — Deepfake Threat Intelligence Auto-Crawler

Periodically fetches new deepfake-related information from 3 public sources:
  1. arXiv: Latest deepfake detection/generation research papers
  2. HuggingFace: Newly published deepfake-related AI models
  3. RSS Feeds: Security news (보안뉴스, The Hacker News, BleepingComputer)

Crawled data is stored in JSON and can be ingested into the ThreatKnowledgeRAG
vector index for similarity search during analysis.

Usage:
  - Standalone: python threat_intel_crawler.py
  - Celery Beat: scheduled via celery_app.py
  - API: POST /ai/threat-intel/crawl
"""

import json
import time
import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field, asdict
from loguru import logger

# Optional dependencies — all graceful fallback
try:
    import httpx
    HTTPX_AVAILABLE = True
except ImportError:
    HTTPX_AVAILABLE = False
    try:
        import requests as httpx  # fallback to requests
        HTTPX_AVAILABLE = True
    except ImportError:
        HTTPX_AVAILABLE = False

try:
    import feedparser
    FEEDPARSER_AVAILABLE = True
except ImportError:
    FEEDPARSER_AVAILABLE = False

try:
    import xml.etree.ElementTree as ET
    XML_AVAILABLE = True
except ImportError:
    XML_AVAILABLE = False


# ============================================================
# Data models
# ============================================================

@dataclass
class ThreatIntelItem:
    """Single threat intelligence entry."""
    id: str = ""
    source: str = ""           # "arxiv", "huggingface", "rss"
    title: str = ""
    summary: str = ""
    url: str = ""
    authors: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)
    published_at: str = ""
    crawled_at: str = ""
    category: str = ""         # "detection", "generation", "attack", "defense", "news"
    relevance_score: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


# ============================================================
# Crawler configuration
# ============================================================

ARXIV_API_URL = "https://export.arxiv.org/api/query"
ARXIV_QUERIES = [
    "deepfake detection",
    "face forgery detection",
    "AI generated image detection",
    "voice cloning detection",
    "deepfake generation GAN diffusion",
]

HUGGINGFACE_API_URL = "https://huggingface.co/api/models"
HF_SEARCH_QUERIES = [
    "deepfake",
    "face-swap",
    "voice-cloning",
    "text-to-speech",
    "stable-diffusion",
]

RSS_FEEDS = [
    {"name": "보안뉴스", "url": "https://www.boannews.com/media/news_rss.xml",
     "keywords": ["딥페이크", "deepfake", "AI 사기", "보이스피싱", "생성형"]},
    {"name": "The Hacker News", "url": "https://feeds.feedburner.com/TheHackersNews",
     "keywords": ["deepfake", "AI fraud", "voice clone", "synthetic media"]},
    {"name": "BleepingComputer", "url": "https://www.bleepingcomputer.com/feed/",
     "keywords": ["deepfake", "AI-generated", "face swap", "voice impersonation"]},
]

# Storage path
DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "threat_knowledge"
CRAWL_DB_PATH = DATA_DIR / "crawled_intel.json"


# ============================================================
# Core crawler class
# ============================================================

class ThreatIntelCrawler:
    """
    Multi-source deepfake threat intelligence crawler.

    Crawls arXiv, HuggingFace, and RSS feeds for deepfake-related
    content and stores it in a JSON database for RAG ingestion.
    """

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = Path(db_path) if db_path else CRAWL_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._items: Dict[str, ThreatIntelItem] = {}
        self._load_db()
        logger.info(f"ThreatIntelCrawler initialized: {len(self._items)} items, "
                    f"db={self.db_path}")

    # ── Persistence ──────────────────────────────────────────

    def _load_db(self):
        """Load existing crawl database from disk."""
        if self.db_path.exists():
            try:
                with open(self.db_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for item_dict in data.get("items", []):
                    item = ThreatIntelItem(**{
                        k: v for k, v in item_dict.items()
                        if k in ThreatIntelItem.__dataclass_fields__
                    })
                    if item.id:
                        self._items[item.id] = item
            except Exception as e:
                logger.warning(f"Failed to load crawl DB: {e}")

    def _save_db(self):
        """Persist crawl database to disk."""
        try:
            data = {
                "version": "1.0",
                "updated_at": datetime.now(timezone.utc).isoformat(),
                "total_items": len(self._items),
                "sources": {
                    "arxiv": sum(1 for i in self._items.values() if i.source == "arxiv"),
                    "huggingface": sum(1 for i in self._items.values() if i.source == "huggingface"),
                    "rss": sum(1 for i in self._items.values() if i.source == "rss"),
                },
                "items": [item.to_dict() for item in
                          sorted(self._items.values(),
                                 key=lambda x: x.crawled_at, reverse=True)],
            }
            with open(self.db_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logger.info(f"Crawl DB saved: {len(self._items)} items")
        except Exception as e:
            logger.error(f"Failed to save crawl DB: {e}")

    def _make_id(self, source: str, unique_key: str) -> str:
        """Generate deterministic ID to prevent duplicates."""
        return hashlib.sha256(f"{source}:{unique_key}".encode()).hexdigest()[:16]

    def _is_duplicate(self, item_id: str) -> bool:
        """Check if item already exists in DB."""
        return item_id in self._items

    # ── arXiv Crawler ────────────────────────────────────────

    def crawl_arxiv(self, max_results: int = 20, days_back: int = 30) -> int:
        """
        Crawl arXiv for recent deepfake-related papers.

        Uses the arXiv API (Atom feed) to search for papers published
        within the last `days_back` days.

        Returns:
            Number of new items added.
        """
        if not HTTPX_AVAILABLE:
            logger.warning("httpx/requests not available — arXiv crawl skipped")
            return 0

        added = 0
        for query in ARXIV_QUERIES:
            try:
                params = {
                    "search_query": f"all:{query}",
                    "start": 0,
                    "max_results": max_results,
                    "sortBy": "submittedDate",
                    "sortOrder": "descending",
                }
                resp = httpx.get(ARXIV_API_URL, params=params, timeout=30, follow_redirects=True)
                if hasattr(resp, 'status_code') and resp.status_code != 200:
                    logger.warning(f"arXiv API error: {resp.status_code}")
                    continue

                content = resp.text if hasattr(resp, 'text') else resp.content.decode()

                if not XML_AVAILABLE:
                    continue

                root = ET.fromstring(content)
                ns = {"atom": "http://www.w3.org/2005/Atom"}

                for entry in root.findall("atom:entry", ns):
                    title = (entry.findtext("atom:title", "", ns) or "").strip().replace("\n", " ")
                    summary = (entry.findtext("atom:summary", "", ns) or "").strip()[:500]
                    arxiv_id = (entry.findtext("atom:id", "", ns) or "").strip()
                    published = (entry.findtext("atom:published", "", ns) or "").strip()

                    # Extract authors
                    authors = []
                    for author_el in entry.findall("atom:author", ns):
                        name = author_el.findtext("atom:name", "", ns)
                        if name:
                            authors.append(name.strip())

                    # Extract categories
                    categories = []
                    for cat_el in entry.findall("atom:category", ns):
                        term = cat_el.get("term", "")
                        if term:
                            categories.append(term)

                    if not title or not arxiv_id:
                        continue

                    item_id = self._make_id("arxiv", arxiv_id)
                    if self._is_duplicate(item_id):
                        continue

                    # Determine category
                    title_lower = title.lower() + " " + summary.lower()
                    if any(k in title_lower for k in ["detect", "forensic", "authenticity"]):
                        cat = "detection"
                    elif any(k in title_lower for k in ["generat", "synthes", "diffusion", "gan"]):
                        cat = "generation"
                    elif any(k in title_lower for k in ["attack", "adversarial", "evasion"]):
                        cat = "attack"
                    elif any(k in title_lower for k in ["defense", "robust", "protect"]):
                        cat = "defense"
                    else:
                        cat = "research"

                    self._items[item_id] = ThreatIntelItem(
                        id=item_id,
                        source="arxiv",
                        title=title,
                        summary=summary[:300],
                        url=arxiv_id,
                        authors=authors[:5],
                        tags=categories[:5],
                        published_at=published,
                        crawled_at=datetime.now(timezone.utc).isoformat(),
                        category=cat,
                        relevance_score=0.8,
                    )
                    added += 1

                # Rate limit: arXiv asks for 3s between requests
                time.sleep(3)

            except Exception as e:
                logger.warning(f"arXiv crawl error for '{query}': {e}")

        if added > 0:
            self._save_db()
        logger.info(f"arXiv crawl complete: {added} new papers added")
        return added

    # ── HuggingFace Crawler ──────────────────────────────────

    def crawl_huggingface(self, max_results: int = 20) -> int:
        """
        Crawl HuggingFace for newly published deepfake-related models.

        Returns:
            Number of new items added.
        """
        if not HTTPX_AVAILABLE:
            logger.warning("httpx/requests not available — HuggingFace crawl skipped")
            return 0

        added = 0
        for query in HF_SEARCH_QUERIES:
            try:
                params = {
                    "search": query,
                    "sort": "lastModified",
                    "direction": -1,
                    "limit": max_results,
                }
                resp = httpx.get(HUGGINGFACE_API_URL, params=params, timeout=30, follow_redirects=True)
                if hasattr(resp, 'status_code') and resp.status_code != 200:
                    logger.warning(f"HuggingFace API error: {resp.status_code}")
                    continue

                models = resp.json() if hasattr(resp, 'json') else json.loads(resp.text)

                for model in models:
                    model_id = model.get("modelId", model.get("id", ""))
                    if not model_id:
                        continue

                    item_id = self._make_id("huggingface", model_id)
                    if self._is_duplicate(item_id):
                        continue

                    tags = model.get("tags", [])
                    pipeline_tag = model.get("pipeline_tag", "")
                    downloads = model.get("downloads", 0)
                    likes = model.get("likes", 0)
                    last_modified = model.get("lastModified", "")

                    # Relevance: higher for popular models
                    relevance = min(0.5 + (downloads / 100000) + (likes / 1000), 1.0)

                    # Category based on pipeline tag
                    if pipeline_tag in ["image-to-image", "text-to-image"]:
                        cat = "generation"
                    elif pipeline_tag in ["image-classification", "video-classification"]:
                        cat = "detection"
                    elif pipeline_tag in ["text-to-speech", "text-to-audio"]:
                        cat = "generation"
                    else:
                        cat = "model"

                    self._items[item_id] = ThreatIntelItem(
                        id=item_id,
                        source="huggingface",
                        title=model_id,
                        summary=f"Pipeline: {pipeline_tag}, Downloads: {downloads:,}, "
                                f"Likes: {likes}, Tags: {', '.join(tags[:5])}",
                        url=f"https://huggingface.co/{model_id}",
                        authors=[model_id.split("/")[0]] if "/" in model_id else [],
                        tags=tags[:10],
                        published_at=last_modified,
                        crawled_at=datetime.now(timezone.utc).isoformat(),
                        category=cat,
                        relevance_score=round(relevance, 3),
                    )
                    added += 1

                time.sleep(1)

            except Exception as e:
                logger.warning(f"HuggingFace crawl error for '{query}': {e}")

        if added > 0:
            self._save_db()
        logger.info(f"HuggingFace crawl complete: {added} new models added")
        return added

    # ── RSS Feed Crawler ─────────────────────────────────────

    def crawl_rss_feeds(self) -> int:
        """
        Crawl RSS security news feeds for deepfake-related articles.

        Filters articles by keywords to keep only relevant entries.

        Returns:
            Number of new items added.
        """
        if not HTTPX_AVAILABLE:
            logger.warning("httpx/requests not available — RSS crawl skipped")
            return 0

        added = 0
        for feed_config in RSS_FEEDS:
            feed_name = feed_config["name"]
            feed_url = feed_config["url"]
            keywords = [k.lower() for k in feed_config["keywords"]]

            try:
                resp = httpx.get(feed_url, timeout=15, follow_redirects=True)
                content = resp.text if hasattr(resp, 'text') else resp.content.decode()

                if FEEDPARSER_AVAILABLE:
                    parsed = feedparser.parse(content)
                    entries = parsed.entries
                else:
                    # Fallback: basic XML parsing
                    entries = self._parse_rss_xml(content)

                for entry in entries:
                    if FEEDPARSER_AVAILABLE:
                        title = entry.get("title", "")
                        link = entry.get("link", "")
                        summary = entry.get("summary", entry.get("description", ""))[:300]
                        published = entry.get("published", entry.get("updated", ""))
                    else:
                        title = entry.get("title", "")
                        link = entry.get("link", "")
                        summary = entry.get("description", "")[:300]
                        published = entry.get("pubDate", "")

                    if not title:
                        continue

                    # Filter by keywords
                    text_lower = (title + " " + summary).lower()
                    if not any(kw in text_lower for kw in keywords):
                        continue

                    item_id = self._make_id("rss", link or title)
                    if self._is_duplicate(item_id):
                        continue

                    self._items[item_id] = ThreatIntelItem(
                        id=item_id,
                        source="rss",
                        title=title.strip(),
                        summary=summary.strip()[:300],
                        url=link,
                        authors=[feed_name],
                        tags=keywords[:3],
                        published_at=published,
                        crawled_at=datetime.now(timezone.utc).isoformat(),
                        category="news",
                        relevance_score=0.6,
                    )
                    added += 1

            except Exception as e:
                logger.warning(f"RSS crawl error for '{feed_name}': {e}")

        if added > 0:
            self._save_db()
        logger.info(f"RSS crawl complete: {added} new articles added")
        return added

    def _parse_rss_xml(self, xml_content: str) -> List[Dict]:
        """Basic RSS XML parser fallback when feedparser is not available."""
        items = []
        try:
            root = ET.fromstring(xml_content)
            for item_el in root.iter("item"):
                items.append({
                    "title": (item_el.findtext("title") or "").strip(),
                    "link": (item_el.findtext("link") or "").strip(),
                    "description": (item_el.findtext("description") or "").strip(),
                    "pubDate": (item_el.findtext("pubDate") or "").strip(),
                })
        except Exception:
            pass
        return items

    # ── Full Crawl ───────────────────────────────────────────

    def crawl_all(self, arxiv_max: int = 20, hf_max: int = 20) -> Dict[str, int]:
        """
        Run all crawlers and return summary.

        Returns:
            Dict with counts per source.
        """
        logger.info("Starting full threat intelligence crawl...")
        start = time.time()

        results = {
            "arxiv": self.crawl_arxiv(max_results=arxiv_max),
            "huggingface": self.crawl_huggingface(max_results=hf_max),
            "rss": self.crawl_rss_feeds(),
        }

        elapsed = time.time() - start
        total_new = sum(results.values())
        results["total_new"] = total_new
        results["total_items"] = len(self._items)
        results["elapsed_sec"] = round(elapsed, 1)
        results["crawled_at"] = datetime.now(timezone.utc).isoformat()

        logger.info(f"Full crawl complete: {total_new} new items "
                    f"({results['arxiv']} arxiv, {results['huggingface']} hf, "
                    f"{results['rss']} rss) in {elapsed:.1f}s. "
                    f"Total: {len(self._items)} items")

        return results

    # ── Query / Stats ────────────────────────────────────────

    def get_stats(self) -> Dict[str, Any]:
        """Get crawler statistics."""
        by_source = {}
        by_category = {}
        for item in self._items.values():
            by_source[item.source] = by_source.get(item.source, 0) + 1
            by_category[item.category] = by_category.get(item.category, 0) + 1

        latest_items = sorted(self._items.values(),
                              key=lambda x: x.crawled_at, reverse=True)[:10]

        return {
            "total_items": len(self._items),
            "by_source": by_source,
            "by_category": by_category,
            "latest": [i.to_dict() for i in latest_items],
            "db_path": str(self.db_path),
            "last_crawl": latest_items[0].crawled_at if latest_items else None,
        }

    def get_items(self, source: Optional[str] = None,
                  category: Optional[str] = None,
                  limit: int = 500) -> List[Dict]:
        """Get crawled items with optional filters."""
        items = list(self._items.values())
        if source:
            items = [i for i in items if i.source == source]
        if category:
            items = [i for i in items if i.category == category]
        items.sort(key=lambda x: x.crawled_at, reverse=True)
        return [i.to_dict() for i in items[:limit]]

    def export_for_rag(self) -> List[Dict[str, str]]:
        """
        Export items in a format suitable for ThreatKnowledgeRAG ingestion.

        Returns list of {"text": ..., "metadata": {...}} dicts.
        """
        documents = []
        for item in self._items.values():
            text = (f"[{item.source.upper()}] {item.title}\n"
                    f"{item.summary}\n"
                    f"Category: {item.category}, Tags: {', '.join(item.tags[:5])}\n"
                    f"URL: {item.url}")
            documents.append({
                "text": text,
                "metadata": {
                    "source": item.source,
                    "category": item.category,
                    "url": item.url,
                    "published_at": item.published_at,
                    "relevance_score": item.relevance_score,
                },
            })
        return documents


# ============================================================
# Singleton
# ============================================================

_crawler: Optional[ThreatIntelCrawler] = None

def get_threat_intel_crawler() -> ThreatIntelCrawler:
    """Get or create the ThreatIntelCrawler singleton."""
    global _crawler
    if _crawler is None:
        _crawler = ThreatIntelCrawler()
    return _crawler


# ============================================================
# CLI entry point
# ============================================================
if __name__ == "__main__":
    import sys
    crawler = ThreatIntelCrawler()
    results = crawler.crawl_all()
    print(json.dumps(results, indent=2))
    stats = crawler.get_stats()
    print(f"\nTotal items: {stats['total_items']}")
    print(f"By source: {stats['by_source']}")
    print(f"By category: {stats['by_category']}")
