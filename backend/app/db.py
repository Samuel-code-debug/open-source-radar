from pathlib import Path
from datetime import datetime, timezone
from sqlalchemy import create_engine, event, Integer, String, JSON, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

ROOT = Path(__file__).resolve().parents[2]
class Settings(BaseSettings):
    github_token: str = ''
    radar_interval_hours: int = Field(24,ge=1,le=720)
    radar_batch_size: int = Field(10,ge=1,le=100)
    model_config = SettingsConfigDict(env_file=ROOT / '.env', extra='ignore')

settings = Settings()
(ROOT / 'data').mkdir(exist_ok=True)
engine = create_engine('sqlite:///' + (ROOT / 'data/radar.db').as_posix(), connect_args={'check_same_thread': False, 'timeout': 30})
@event.listens_for(engine, 'connect')
def configure(conn, _):
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA foreign_keys=ON')

Session = sessionmaker(engine, expire_on_commit=False)
def now(): return datetime.now(timezone.utc).isoformat()
class Base(DeclarativeBase): pass
class Repository(Base):
    __tablename__ = 'repositories'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name: Mapped[str] = mapped_column(String, index=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    readme: Mapped[str] = mapped_column(Text, default='')
    category: Mapped[str] = mapped_column(String, default='开发者工具', index=True)
    manual_category: Mapped[bool] = mapped_column(default=False)
    favorite: Mapped[bool] = mapped_column(default=False)
    notes: Mapped[str] = mapped_column(Text, default='')
    research_status: Mapped[str] = mapped_column(default='待研究')
    collected_at: Mapped[str] = mapped_column(default=now)
class Snapshot(Base):
    __tablename__ = 'snapshots'
    __table_args__ = (UniqueConstraint('repo_id', 'day'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    repo_id: Mapped[int] = mapped_column(index=True)
    day: Mapped[str]
    data: Mapped[dict] = mapped_column(JSON)
class Job(Base):
    __tablename__ = 'jobs'
    id: Mapped[int] = mapped_column(primary_key=True)
    query: Mapped[str]
    state: Mapped[str] = mapped_column(default='queued')
    created_at: Mapped[str] = mapped_column(default=now)
    finished_at: Mapped[str | None]
    progress: Mapped[int] = mapped_column(default=0)
    logs: Mapped[list] = mapped_column(JSON, default=list)
class Cache(Base):
    __tablename__ = 'api_cache'
    key: Mapped[str] = mapped_column(primary_key=True)
    etag: Mapped[str]
    body: Mapped[dict | list] = mapped_column(JSON)
class Config(Base):
    __tablename__ = 'config'
    key: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[dict] = mapped_column(JSON)
class ScoreResult(Base):
    __tablename__ = 'score_results'
    id: Mapped[int] = mapped_column(primary_key=True)
    repo_id: Mapped[int] = mapped_column(index=True)
    calculated_at: Mapped[str] = mapped_column(default=now)
    result: Mapped[dict] = mapped_column(JSON)

def init(): Base.metadata.create_all(engine)
