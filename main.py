import logging
import sys
from vk_bot import VkBot
from dotenv import load_dotenv
import os


# Конфигурация из файла .env
load_dotenv()

"""Токен пользователя ВК"""
USER_TOKEN = os.getenv('USER_TOKEN')
"""Токен группы ВК"""
GROUP_TOKEN = os.getenv('GROUP_TOKEN')
"""ID группы ВК 'VK_bot_python_2026' """
GROUP_ID = os.getenv('GROUP_ID')
"""Имя базы данных PostgreSQL"""
DB_NAME = os.getenv('DB_NAME')
"""Имя пользователя базы данных PostgreSQL"""
DB_USER = os.getenv('DB_USER')
"""Пароль от базы данных PostgreSQL"""
DB_PASSWORD = os.getenv('DB_PASSWORD')
"""HOST для DSN"""
DB_HOST = os.getenv('DB_HOST')
"""Номер порта для DSN"""
DB_PORT = os.getenv('DB_PORT')


def setup_logging() -> None:
    """Настройка логирования в файл и консоль"""

    # Создаём логгер
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    # Форматировщик
    formatter = logging.Formatter(
        f'%(asctime)s | %(name)s | %(levelname)s | %(filename)s:%(lineno)d | '
        f'%(message)s'
    )

    # Обработчик для файла
    file_handler = logging.FileHandler('vk_bot.log', encoding='utf-8')
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)

    # Обработчик для консоли
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    # Добавляем обработчики
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)


if __name__ == "__main__":
    # Настройка логирования
    setup_logging()
    logger = logging.getLogger(__name__)

    DATABASE_URL = (
        f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
    )

    try:
        bot = VkBot(USER_TOKEN, GROUP_TOKEN, int(GROUP_ID), DATABASE_URL)
        logger.info("Инициализация бота завершена, запуск...")
        bot.run()
    except Exception as e:
        logger.critical(f"Не удалось запустить бота: {e}")
        sys.exit(1)
