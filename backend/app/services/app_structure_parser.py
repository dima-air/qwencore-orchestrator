"""
@file: app_structure_parser.py
@description: Лёгкий разбор HTML (заголовок, формы, ссылки) для подсказок рекордера.
@dependencies: beautifulsoup4, httpx
@created: 2026-04-08
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import httpx
from bs4 import BeautifulSoup


@dataclass
class PageAnalysisResult:
    title: str
    description: str
    forms_count: int
    links_count: int
    inputs_count: int
    buttons_count: int
    headings: list[str]
    charset: str | None
    language: str | None

    def to_dict(self) -> dict:
        return asdict(self)


class ApplicationStructureParser:
    """Парсинг структуры страницы без выполнения JavaScript."""

    def analyze_html(self, html: str, base_url: str = "") -> PageAnalysisResult:
        soup = BeautifulSoup(html, "html.parser")
        title_el = soup.find("title")
        title = title_el.get_text(strip=True) if title_el else ""
        desc_el = soup.find("meta", attrs={"name": "description"})
        description = ""
        if desc_el and desc_el.get("content"):
            description = str(desc_el["content"]).strip()
        forms = soup.find_all("form")
        links = soup.find_all("a", href=True)
        inputs = soup.find_all(["input", "textarea", "select"])
        buttons = soup.find_all("button") + soup.find_all("input", {"type": "button"})
        headings: list[str] = []
        for tag in ("h1", "h2", "h3"):
            for h in soup.find_all(tag)[:5]:
                t = h.get_text(strip=True)
                if t:
                    headings.append(t[:200])
                if len(headings) >= 12:
                    break
            if len(headings) >= 12:
                break
        charset = None
        ct = soup.find("meta", attrs={"http-equiv": lambda x: x and "content-type" in str(x).lower()})
        if ct and ct.get("content"):
            for part in str(ct["content"]).split(";"):
                part = part.strip()
                if part.lower().startswith("charset="):
                    charset = part.split("=", 1)[1].strip()
        html_el = soup.find("html")
        language = html_el.get("lang") if html_el else None
        return PageAnalysisResult(
            title=title or base_url,
            description=description,
            forms_count=len(forms),
            links_count=len(links),
            inputs_count=len(inputs),
            buttons_count=len(buttons),
            headings=headings,
            charset=charset,
            language=language,
        )

    async def analyze_url(self, url: str, *, timeout: float = 20.0, verify_tls: bool = True) -> PageAnalysisResult:
        async with httpx.AsyncClient(
            follow_redirects=True,
            verify=verify_tls,
            headers={"User-Agent": "SmartLMS-Recorder/1.0"},
        ) as client:
            resp = await client.get(url, timeout=timeout)
            resp.raise_for_status()
            text = resp.text
        return self.analyze_html(text, url)
