#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для рекурсивного скачивания файлов с сайта Mercedes-Benz Xentry Update Service
"""

import os
import sys
import requests
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
import logging
from pathlib import Path
import time
from typing import List, Set

class XentryDownloader:
    def __init__(self, base_url: str, download_dir: str = "downloads"):
        """
        Инициализация загрузчика
        
        Args:
            base_url: Базовый URL для скачивания
            download_dir: Директория для сохранения файлов
        """
        self.base_url = base_url.rstrip('/')
        self.download_dir = Path(download_dir)
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })
        
        # Создаем директорию для загрузок
        self.download_dir.mkdir(exist_ok=True)
        
        # Настройка логирования
        self.setup_logging()
        
        # Множество для отслеживания посещенных URL
        self.visited_urls: Set[str] = set()
        
        # Счетчики
        self.downloaded_files = 0
        self.total_size = 0
        
    def setup_logging(self):
        """Настройка системы логирования"""
        logging.basicConfig(
            level=logging.DEBUG,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler('xentry_downloader.log', encoding='utf-8'),
                logging.StreamHandler(sys.stdout)
            ]
        )
        self.logger = logging.getLogger(__name__)
        
    def get_page_content(self, url: str) -> BeautifulSoup:
        """
        Получение содержимого страницы
        
        Args:
            url: URL страницы
            
        Returns:
            BeautifulSoup объект с содержимым страницы
        """
        try:
            self.logger.info(f"Получение содержимого: {url}")
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
            return BeautifulSoup(response.content, 'html.parser')
        except requests.RequestException as e:
            self.logger.error(f"Ошибка при получении {url}: {e}")
            return None
            
    def parse_directory_listing(self, soup: BeautifulSoup, current_url: str) -> tuple:
        """
        Парсинг листинга директории Apache
        
        Args:
            soup: BeautifulSoup объект страницы
            current_url: Текущий URL
            
        Returns:
            Кортеж (список_директорий, список_файлов)
        """
        directories = []
        files = []
        
        self.logger.debug(f"Парсинг HTML содержимого для {current_url}")
        
        # Ищем все ссылки на странице
        links = soup.find_all('a')
        self.logger.debug(f"Найдено ссылок: {len(links)}")
        
        for i, link in enumerate(links):
            href = link.get('href', '')
            name = link.text.strip()
            
            self.logger.debug(f"Обработка ссылки {i+1}: '{name}' -> '{href}'")
            
            # Пропускаем Parent Directory
            if name == "Parent Directory" or href == "../":
                self.logger.debug("Пропускаем Parent Directory")
                continue
                
            if not href:
                self.logger.debug("Пустая ссылка, пропускаем")
                continue
                
            # Ищем предыдущий элемент img для определения типа
            prev_img = None
            prev_sibling = link.previous_sibling
            
            # Ищем IMG тег перед ссылкой
            while prev_sibling:
                if hasattr(prev_sibling, 'name') and prev_sibling.name == 'img':
                    prev_img = prev_sibling
                    break
                prev_sibling = prev_sibling.previous_sibling
                
            # Определяем тип по иконке или по окончанию href
            is_directory = False
            if prev_img and prev_img.get('alt') == '[DIR]':
                is_directory = True
                self.logger.debug(f"Определение типа по иконке [DIR]: {is_directory}")
            elif href.endswith('/'):
                is_directory = True
                self.logger.debug(f"Определение типа по окончанию '/': {is_directory}")
            elif prev_img and prev_img.get('alt') == '[FILE]':
                is_directory = False
                self.logger.debug(f"Определение типа по иконке [FILE]: {is_directory}")
                
            full_url = urljoin(current_url, href)
            
            if is_directory:
                directories.append((name, full_url))
                self.logger.info(f"Найдена директория: {name} -> {full_url}")
            else:
                # Для файлов размер пока ставим 0, так как его сложно извлечь из PRE формата
                size = 0
                files.append((name, full_url, size))
                self.logger.info(f"Найден файл: {name} -> {full_url} ({size} байт)")
                
        return directories, files
        
    def download_file(self, file_url: str, local_path: Path) -> bool:
        """
        Скачивание файла
        
        Args:
            file_url: URL файла
            local_path: Локальный путь для сохранения
            
        Returns:
            True если файл успешно скачан, False иначе
        """
        try:
            # Создаем директорию если не существует
            local_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Проверяем, существует ли файл уже
            if local_path.exists():
                self.logger.info(f"Файл уже существует: {local_path}")
                return True
                
            self.logger.info(f"Скачивание: {file_url} -> {local_path}")
            
            response = self.session.get(file_url, stream=True, timeout=60)
            response.raise_for_status()
            
            with open(local_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        
            file_size = local_path.stat().st_size
            self.downloaded_files += 1
            self.total_size += file_size
            
            self.logger.info(f"Успешно скачан: {local_path} ({file_size} байт)")
            return True
            
        except Exception as e:
            self.logger.error(f"Ошибка при скачивании {file_url}: {e}")
            # Удаляем частично скачанный файл
            if local_path.exists():
                local_path.unlink()
            return False
            
    def get_relative_path(self, url: str) -> str:
        """
        Получение относительного пути из URL
        
        Args:
            url: URL
            
        Returns:
            Относительный путь
        """
        parsed_base = urlparse(self.base_url)
        parsed_url = urlparse(url)
        
        # Убираем базовый путь
        base_path = parsed_base.path.rstrip('/')
        url_path = parsed_url.path
        
        if url_path.startswith(base_path):
            relative_path = url_path[len(base_path):].lstrip('/')
        else:
            relative_path = url_path.lstrip('/')
            
        return relative_path
        
    def crawl_directory(self, url: str, max_depth: int = 10, current_depth: int = 0):
        """
        Рекурсивный обход директории
        
        Args:
            url: URL директории
            max_depth: Максимальная глубина рекурсии
            current_depth: Текущая глубина
        """
        if current_depth > max_depth:
            self.logger.warning(f"Достигнута максимальная глубина рекурсии: {url}")
            return
            
        if url in self.visited_urls:
            self.logger.debug(f"URL уже посещен: {url}")
            return
            
        self.visited_urls.add(url)
        
        # Получаем содержимое страницы
        soup = self.get_page_content(url)
        if not soup:
            return
            
        # Парсим листинг директории
        directories, files = self.parse_directory_listing(soup, url)
        
        # Скачиваем файлы
        for file_name, file_url, file_size in files:
            relative_path = self.get_relative_path(file_url)
            local_path = self.download_dir / relative_path
            
            self.download_file(file_url, local_path)
            
            # Небольшая пауза между скачиваниями
            time.sleep(0.1)
            
        # Рекурсивно обходим поддиректории
        for dir_name, dir_url in directories:
            self.logger.info(f"Переход в директорию: {dir_name}")
            self.crawl_directory(dir_url, max_depth, current_depth + 1)
            
    def start_download(self, max_depth: int = 10):
        """
        Запуск процесса скачивания
        
        Args:
            max_depth: Максимальная глубина рекурсии
        """
        self.logger.info(f"Начало скачивания с {self.base_url}")
        self.logger.info(f"Файлы будут сохранены в: {self.download_dir.absolute()}")
        
        start_time = time.time()
        
        try:
            self.crawl_directory(self.base_url, max_depth)
        except KeyboardInterrupt:
            self.logger.info("Скачивание прервано пользователем")
        except Exception as e:
            self.logger.error(f"Критическая ошибка: {e}")
        finally:
            end_time = time.time()
            duration = end_time - start_time
            
            self.logger.info("=" * 50)
            self.logger.info("СТАТИСТИКА СКАЧИВАНИЯ")
            self.logger.info(f"Скачано файлов: {self.downloaded_files}")
            self.logger.info(f"Общий размер: {self.total_size / (1024*1024):.2f} МБ")
            self.logger.info(f"Время выполнения: {duration:.2f} секунд")
            self.logger.info(f"Посещено URL: {len(self.visited_urls)}")
            self.logger.info("=" * 50)


def main():
    """Главная функция"""
    # URL для скачивания
    base_url = "https://xentryupdateservice.i.mercedes-benz.com/msi-updates/prod/2023-12/"
    
    # Директория для сохранения файлов
    download_dir = "mercedes_xentry_downloads"
    
    # Создаем экземпляр загрузчика
    downloader = XentryDownloader(base_url, download_dir)
    
    # Запускаем скачивание
    downloader.start_download(max_depth=15)


if __name__ == "__main__":
    main()