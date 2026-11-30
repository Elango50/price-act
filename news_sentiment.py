from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from email.utils import parsedate_to_datetime
from html import unescape
from functools import lru_cache
import re
from typing import Iterable
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
import xml.etree.ElementTree as ET

import yfinance as yf
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer


NSE_TZ = ZoneInfo("Asia/Kolkata")
GOOGLE_NEWS_URL = "https://news.google.com/rss/search"
SYMBOL_ALIASES = {
    "AXISBANK": ("axis bank",),
    "ADANIENT": ("adani enterprises",),
    "ADANIPORTS": ("adani ports", "adani ports and sez"),
    "APOLLOHOSP": ("apollo hospitals",),
    "ASIANPAINT": ("asian paints",),
    "BEL": ("bharat electronics",),
    "BAJAJ-AUTO": ("bajaj auto", "bajaj auto ltd"),
    "BAJFINANCE": ("bajaj finance",),
    "BAJAJFINSV": ("bajaj finserv",),
    "BHARTIARTL": ("bharti airtel", "airtel"),
    "CIPLA": ("cipla",),
    "COALINDIA": ("coal india",),
    "DRREDDY": ("dr reddy", "dr. reddy", "dr reddy's"),
    "EICHERMOT": ("eicher motors",),
    "ETERNAL": ("eternal limited", "eternal ltd", "eternal shares"),
    "GRASIM": ("grasim industries",),
    "HCLTECH": ("hcl technologies", "hcl tech"),
    "HDFCBANK": ("hdfc bank",),
    "HDFCLIFE": ("hdfc life", "hdfc life insurance"),
    "HEROMOTOCO": ("hero motocorp", "hero moto"),
    "HINDALCO": ("hindalco industries",),
    "HINDUNILVR": ("hindustan unilever", "hul"),
    "ICICIBANK": ("icici bank",),
    "INDUSINDBK": ("indusind bank",),
    "INFY": ("infosys",),
    "ITC": ("itc limited", "itc ltd", "itc hotels"),
    "JSWSTEEL": ("jsw steel",),
    "JINDALSTEL": ("jindal steel", "jindal steel and power"),
    "KOTAKBANK": ("kotak mahindra bank", "kotak bank"),
    "LT": ("larsen and toubro", "larsen & toubro"),
    "M&M": ("mahindra and mahindra", "mahindra & mahindra"),
    "MARUTI": ("maruti suzuki",),
    "NESTLEIND": ("nestle india",),
    "NTPC": ("ntpc limited", "ntpc ltd"),
    "ONGC": ("oil and natural gas corporation",),
    "POWERGRID": ("power grid corporation", "powergrid"),
    "RELIANCE": ("reliance industries",),
    "SBILIFE": ("sbi life", "sbi life insurance"),
    "SBIN": ("state bank of india",),
    "SHRIRAMFIN": ("shriram finance",),
    "SUNPHARMA": ("sun pharmaceutical", "sun pharma"),
    "TATACONSUM": ("tata consumer products", "tata consumer"),
    "TATAMOTORS": ("tata motors",),
    "TATASTEEL": ("tata steel",),
    "TCS": ("tata consultancy services",),
    "TECHM": ("tech mahindra",),
    "TRENT": ("trent limited", "trent ltd"),
    "ULTRACEMCO": ("ultratech cement",),
    "WIPRO": ("wipro",),
}


