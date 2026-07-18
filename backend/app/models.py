from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime
from .database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    reports = relationship("NoveltyReport", back_populates="owner", cascade="all, delete-orphan")


class Patent(Base):
    __tablename__ = "patents"

    id = Column(Integer, primary_key=True, index=True)
    patent_id = Column(String(50), unique=True, index=True, nullable=False)  # e.g., US1048572A1
    title = Column(String(255), nullable=False)
    abstract = Column(Text, nullable=False)
    claims = Column(Text, nullable=True)
    description = Column(Text, nullable=True)
    classification = Column(String(100), nullable=True)  # IPC/CPC
    publication_date = Column(String(50), nullable=True)
    inventors = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class NoveltyReport(Base):
    __tablename__ = "novelty_reports"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    invention_title = Column(String(255), nullable=False)
    invention_description = Column(Text, nullable=False)
    novelty_score = Column(Integer, nullable=False)
    detailed_report = Column(Text, nullable=False)  # JSON string containing matching patents, analysis, etc.
    created_at = Column(DateTime, default=datetime.utcnow)

    owner = relationship("User", back_populates="reports")
