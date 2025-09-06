#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скрипт для проверки полноты скачивания файлов с сайта Mercedes-Benz Xentry
"""

import os
import requests
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
import logging
from pathlib import Path
import sys
from typing import Set, List, Tuple

class DownloadVerifier:
    def __init__(self, base_url: str, download_dir: str = "mercedes_xentry_downloads"):
        """
        Инициализация верификатора
        
        Args:
            base_url: Базовый URL для проверки
            download_dir: Директория со скачанными файлами
        """
        self.base_url = base_url.rstrip('/')
        self.download_dir = Path(download_dir)
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        })
        
        # Настройка логирования
        self.setup_logging()
        
        # Множества для отслеживания файлов
        self.visited_urls: Set[str] = set()
        self.expected_files: Set[str] = set()
        self.found_files: Set[str] = set()
        self.missing_files: List[Tuple[str, str]] = []  # (relative_path, full_url)
        
    def setup_logging(self):
        """Настройка системы логирования"""
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler('verify_download.log', encoding='utf-8'),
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
            self.logger.debug(f"Получение содержимого: {url}")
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
        
        # Ищем все ссылки на странице
        links = soup.find_all('a')
        
        for link in links:
            href = link.get('href', '')
            name = link.text.strip()
            
            # Пропускаем Parent Directory
            if name == "Parent Directory" or href == "../":
                continue
                
            if not href:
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
            elif href.endswith('/'):
                is_directory = True
                
            full_url = urljoin(current_url, href)
            
            if is_directory:
                directories.append((name, full_url))
            else:
                files.append((name, full_url))
                
        return directories, files
        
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
        
    def scan_remote_files(self, url: str, max_depth: int = 10, current_depth: int = 0):
        """
        Рекурсивный сканирование удаленных файлов
        
        Args:
            url: URL директории
            max_depth: Максимальная глубина рекурсии
            current_depth: Текущая глубина
        """
        if current_depth > max_depth:
            self.logger.warning(f"Достигнута максимальная глубина рекурсии: {url}")
            return
            
        if url in self.visited_urls:
            return
            
        self.visited_urls.add(url)
        
        # Получаем содержимое страницы
        soup = self.get_page_content(url)
        if not soup:
            return
            
        # Парсим листинг директории
        directories, files = self.parse_directory_listing(soup, url)
        
        # Добавляем файлы в список ожидаемых
        for file_name, file_url in files:
            relative_path = self.get_relative_path(file_url)
            self.expected_files.add(relative_path)
            
        # Рекурсивно сканируем поддиректории
        for dir_name, dir_url in directories:
            self.scan_remote_files(dir_url, max_depth, current_depth + 1)
            
    def scan_local_files(self):
        """Сканирование локальных файлов"""
        if not self.download_dir.exists():
            self.logger.error(f"Директория {self.download_dir} не существует")
            return
            
        for file_path in self.download_dir.rglob('*'):
            if file_path.is_file():
                # Получаем относительный путь от download_dir
                relative_path = file_path.relative_to(self.download_dir)
                self.found_files.add(str(relative_path))
                
    def compare_files(self):
        """Сравнение удаленных и локальных файлов"""
        self.logger.info("Сравнение файлов...")
        
        # Создаем множества для сравнения - оставляем пути как есть
        expected_paths = set(self.expected_files)
        found_paths = set(str(path) for path in self.found_files)
        
        # Находим отсутствующие файлы - прямое сравнение
        missing_paths = expected_paths - found_paths
        
        # Добавляем отсутствующие файлы в список
        for missing_path in missing_paths:
            full_url = urljoin(self.base_url + '/', missing_path)
            self.missing_files.append((missing_path, full_url))
                
        self.logger.info(f"Ожидаемых файлов: {len(self.expected_files)}")
        self.logger.info(f"Найденных файлов: {len(self.found_files)}")
        self.logger.info(f"Отсутствующих файлов: {len(self.missing_files)}")
        
    def save_missing_files_report(self, filename: str = "missing_files.txt"):
        """Сохранение отчета об отсутствующих файлах"""
        import datetime
        
        with open(filename, 'w', encoding='utf-8') as f:
            f.write("ОТЧЕТ ОБ ОТСУТСТВУЮЩИХ ФАЙЛАХ\n")
            f.write("=" * 50 + "\n\n")
            f.write(f"Дата проверки: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"Базовый URL: {self.base_url}\n")
            f.write(f"Локальная директория: {self.download_dir.absolute()}\n\n")
            f.write(f"Всего ожидалось файлов: {len(self.expected_files)}\n")
            f.write(f"Найдено локально: {len(self.found_files)}\n")
            f.write(f"Отсутствует: {len(self.missing_files)}\n\n")
            
            if self.missing_files:
                f.write("СПИСОК ОТСУТСТВУЮЩИХ ФАЙЛОВ:\n")
                f.write("-" * 30 + "\n")
                for i, (relative_path, full_url) in enumerate(self.missing_files, 1):
                    f.write(f"{i:3d}. {relative_path}\n")
                    f.write(f"     URL: {full_url}\n\n")
            else:
                f.write("ВСЕ ФАЙЛЫ СКАЧАНЫ УСПЕШНО!\n")
                
        self.logger.info(f"Отчет сохранен в файл: {filename}")
        
    def verify_download(self, max_depth: int = 15):
        """
        Запуск проверки скачивания
        
        Args:
            max_depth: Максимальная глубина рекурсии
        """
        self.logger.info(f"Начало проверки скачивания с {self.base_url}")
        self.logger.info(f"Проверка локальной директории: {self.download_dir.absolute()}")
        
        try:
            # Сканируем удаленные файлы
            self.logger.info("Сканирование удаленных файлов...")
            self.scan_remote_files(self.base_url, max_depth)
            
            # Сканируем локальные файлы
            self.logger.info("Сканирование локальных файлов...")
            self.scan_local_files()
            
            # Сравниваем файлы
            self.compare_files()
            
            # Сохраняем отчет
            self.save_missing_files_report()
            
        except KeyboardInterrupt:
            self.logger.info("Проверка прервана пользователем")
        except Exception as e:
            self.logger.error(f"Критическая ошибка: {e}")
        finally:
            self.logger.info("=" * 50)
            self.logger.info("РЕЗУЛЬТАТЫ ПРОВЕРКИ")
            self.logger.info(f"Посещено URL: {len(self.visited_urls)}")
            self.logger.info(f"Ожидаемых файлов: {len(self.expected_files)}")
            self.logger.info(f"Найденных файлов: {len(self.found_files)}")
            self.logger.info(f"Отсутствующих файлов: {len(self.missing_files)}")
            if self.missing_files:
                self.logger.warning("ВНИМАНИЕ: Обнаружены отсутствующие файлы!")
                self.logger.info("Подробности в файле missing_files.txt")
            else:
                self.logger.info("✅ ВСЕ ФАЙЛЫ СКАЧАНЫ УСПЕШНО!")
            self.logger.info("=" * 50)


def main():
    """Главная функция"""
    # URL для проверки
    base_url = "https://xentryupdateservice.i.mercedes-benz.com/msi-updates/prod/2023-12/"
    
    # Директория со скачанными файлами
    download_dir = "mercedes_xentry_downloads"
    
    # Создаем экземпляр верификатора
    verifier = DownloadVerifier(base_url, download_dir)
    
    # Запускаем проверку
    verifier.verify_download(max_depth=15)


if __name__ == "__main__":
    main()