@dataclass(frozen=True)
class NewsItem:
    title: str
    description: str
    link: str
    source: str
    published: datetime | None


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _clean_text(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", unescape(value or ""))
    return re.sub(r"\s+", " ", value).strip()


def _parse_published(value: str) -> datetime | None:
    if not value:
        return None
    try:
        try:
            published = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            published = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if published.tzinfo is None:
        published = published.replace(tzinfo=NSE_TZ)
    return published.astimezone(NSE_TZ)


def _company_search_term(symbol: str) -> str:
    normalized_symbol = symbol.upper().removesuffix(".NS").removesuffix(".BO")
    aliases = SYMBOL_ALIASES.get(normalized_symbol)
    if aliases:
        return aliases[0]
    return normalized_symbol.replace("-", " ")


def google_news_search_url(symbol: str) -> str:
    search_term = _company_search_term(symbol)
    query = f'"{search_term}" stock shares India when:7d'
    return f"{GOOGLE_NEWS_URL}?{urlencode({'q': query, 'hl': 'en-IN', 'gl': 'IN', 'ceid': 'IN:en'})}"


def parse_google_news_feed(payload: bytes) -> list[NewsItem]:
    root = ET.fromstring(payload)
    channel_title = next(
        (
            _clean_text(element.text or "")
            for element in root.iter()
            if _local_name(element.tag) == "title" and element.text
        ),
        "Google News",
    )
    items: list[NewsItem] = []
    for element in root.iter():
        if _local_name(element.tag) != "item":
            continue
        values = {_local_name(child.tag): child for child in element}
        title = _clean_text(values.get("title").text if values.get("title") is not None else "")
        description_node = next(
            (values[key] for key in ("description", "summary") if key in values),
            None,
        )
        description = _clean_text(description_node.text if description_node is not None else "")
        link_node = values.get("link")
        link = (link_node.text or "").strip() if link_node is not None else ""
        date_node = values.get("pubdate")
        published = _parse_published(date_node.text if date_node is not None else "")
        source_node = values.get("source")
        source = _clean_text(source_node.text or "") if source_node is not None else channel_title
        if title:
            items.append(NewsItem(title, description, link, source, published))
        if len(items) >= 20:
            break
    return items


def parse_yahoo_news(entries: Iterable[dict[str, object]]) -> list[NewsItem]:
    items: list[NewsItem] = []
    for entry in entries:
        content = entry.get("content", entry)
        if not isinstance(content, dict):
            continue
        provider = content.get("provider")
        source = provider.get("displayName", "Yahoo Finance") if isinstance(provider, dict) else "Yahoo Finance"
        canonical_url = content.get("canonicalUrl") or content.get("clickThroughUrl")
        link = canonical_url.get("url", "") if isinstance(canonical_url, dict) else ""
        title = _clean_text(str(content.get("title", "")))
        description = _clean_text(str(content.get("summary") or content.get("description") or ""))
        published = _parse_published(str(content.get("pubDate", "")))
        if title:
            items.append(NewsItem(title, description, link, source, published))
    return items


def search_symbol_news(symbol: str) -> tuple[list[NewsItem], list[str]]:
    url = google_news_search_url(symbol)
    items: list[NewsItem] = []
    errors: list[str] = []

    try:
        request = Request(url, headers={"User-Agent": "NSE-Price-Action-Screener/1.0"})
        with urlopen(request, timeout=10) as response:
            items.extend(parse_google_news_feed(response.read()))
    except (URLError, TimeoutError, ET.ParseError, OSError, ValueError) as error:
        errors.append(f"{symbol}: Google News search unavailable: {error}")

    try:
        items.extend(parse_yahoo_news(yf.Ticker(symbol).news))
    except Exception as error:
        errors.append(f"{symbol}: Yahoo Finance news unavailable: {error}")

    unique_items: list[NewsItem] = []
    seen: set[str] = set()
    for item in items:
        key = item.link or f"{item.title}:{item.source}"
        if key not in seen:
            seen.add(key)
            unique_items.append(item)
    cutoff = datetime.now(NSE_TZ).timestamp() - 7 * 24 * 60 * 60
    recent_items = [
        item for item in unique_items
        if item.published is None or item.published.timestamp() >= cutoff
    ]
    return recent_items, errors


@lru_cache(maxsize=1)
def _sentiment_analyzer() -> SentimentIntensityAnalyzer:
    return SentimentIntensityAnalyzer()


def sentiment_score(text: str) -> float:
    return round(_sentiment_analyzer().polarity_scores(text)["compound"] * 100, 1)


def _matches_symbol(text: str, symbol: str) -> bool:
    normalized_symbol = symbol.upper().removesuffix(".NS").removesuffix(".BO")
    normalized_text = text.lower()
    if any(alias in normalized_text for alias in SYMBOL_ALIASES.get(normalized_symbol, ())):
        return True
    if normalized_symbol in {"M&M", "LT", "ITC", "BEL", "INFY", "WIPRO", "CIPLA"}:
        return False
    return bool(re.search(rf"(?<![A-Z0-9]){re.escape(normalized_symbol)}(?![A-Z0-9])", text.upper()))


def sentiment_for_symbol(symbol: str, items: Iterable[NewsItem]) -> dict[str, object]:
    matching = [
        item for item in items
        if _matches_symbol(f"{item.title} {item.description}", symbol)
    ]
    if not matching:
        return {
            "news_sentiment": "No matching news",
            "news_score": None,
            "news_count": 0,
            "news_summary": "",
            "news_articles": [],
        }

    scores = [sentiment_score(f"{item.title} {item.description}") for item in matching]
    score = sum(scores) / len(scores)
    label = "Positive" if score >= 15 else "Negative" if score <= -15 else "Neutral"
    articles = [
        {
            "title": item.title,
            "link": item.link,
            "source": item.source,
            "published": item.published.strftime("%d %b %Y, %H:%M IST") if item.published else "Date unavailable",
        }
        for item in matching[:5]
    ]
    return {
        "news_sentiment": label,
        "news_score": round(score, 1),
        "news_count": len(matching),
        "news_summary": " | ".join(item.title for item in matching[:2]),
        "news_articles": articles,
    }
