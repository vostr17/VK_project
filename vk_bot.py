import os
import json
import vk_api
from vk_api.bot_longpoll import VkBotLongPoll, VkBotEventType
from vk_api.keyboard import VkKeyboard, VkKeyboardColor
import re
import logging
from typing import Optional, List
from database import DatabaseManager
import requests

logger = logging.getLogger(__name__)

class VkBot:
    def __init__(
            self,
            user_token,
            group_token: str,
            group_id: int,
            database_url: str
    ):
        self.group_token = group_token
        self.group_id = group_id
        self.user_token = user_token
        self.vk_session = vk_api.VkApi(token=self.group_token)
        self.longpoll = VkBotLongPoll(self.vk_session, group_id)
        self.vk = self.vk_session.get_api()
        self.db_manager = DatabaseManager(database_url)
        self.keyboard = self._keyboard()

    def _keyboard(self) -> str:
        """
        Создание клавиатуры с кнопками
        """
        keyboard = VkKeyboard(one_time=False, inline=False)
        # Первая строка
        keyboard.add_button("Анкета", color=VkKeyboardColor.PRIMARY)
        keyboard.add_button("Предложить друга", color=VkKeyboardColor.SECONDARY)
        # Вторая строка
        keyboard.add_line()
        keyboard.add_button("Сохранить", color=VkKeyboardColor.POSITIVE)
        keyboard.add_button("Отклонить", color=VkKeyboardColor.NEGATIVE)
        # Третья строка
        keyboard.add_line()
        keyboard.add_button("Помощь", color=VkKeyboardColor.SECONDARY)
        keyboard.add_button("Избранное", color=VkKeyboardColor.PRIMARY)
        return keyboard.get_keyboard()

    def get_city_id(self, city_name: str) -> int:
        """
        Получение ID города по названию

        :param city_name: название города

        return: ID города из базы ВК

        """
        try:
            response = self.vk.database.getCities(
                access_token=self.user_token,
                region_id=1,  # Россия
                q=city_name,
                count=1
            )
            if response['items']:
                return response['items'][0]['id']
        except Exception as e:
            logger.error(f"Ошибка получения ID города '{city_name}': {e}")
        return 0


    def search_vk_users(self, user_id: int) -> bool:
        """
        Поиск пользователей ВК по данным анкеты

        :param user_id: ID текущего пользователя ВК
        """
        try:
            profile = self.db_manager.get_user_profile(user_id)
            if not profile:
                self.send_message(
                    user_id,
                    "Сначала заполните анкету!",
                    keyboard=self.keyboard
                )
                return False

            # Запрос к VK API
            vk_response = self.vk.users.search(
                access_token=self.user_token,
                count=10,
                has_photos=1,
                city=self.get_city_id(profile.city),
                age_from=profile.age - 2,
                age_to=profile.age + 2,
                sex=1 if profile.sex == 'женский' else 2

            )

            candidates_data = []
            for user in vk_response['items']:

                # Получаем топ-3 фото по количеству лайков
                photos = self.get_top_photos(user['id'])

                candidates_data.append({
                    'user_id': user_id,
                    'candidate_id': user['id'],
                    'first_name': user['first_name'],
                    'last_name': user['last_name'],
                    'profile_url': f"https://vk.com/id{user['id']}",
                    'photo_1': photos[0] if len(photos) > 0 else '',
                    'photo_2': photos[1] if len(photos) > 1 else '',
                    'photo_3': photos[2] if len(photos) > 2 else ''
                    })


            if self.db_manager.add_candidates(user_id, candidates_data):
                msg = (
                    f"Найдено {len(candidates_data)} кандидатов. "
                    f"Используйте «Предложить друга» для просмотра."
                )
                self.send_message(user_id, msg, keyboard=self.keyboard)
                msg = (
                    f"Поиск кандидатов по данным 'Анкеты': "
                    f"{profile.city}, {profile.age}, {profile.sex}"
                )
                self.db_manager.log_event(user_id, msg, "успешно")
                return True
            else:
                return False
        except Exception as e:
            msg = (
                f"Поиск кандидатов по данным 'Анкеты': "
                f"{profile.city}, {profile.age}, {profile.sex}"
            )
            self.db_manager.log_event(user_id, msg, f"Ошибка: {e}")
            logger.error(f"Ошибка поиска пользователей ВК для {user_id}: {e}")
            self.send_message(
                user_id,
                "Ошибка при поиске пользователей.",
                keyboard=self.keyboard
            )
            return False

    def get_top_photos(self, user_id: int) -> List[str]:
        """
        Получение топ-3 фото профиля по количеству лайков.

        :param user_id: ID пользователя ВК

        :returns List[str]: список, содержащий адреса трёх самых популярных
                            фото профиля пользователя ВКонтакте
        """

        try:
            photos_response = self.vk.photos.get(
                access_token=self.user_token,
                owner_id=user_id,
                album_id='profile',
                extended=1,
                count=10
            )

            # Сортируем фото по количеству лайков
            sorted_photos = sorted(
                photos_response['items'],
                key=lambda x: x.get('likes', {}).get('count', 0),
                reverse=True
            )

            # Берём URL топ-3 фото
            photo_urls = []
            for photo in sorted_photos[:3]:
                # Берём наибольшее доступное разрешение
                sizes = photo['sizes']
                largest_size = max(
                    sizes, key=lambda s: s['width'] * s['height']
                )
                photo_urls.append(largest_size['url'])

            return photo_urls
        except Exception as e:
            logger.error(
                f"Ошибка получения фото (get_top_photos) "
                f"для пользователя {user_id}: {e}"
            )
            return ['', '', '']

    def upload_photos_as_attachments(self, photo_url: str) -> str:
        """
        Загрузка фото в ВК и получение attachment

        :param photo_url: ссылка на загружаемое фото пользователя ВК

        :returns str: attachment в формате 'photo{owner_id}_{photo_id}'

        """
        try:
            # Получаем сервер для загрузки
            upload_server = self.vk.photos.getMessagesUploadServer()
            upload_url = upload_server['upload_url']

            # Скачиваем фото локально, если оно есть
            response = requests.get(photo_url, stream=True)
            temp_filename = f"temp_{hash(photo_url)}.jpg"

            with open(temp_filename, 'wb') as f:
                for chunk in response.iter_content(1024):
                    f.write(chunk)

            # Загружаем на сервер ВК
            with open(temp_filename, 'rb') as f:
                result = requests.post(upload_url, files={'photo': f}).json()

            # Сохраняем фото в хранилище ВК
            photo_data = self.vk.photos.saveMessagesPhoto(
                server=result['server'],
                photo=result['photo'],
                hash=result['hash']
            )[0]

            # Удаляем временный файл
            os.remove(temp_filename)

            return f"photo{photo_data['owner_id']}_{photo_data['id']}"

        except Exception as e:
            logger.error(
                f"Ошибка загрузки фото на сервер VK "
                f"(upload_photos_as_attachments): {e}"
            )
            return ""


    def send_message(
            self,
            user_id: int,
            message: str,
            attachment: str = "",
            keyboard: Optional[str] = None
    ) -> None:
        """
        Отправка сообщения пользователю

        :param user_id: ID получателя
        :param message: текст сообщения
        :param attachment: attachment в формате 'photo{owner_id}_{photo_id}'
        :param keyboard: JSON-описание клавиатуры
                         (если None — используется стандартная)
        """
        try:
            self.vk.messages.send(
                user_id=user_id,
                message=message,
                attachment=attachment,
                keyboard=keyboard or self.keyboard,
                random_id=0
            )
        except Exception as e:
            logger.error(
                f"Ошибка отправки сообщения пользователю "
                f"{user_id}: {e}"
            )

    def show_next_candidate(self, user_id: int) -> None:
        """
        Показ следующего кандидата из таблицы Candidates

        :param user_id: ID следующего кандидата из таблицы Candidates
        """
        candidate = self.db_manager.get_next_candidate(user_id)
        if candidate:
            # Проверяем, есть ли кандидат уже в FavoriteBlacklist
            if self.db_manager.is_candidate_in_favorite_blacklist(
                    user_id,
                    candidate.candidate_id
            ):

                self.send_message(
                    user_id,
                    f"Кандидат {candidate.first_name} {candidate.last_name} "
                    f"уже есть в Избранном/чёрном списке.",
                    keyboard=self.keyboard
                )

                # Удаляем из Candidates, так как он уже обработан
                session = self.db_manager.get_session()
                try:
                    session.delete(candidate)
                    session.commit()
                except Exception as e:
                    logger.error(
                        f"Ошибка удаления кандидата "
                        f"{candidate.candidate_id}: {e}"
                    )
                finally:
                    session.close()
                    self.show_next_candidate(user_id)
                return

            message = (
                f"{candidate.first_name} {candidate.last_name}\n"
                f"Профиль: {candidate.profile_url}"
            )

            photos = [candidate.photo_1, candidate.photo_2, candidate.photo_3]

            attachments = []
            for i in range(3):
                try:
                    if photos[i] != '':
                        attachment = self.upload_photos_as_attachments(
                            photos[i]
                        )
                        attachments.append(attachment)
                    else:
                        continue
                except Exception as e:
                    logger.error(
                        f"Ошибка загрузки фото (show_next_candidate): {e}"
                    )

            # Отправляем сообщение с фото
            self.vk.messages.send(
                user_id=user_id,
                message=message,
                attachment=','.join(attachments),
                random_id=0,
                keyboard=self.keyboard
            )

        else:
            msg = (
                f"Больше нет кандидатов для показа. Заполните «Анкету» "
                f"или используйте «Предложить друга»."
            )
            self.send_message(user_id, msg, keyboard=self.keyboard)


    def show_favorites(self, user_id: int) -> None:
        """
        Показать список избранных кандидатов
        :param user_id: ID текущего пользователя ВК
        """
        favorites = self.db_manager.get_favorites_for_user(user_id)

        if not favorites:
            self.send_message(
                user_id,
                "У вас пока нет избранных кандидатов.",
                keyboard=self.keyboard)
            return

        # Формируем сообщение со списком
        message = "Ваши избранные кандидаты:\n\n"
        for i, fav in enumerate(favorites, 1):
            message += (
                f"{i}. {fav['first_name']} {fav['last_name']} "
                f"(ID: {fav['candidate_id']})\n"
            )
        self.send_message(user_id, message, keyboard=self.keyboard)

    def handle_message(self, event) -> None:
        """Обработка входящих сообщений"""
        user_id = event.obj.message['from_id']
        text = event.obj.message['text'].strip()

        try:
            if text == 'Анкета':
                self.send_message(
                    user_id,
                    f"Введите город, возраст и пол через запятую "
                    f"(например: Москва, 25, женский)",
                    keyboard=self.keyboard
                )

            elif re.match(r'.+,\s*\d+,\s*.+', text):
                try:
                    parts = [part.strip() for part in text.split(',')]
                    if len(parts) != 3:
                        self.send_message(
                            user_id,
                            f"Ошибка: введите город, возраст и пол"
                            f" через запятую.",
                            keyboard=self.keyboard)
                        return
                    city, age_str, sex = parts
                    age = int(age_str)
                    sex = sex.lower()
                    if sex not in ['мужской', 'женский']:
                        self.send_message(
                            user_id,
                            "Пол должен быть 'мужской' или 'женский'.",
                            keyboard=self.keyboard)
                        return

                    if self.db_manager.save_user_profile(
                            user_id,
                            city,
                            age,
                            sex
                    ):
                        self.send_message(
                            user_id,
                            f"Анкета сохранена: {city}, {age}, {sex}",
                            keyboard=self.keyboard
                        )
                    else:
                        self.send_message(
                            user_id,
                            f"Ошибка сохранения анкеты. "
                            f"Попробуйте ещё раз.",
                            keyboard=self.keyboard
                        )
                except ValueError:
                    self.send_message(
                        user_id,
                        "Ошибка: возраст должен быть числом.",
                        keyboard=self.keyboard
                    )
                except Exception as e:
                    logger.error(
                        f"Ошибка обработки анкеты пользователя {user_id}: {e}"
                    )
                    self.send_message(
                        user_id,
                        "Произошла ошибка при сохранении анкеты.",
                        keyboard=self.keyboard
                    )

            elif text == 'Предложить друга':
                candidate = self.db_manager.get_next_candidate(user_id)
                if not candidate:
                    # Если кандидатов нет, запускаем поиск
                    if not self.search_vk_users(user_id):
                        return
                    # После поиска показываем первого кандидата
                    self.show_next_candidate(user_id)
                else:
                    # Показываем следующего кандидата
                    self.show_next_candidate(user_id)

            elif text == 'Сохранить':
                candidate = self.db_manager.get_next_candidate(user_id)
                if candidate:
                    if self.db_manager.move_to_favorite_blacklist(
                            candidate,
                            black_list=False
                    ):
                        self.send_message(
                            user_id,
                            f"Кандидат {candidate.candidate_id} "
                            f"сохранён в Избранное!",
                            keyboard=self.keyboard
                        )
                    self.show_next_candidate(user_id)
                else:
                    self.send_message(
                        user_id,
                        "Нет кандидата для сохранения.",
                        keyboard=self.keyboard
                    )

            elif text == 'Отклонить':
                candidate = self.db_manager.get_next_candidate(user_id)
                if candidate:
                    if self.db_manager.move_to_favorite_blacklist(
                            candidate,
                            black_list=True
                    ):
                        self.send_message(
                            user_id,
                            f"Кандидат {candidate.candidate_id} "
                            f"добавлен в Чёрный список!",
                            keyboard=self.keyboard
                        )
                    self.show_next_candidate(user_id)
                else:
                    self.send_message(
                        user_id,
                        "Нет кандидата для отклонения.",
                        keyboard=self.keyboard
                    )
            elif text == 'Помощь':
                help_text = (
                    "Команды бота:\n"
                    "«Анкета» — заполнить/обновить анкету\n"
                    "«Предложить друга» — получить кандидата\n"
                    "«Сохранить» — добавить кандидата в Избранное\n"
                    "«Отклонить» — добавить кандидата в чёрный список\n"
                    "«Избранное» — вывести список избранных кандидатов\n"
                    "«Помощь» — показать это сообщение"
                )
                self.send_message(user_id, help_text, keyboard=self.keyboard)

            elif text == 'Избранное':
                self.show_favorites(user_id)
            else:
                self.send_message(
                    user_id,
                    f"Неизвестная команда. Используйте кнопку "
                    f"«Помощь» для справки.",
                    keyboard=self.keyboard
                )
        except Exception as e:
            logger.error(
                f"Критическая ошибка обработки сообщения от пользователя "
                f"{user_id}: {e}"
            )
            self.send_message(
                user_id,
                "Произошла критическая ошибка. Попробуйте позже.",
                keyboard=self.keyboard)

    def run(self) -> None:
        """Запуск бота"""
        logger.info("Бот запущен")
        try:
            for event in self.longpoll.listen():
                if event.type == VkBotEventType.MESSAGE_NEW:
                    self.handle_message(event)
        except KeyboardInterrupt:
            logger.info("Бот остановлен пользователем")
        except Exception as e:
            logger.critical(f"Критическая ошибка: {e}")
