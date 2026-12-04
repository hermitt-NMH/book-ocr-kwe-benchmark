"""Book Search API client: Google Books API (primary, free API key, no credit card)
with optional Open Library API fallback (100% keyless) and persistent local JSON cache.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

import requests

from src.schemas import BookCandidate
from src.stopwords_vi import normalize_whitespace

GOOGLE_BOOKS_ENDPOINT = "https://www.googleapis.com/books/v1/volumes"
OPEN_LIBRARY_ENDPOINT = "https://openlibrary.org/search.json"


class GoogleBooksSearcher:
    """Query Google Books API (with optional Open Library fallback) and local disk cache."""

    def __init__(
        self,
        api_key: str | None = None,
        cache_path: str | Path = "cache/google_books_cache.json",
        timeout: int = 12,
        provider: str = "auto",  # "google", "openlibrary", or "auto" (google -> openlibrary on 429)
    ) -> None:
        self.api_key = (api_key if api_key is not None else os.getenv("GOOGLE_BOOKS_API_KEY", "")).strip()
        self.cache_path = Path(cache_path)
        self.timeout = timeout
        self.provider = provider
        self._cache: dict[str, list[dict]] = self._load_cache()

    def _load_cache(self) -> dict[str, list[dict]]:
        if self.cache_path.exists():
            try:
                return json.loads(self.cache_path.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def _save_cache(self) -> None:
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(
            json.dumps(self._cache, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def _search_openlibrary(self, clean_q: str, max_results: int) -> tuple[list[BookCandidate], float, str | None]:
        t0 = time.perf_counter()
        try:
            resp = requests.get(
                OPEN_LIBRARY_ENDPOINT,
                params={"q": clean_q, "limit": max_results},
                timeout=self.timeout,
            )
            latency_ms = (time.perf_counter() - t0) * 1000.0
            if resp.status_code != 200:
                return [], latency_ms, f"OpenLibrary HTTP {resp.status_code}"

            docs = (resp.json() or {}).get("docs", []) or []
            candidates: list[BookCandidate] = []
            for doc in docs[:max_results]:
                isbns = doc.get("isbn") or []
                isbn_13 = next((x for x in isbns if len(x) == 13), "")
                isbn_10 = next((x for x in isbns if len(x) == 10), "")
                cover_id = doc.get("cover_i")
                thumb = f"https://covers.openlibrary.org/b/id/{cover_id}-M.jpg" if cover_id else ""
                key = doc.get("key", "")
                candidates.append(
                    BookCandidate(
                        title=doc.get("title", ""),
                        authors=doc.get("author_name") or [],
                        publisher=(doc.get("publisher") or [""])[0] if doc.get("publisher") else "",
                        published_date=str(doc.get("first_publish_year") or ""),
                        isbn_13=isbn_13,
                        isbn_10=isbn_10,
                        thumbnail=thumb,
                        info_link=f"https://openlibrary.org{key}" if key else "",
                    )
                )
            return candidates, latency_ms, None
        except Exception as exc:
            return [], (time.perf_counter() - t0) * 1000.0, str(exc)

    def _search_google(self, clean_q: str, max_results: int) -> tuple[list[BookCandidate], float, str | None]:
        params: dict[str, str | int] = {
            "q": clean_q,
            "maxResults": max_results,
            "printType": "books",
        }
        if self.api_key:
            params["key"] = self.api_key

        t0 = time.perf_counter()
        try:
            resp = None
            for attempt in range(3):
                if attempt > 0:
                    time.sleep(1.5 * attempt)
                resp = requests.get(GOOGLE_BOOKS_ENDPOINT, params=params, timeout=self.timeout)
                if resp.status_code == 429 and self.api_key and attempt < 2:
                    continue
                if resp.status_code in (500, 502, 503, 504) and attempt < 2:
                    continue
                break
            time.sleep(0.08)
            latency_ms = (time.perf_counter() - t0) * 1000.0

            if resp.status_code == 429:
                return [], latency_ms, (
                    "HTTP 429 (Quota exceeded). Hãy thêm GOOGLE_BOOKS_API_KEY miễn phí vào file .env "
                    "(không cần thẻ Visa)."
                )
            if resp.status_code != 200:
                return [], latency_ms, f"HTTP {resp.status_code}: {resp.text[:200]}"

            items = (resp.json() or {}).get("items", []) or []
            candidates: list[BookCandidate] = []
            for item in items:
                info = item.get("volumeInfo", {}) or {}
                isbn_13 = ""
                isbn_10 = ""
                for ident in info.get("industryIdentifiers", []) or []:
                    id_type = ident.get("type", "")
                    if id_type == "ISBN_13":
                        isbn_13 = ident.get("identifier", "")
                    elif id_type == "ISBN_10":
                        isbn_10 = ident.get("identifier", "")

                image_links = info.get("imageLinks", {}) or {}
                thumb = image_links.get("thumbnail") or image_links.get("smallThumbnail") or ""

                candidates.append(
                    BookCandidate(
                        title=info.get("title", ""),
                        authors=info.get("authors", []) or [],
                        publisher=info.get("publisher", ""),
                        published_date=info.get("publishedDate", ""),
                        isbn_13=isbn_13,
                        isbn_10=isbn_10,
                        thumbnail=thumb,
                        info_link=info.get("infoLink", ""),
                    )
                )
            return candidates, latency_ms, None
        except Exception as exc:
            return [], (time.perf_counter() - t0) * 1000.0, str(exc)

    def search(
        self,
        query: str,
        max_results: int = 5,
        use_cache: bool = True,
    ) -> tuple[list[BookCandidate], float, str | None]:
        """Search book database and return (candidates, latency_ms, error)."""
        clean_q = normalize_whitespace(query)
        if not clean_q:
            return [], 0.0, "empty_query"

        cache_key = f"{self.provider}|{clean_q.lower()}|{max_results}"
        if use_cache and cache_key in self._cache:
            return [BookCandidate(**item) for item in self._cache[cache_key]], 0.0, None

        if self.provider == "openlibrary":
            cands, lat, err = self._search_openlibrary(clean_q, max_results)
        elif self.provider == "google":
            cands, lat, err = self._search_google(clean_q, max_results)
        else:
            # Auto: prefer Google Books when key is set; if 429/keyless, fall back to Open Library
            if self.api_key:
                cands, lat, err = self._search_google(clean_q, max_results)
                if err and "429" in err:
                    cands, lat2, err2 = self._search_openlibrary(clean_q, max_results)
                    lat += lat2
                    err = err2
            else:
                cands, lat, err = self._search_openlibrary(clean_q, max_results)

        if not err:
            self._cache[cache_key] = [c.to_dict() for c in cands]
            self._save_cache()
        return cands, lat, err
