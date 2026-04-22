from sqlalchemy import Column, Integer, String, Boolean, DateTime
from sqlalchemy.orm import declarative_base
from datetime import datetime

Base = declarative_base()


class UserProfile(Base):
    __tablename__ = "user_profile"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, unique=True, nullable=False)
    city = Column(String(100), nullable=False)
    age = Column(Integer, nullable=False)
    sex = Column(String(20), nullable=False)  # 'мужской' или 'женский'
    created_at = Column(DateTime,
                        default=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    updated_at = Column(DateTime,
                        default=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        onupdate=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


class Candidate(Base):
    __tablename__ = "candidates"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False)
    candidate_id = Column(Integer, nullable=False)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    profile_url = Column(String(200), nullable=False)
    photo_1 = Column(String(500))
    photo_2 = Column(String(500))
    photo_3 = Column(String(500))
    created_at = Column(DateTime,
                        default=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


class FavoriteBlacklist(Base):
    __tablename__ = "favorite_blacklist"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False)
    candidate_id = Column(Integer, nullable=False)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=False)
    profile_url = Column(String(200), nullable=False)
    photo_1 = Column(String(500))
    photo_2 = Column(String(500))
    photo_3 = Column(String(500))
    black_list = Column(Boolean, default=False)
    added_at = Column(DateTime,
                      default=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


class BotLogger(Base):
    __tablename__ = "bot_logger"

    id = Column(Integer, primary_key=True)
    date = Column(DateTime,
                  default=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    user_id = Column(Integer, nullable=False)
    event = Column(String(500), nullable=False)
    status = Column(String(500), nullable=False)
