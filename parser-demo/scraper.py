#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Парсер каталога книг (books.toscrape.com) -> Excel / CSV / HTML-отчёт.

Демонстрационный проект для портфолио: показывает полный цикл работы
парсера — обход страниц, извлечение данных, обработка ошибок и выгрузка
в удобные для заказчика форматы.

Запуск:
    python scraper.py --pages 5
    python scraper.py --pages 20 --out data/books

Результат:
    data/books.xlsx   — таблица Excel с оформлением
    data/books.csv    — тот же набор данных в CSV (UTF-8)
    data/books.html   — готовый отчёт для просмотра в браузере
"""

from __future__ import annotations

import argparse
import csv
import html
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

BASE_URL = "https://books.toscrape.com/"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; PortfolioParser/1.0; +demo)"}
RATINGS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5}


@dataclass
class Book:
    """Одна запись каталога."""

    title: str
    price: float
    currency: str
    in_stock: bool
    rating: int
    url: str


def fetch(session: requests.Session, url: str, retries: int = 3) -> str:
    """Скачивает страницу с повторами при сетевых сбоях."""
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            response = session.get(url, headers=HEADERS, timeout=20)
            response.raise_for_status()
            # Сайт отдаёт UTF-8, но без явного charset в заголовке:
            # requests по умолчанию решает, что это latin-1, и ломает «£».
            if not response.encoding or response.encoding.lower() in ("iso-8859-1", "windows-1252"):
                response.encoding = "utf-8"
            return response.text
        except requests.RequestException as exc:
            last_error = exc
            print(f"  ! попытка {attempt}/{retries} не удалась: {exc}", file=sys.stderr)
            time.sleep(1.5 * attempt)
    raise RuntimeError(f"Не удалось скачать {url}") from last_error


def parse_price(raw: str) -> tuple[float, str]:
    """'£51.77' -> (51.77, '£')."""
    match = re.search(r"([^\d\s.,]+)?\s*([\d]+(?:[.,]\d+)?)", raw)
    if not match:
        return 0.0, ""
    currency = (match.group(1) or "").strip()
    value = float(match.group(2).replace(",", "."))
    return value, currency


def parse_stock(card) -> bool:
    """Наличие товара: в каталоге есть только «In stock» / «Out of stock»."""
    tag = card.select_one("p.instock.availability")
    if not tag:
        return False
    text = tag.get_text(" ", strip=True).lower()
    return "in stock" in text and "out of stock" not in text


def parse_page(page_html: str, page_url: str) -> tuple[list[Book], str | None]:
    """Разбирает страницу каталога и возвращает записи + ссылку на следующую."""
    soup = BeautifulSoup(page_html, "html.parser")
    books: list[Book] = []

    for card in soup.select("article.product_pod"):
        link = card.select_one("h3 a")
        price_tag = card.select_one("p.price_color")
        rating_tag = card.select_one("p.star-rating")

        if not (link and price_tag):
            continue

        price, currency = parse_price(price_tag.get_text(strip=True))
        rating_class = rating_tag["class"][1] if rating_tag and len(rating_tag["class"]) > 1 else ""
        books.append(
            Book(
                title=link.get("title", "").strip(),
                price=price,
                currency=currency,
                in_stock=parse_stock(card),
                rating=RATINGS.get(rating_class, 0),
                url=urljoin(page_url, link["href"]),
            )
        )

    next_link = soup.select_one("li.next a")
    next_url = urljoin(page_url, next_link["href"]) if next_link else None
    return books, next_url


def scrape(pages: int, delay: float) -> list[Book]:
    """Обходит указанное количество страниц каталога."""
    session = requests.Session()
    url: str | None = BASE_URL
    result: list[Book] = []

    for page in range(1, pages + 1):
        if not url:
            print("Страницы закончились — останавливаюсь.")
            break
        print(f"Страница {page}: {url}")
        books, url = parse_page(fetch(session, url), url)
        result.extend(books)
        print(f"  найдено записей: {len(books)}")
        time.sleep(delay)

    return result


def save_csv(books: list[Book], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.writer(fh, delimiter=";")
        writer.writerow(["№", "Название", "Цена", "Валюта", "В наличии", "Рейтинг", "Ссылка"])
        for index, book in enumerate(books, start=1):
            writer.writerow(
                [index, book.title, book.price, book.currency, "Да" if book.in_stock else "Нет", book.rating, book.url]
            )


def save_xlsx(books: list[Book], path: Path) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Товары"

    headers = ["№", "Название", "Цена", "Валюта", "В наличии", "Рейтинг", "Ссылка"]
    ws.append(headers)

    for index, book in enumerate(books, start=1):
        ws.append(
            [index, book.title, book.price, book.currency, "Да" if book.in_stock else "Нет", book.rating, book.url]
        )

    header_fill = PatternFill("solid", fgColor="1F4E78")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")

    widths = [6, 55, 10, 8, 12, 10, 60]
    for column, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(column)].width = width

    for row in ws.iter_rows(min_row=2, max_col=len(headers)):
        row[2].number_format = "0.00"
        for cell in (row[0], row[4], row[5]):
            cell.alignment = Alignment(horizontal="center")

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{ws.max_row}"
    wb.save(path)


def save_html(books: list[Book], path: Path, pages: int) -> None:
    total = sum(book.price for book in books)
    average = total / len(books) if books else 0
    in_stock = sum(1 for book in books if book.in_stock)
    rows = "\n".join(
        f"""<tr>
            <td class="num">{i}</td>
            <td>{html.escape(book.title)}</td>
            <td class="num">{book.price:.2f} {html.escape(book.currency)}</td>
            <td class="num">{'Да' if book.in_stock else 'Нет'}</td>
            <td class="num stars">{'★' * book.rating}{'☆' * (5 - book.rating)}</td>
        </tr>"""
        for i, book in enumerate(books, start=1)
    )

    document = f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<title>Отчёт парсера — книги</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ font-family: "Segoe UI", Arial, sans-serif; background: #f4f6f9; margin: 0; padding: 40px; color: #1c2430; }}
  .wrap {{ max-width: 1000px; margin: 0 auto; background: #fff; border-radius: 14px; box-shadow: 0 12px 40px rgba(20,40,80,.12); overflow: hidden; }}
  header {{ background: #1f4e78; color: #fff; padding: 26px 32px; }}
  header h1 {{ margin: 0 0 6px; font-size: 23px; }}
  header p {{ margin: 0; opacity: .85; font-size: 14px; }}
  .stats {{ display: flex; gap: 16px; padding: 24px 32px 4px; }}
  .card {{ flex: 1; background: #f0f4fa; border-radius: 10px; padding: 14px 18px; }}
  .card span {{ display: block; font-size: 11px; text-transform: uppercase; letter-spacing: .06em; color: #5a6b80; }}
  .card b {{ font-size: 24px; color: #1f4e78; }}
  table {{ width: 100%; border-collapse: collapse; margin: 18px 0 0; font-size: 14px; }}
  th {{ text-align: left; background: #e8eef7; color: #24364d; padding: 11px 16px; font-weight: 600; }}
  td {{ padding: 9px 16px; border-top: 1px solid #eef1f5; }}
  tr:nth-child(even) td {{ background: #fafbfd; }}
  td.num {{ text-align: right; white-space: nowrap; }}
  th:nth-child(1), th:nth-child(3), th:nth-child(4), th:nth-child(5) {{ text-align: right; }}
  td.stars {{ color: #d99b1c; letter-spacing: 2px; }}
  footer {{ padding: 16px 32px 24px; color: #7b8798; font-size: 12px; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>Каталог книг — отчёт парсера</h1>
    <p>Источник: books.toscrape.com · обработано страниц: {pages}</p>
  </header>
  <div class="stats">
    <div class="card"><span>Записей</span><b>{len(books)}</b></div>
    <div class="card"><span>Сумма, {html.escape(books[0].currency if books else '')}</span><b>{total:,.2f}</b></div>
    <div class="card"><span>Средняя цена</span><b>{average:,.2f}</b></div>
    <div class="card"><span>В наличии</span><b>{in_stock}</b></div>
  </div>
  <table>
    <thead><tr><th>№</th><th>Название</th><th>Цена</th><th>В наличии</th><th>Рейтинг</th></tr></thead>
    <tbody>{rows}</tbody>
  </table>
  <footer>Сформировано автоматически скриптом scraper.py</footer>
</div>
</body>
</html>"""
    path.write_text(document, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Парсер каталога книг с выгрузкой в Excel/CSV/HTML")
    parser.add_argument("--pages", type=int, default=5, help="сколько страниц обойти (по умолчанию 5)")
    parser.add_argument("--out", default="data/books", help="базовый путь для файлов результата")
    parser.add_argument("--delay", type=float, default=0.4, help="пауза между запросами, сек")
    args = parser.parse_args()

    books = scrape(args.pages, args.delay)
    if not books:
        print("Ничего не найдено.", file=sys.stderr)
        return 1

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)

    save_csv(books, out.with_suffix(".csv"))
    save_xlsx(books, out.with_suffix(".xlsx"))
    save_html(books, out.with_suffix(".html"), args.pages)

    print(f"\nГотово: {len(books)} записей")
    for ext in ("xlsx", "csv", "html"):
        print(f"  {out.with_suffix('.' + ext)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
