#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Отладочный скрипт для анализа HTML структуры сайта
"""

import requests
from bs4 import BeautifulSoup

def analyze_html():
    url = "https://xentryupdateservice.i.mercedes-benz.com/msi-updates/prod/2023-12/"
    
    session = requests.Session()
    session.headers.update({
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
    })
    
    print(f"Получение содержимого: {url}")
    response = session.get(url, timeout=30)
    response.raise_for_status()
    
    print(f"Статус ответа: {response.status_code}")
    print(f"Content-Type: {response.headers.get('content-type')}")
    print(f"Размер содержимого: {len(response.content)} байт")
    print()
    
    # Выводим сырой HTML
    print("=== СЫРОЙ HTML ===")
    print(response.text[:2000])  # Первые 2000 символов
    print("=" * 50)
    print()
    
    # Парсим с BeautifulSoup
    soup = BeautifulSoup(response.content, 'html.parser')
    
    print("=== СТРУКТУРА HTML ===")
    print(f"Заголовок: {soup.title}")
    print(f"Найдено таблиц: {len(soup.find_all('table'))}")
    print(f"Найдено строк <tr>: {len(soup.find_all('tr'))}")
    print(f"Найдено ссылок <a>: {len(soup.find_all('a'))}")
    print()
    
    # Анализируем все ссылки
    print("=== ВСЕ ССЫЛКИ ===")
    for i, link in enumerate(soup.find_all('a')):
        href = link.get('href', '')
        text = link.text.strip()
        print(f"{i+1}. '{text}' -> '{href}'")
    print()
    
    # Анализируем структуру без таблиц
    print("=== АЛЬТЕРНАТИВНЫЙ ПОИСК ===")
    # Ищем все элементы с иконками
    for img in soup.find_all('img'):
        alt = img.get('alt', '')
        if alt in ['[DIR]', '[FILE]']:
            parent = img.parent
            if parent and parent.name == 'a':
                href = parent.get('href', '')
                text = parent.text.strip()
                print(f"Иконка {alt}: '{text}' -> '{href}'")

if __name__ == "__main__":
    analyze_html()