import logging
from typing import Optional, List, Dict
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy import create_engine
from models import Base, UserProfile, Candidate, FavoriteBlacklist, BotLogger
from datetime import datetime
from sqlalchemy.sql import text  # Правильный импорт text()


logger = logging.getLogger(__name__)


class DatabaseManager:
    """ Класс для работы с базой данных PostgreSQL"""

    def __init__(self, database_url: str):
        self.engine = create_engine(database_url)
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)

    def get_session(self) -> Session:
        return self.Session()

    def log_event(self, user_id: int, event: str, status: str) -> None:
        """
        Логирование событий в таблицу BotLogger
        :parameter user_id: идентификатор текущего пользователя ВКонтакте
        :parameter event: описание события
        :parameter status: статус события (успешно или с ошибкой)
        """
        session = self.get_session()
        try:
            log_record = BotLogger(
                user_id=user_id,
                event=event,
                status=status
            )
            session.add(log_record)
            session.commit()
            logger.info(f"Событие записано в историю: {event} — {status}")
        except Exception as e:
            session.rollback()
            logger.error(f"Ошибка записи в историю событий: {e}")
        finally:
            session.close()

    def save_user_profile(
            self,
            user_id: int,
            city: str,
            age: int,
            sex: str
    ) -> bool:
        """
        Сохранение/обновление анкеты пользователя

        :parameter user_id: ID текущего пользователя ВК, заполняющего Анкету
        :parameter city: название города пользователя
        :parameter age: возраст пользователя
        :parameter sex: пол пользователя

        """
        session = self.get_session()
        try:
            existing = (
                session.query(UserProfile)
                .filter(UserProfile.user_id == user_id).first()
            )
            if existing:
                existing.city = city
                existing.age = age
                existing.sex = sex
                existing.updated_at = (
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                )
            else:
                profile = (
                    UserProfile(user_id=user_id, city=city, age=age, sex=sex)
                )
                session.add(profile)
            session.commit()
            msg = f"Сохранение Анкеты: {city}, {age}, {sex}"
            self.log_event(user_id, msg, "успешно")
            return True
        except Exception as e:
            session.rollback()
            msg = f"Ошибка сохранения анкеты пользователя {user_id}: {e}"
            logger.error(msg)
            return False
        finally:
            session.close()

    def get_user_profile(self, user_id: int) -> Optional[UserProfile]:
        """
        Получение анкеты пользователя

        :parameter user_id: ID текущего пользователя ВК

        :return: Optional[UserProfile] словарь в формате класса UserProfile,
                 None - если запись с таким user_id не найдена

        """
        session = self.get_session()
        try:
            profile = (
                session.query(UserProfile)
                .filter(UserProfile.user_id == user_id).first()
            )
            return profile
        except Exception as e:
            session.rollback()
            msg = f"Ошибка получения анкеты пользователя {user_id}: {e}"
            logger.error(msg)
            return None
        finally:
            session.close()

    def add_candidates(
            self,
            user_id: int,
            candidates_data: List[Dict]
    ) -> bool:
        """
        Добавление кандидатов в таблицу Candidates

        :parameter user_id: ID текущего пользователя ВК
        :parameter candidates_data: словарь с данными кандидата
        в формате класса Candidates

        """
        session = self.get_session()
        try:
            for candidate_data in candidates_data:
                candidate = Candidate(
                    user_id=user_id,
                    candidate_id=candidate_data['candidate_id'],
                    first_name=candidate_data['first_name'],
                    last_name=candidate_data['last_name'],
                    profile_url=candidate_data['profile_url'],
                    photo_1=candidate_data.get('photo_1', ''),
                    photo_2=candidate_data.get('photo_2', ''),
                    photo_3=candidate_data.get('photo_3', '')
                )
                session.add(candidate)
            session.commit()
            msg = "Данные кандидатов добавлены в таблицу candidates"
            self.log_event(user_id, msg, "успешно")
            return True
        except Exception as e:
            session.rollback()
            msg = "Поиск кандидатов"
            self.log_event(user_id, msg, f"Ошибка: {e}")
            logger.error(
                f"Ошибка добавления кандидатов для пользователя {user_id}: "
                f"{e}"
            )
            return False
        finally:
            session.close()

    def get_next_candidate(self, user_id: int) -> Optional[Candidate]:
        """
        Получение следующего кандидата для пользователя

        :parameter user_id: ID текущего пользователя ВК

        :return: Optional[Candidate] словарь с данными в формате
                класса Candidate,
                 None - если следующий кандидат для user_id отсутствует
        """
        session = self.get_session()
        try:
            candidate = (
                session.query(Candidate)
                .filter(Candidate.user_id == user_id)
                .order_by(Candidate.id).first()
            )
            return candidate
        except Exception as e:
            session.rollback()
            logger.error(
                f"Ошибка получения следующего кандидата для пользователя"
                f" {user_id}: {e}"
            )
            return None
        finally:
            session.close()

    def is_candidate_in_favorite_blacklist(
            self,
            user_id: int,
            candidate_id: int
    ) -> bool:
        """
        Проверка, есть ли кандидат в FavoriteBlacklist

        :parameter user_id: ID текущего пользователя ВК
        :parameter candidate_id: ID кандидата
        """
        session = self.get_session()
        try:
            exists = (session.query(FavoriteBlacklist).filter(
                FavoriteBlacklist.user_id == user_id,
                FavoriteBlacklist.candidate_id == candidate_id
            ).first() is not None)
            return exists
        except Exception as e:
            logger.error(
                f"Ошибка проверки кандидата {candidate_id}"
                f" в FavoriteBlacklist: {e}"
            )
            return False
        finally:
            session.close()

    def move_to_favorite_blacklist(
            self,
            candidate: Candidate,
            black_list: bool
    ) -> bool:
        """
        Перемещение кандидата в FavoriteBlacklist и удаление из Candidates
        :parameter candidate: словарь с данными кандидата в формате
                              таблицы Candidate
        :parameter black_list: False - кандидат помещается в Избранное,
                               True - кандидат помещается в чёрный список
        """
        session = self.get_session()
        try:
            favorite_blacklist_record = FavoriteBlacklist(
                user_id=candidate.user_id,
                candidate_id=candidate.candidate_id,
                first_name=candidate.first_name,
                last_name=candidate.last_name,
                profile_url=candidate.profile_url,
                photo_1=candidate.photo_1,
                photo_2=candidate.photo_2,
                photo_3=candidate.photo_3,
                black_list=black_list
            )
            session.add(favorite_blacklist_record)
            # Удаляем из Candidates

            session.delete(candidate)
            session.commit()
            msg1 = "добавлен в Избранное"
            msg2 = "добавлен в чёрный список"
            event = (
                f"Кандидат {candidate.candidate_id} "
                f"{msg1 if not black_list else msg2}"
            )
            self.log_event(candidate.user_id, event, "успешно")
            return True
        except Exception as e:
            session.rollback()
            msg1 = "в Избранное"
            msg2 = "в чёрный список"
            event = (
                f"Добавление кандидата {candidate.candidate_id} "
                f"{ msg1 if not black_list else msg2}"
            )
            self.log_event(candidate.user_id, event, f"Oшибка: {e}")
            logger.error(
                f"Ошибка перемещения кандидата {candidate.candidate_id} "
                f"в FavoriteBlacklist: {e}"
            )
            return False
        finally:
            session.close()

    def get_favorites_for_user(self, user_id: int) -> list:
        """
        Получение списка избранных кандидатов для пользователя

        :param user_id: ID пользователя, для которого выбираем избранных
        :return: список избранных кандидатов с именем, фамилией и ID
        """
        session = self.Session()
        try:
            query = text("""
                SELECT
                    candidate_id,
                    first_name,
                    last_name
                FROM favorite_blacklist
                WHERE user_id = :user_id
                  AND black_list = FALSE
                ORDER BY id DESC
            """)

            result = session.execute(query, {"user_id": user_id})
            favorites = []
            for row in result:
                favorites.append({
                    'candidate_id': row.candidate_id,
                    'first_name': row.first_name,
                    'last_name': row.last_name
                })
            event = (
                f"Создание списка избранных кандидатов "
                f"для пользователя {user_id}"
            )
            self.log_event(user_id, event, "успешно")
            return favorites
        except Exception as e:
            logger.error(
                f"Ошибка получения избранных для пользователя "
                f"{user_id}: {e}"
            )
            return []
        finally:
            session.close()