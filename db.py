
from sqlalchemy import create_engine, Column, Integer, String, Float, Date, Boolean, DateTime, Text, UniqueConstraint
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.sql import func

DB_PATH = "sqlite:///finance.db"

Base = declarative_base()

class Transaction(Base):
    __tablename__ = "transactions"
    id = Column(Integer, primary_key=True)
    date = Column(Date, index=True, nullable=False)
    description = Column(Text, nullable=False)
    merchant = Column(String(255), index=True)
    amount = Column(Float, nullable=False)  # positive for expense, positive income stored with is_income=True
    is_income = Column(Boolean, default=False)
    category = Column(String(64), index=True, default="Uncategorized")
    source = Column(String(64), default="manual")  # csv/pdf/ocr/manual
    sha = Column(String(64), unique=True, index=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    user_feedback = Column(Boolean, default=False)

    __table_args__ = (
        UniqueConstraint('sha', name='uix_sha'),
    )

class Rule(Base):
    __tablename__ = "rules"
    id = Column(Integer, primary_key=True)
    pattern = Column(String(255), index=True)  # substring/regex to match merchant/description
    category = Column(String(64), index=True)

class Category(Base):
    __tablename__ = "categories"
    id = Column(Integer, primary_key=True)
    name = Column(String(64), unique=True, index=True)
    monthly_budget = Column(Float, default=0.0)

class Income(Base):
    __tablename__ = "income"
    id = Column(Integer, primary_key=True)
    amount = Column(Float, nullable=False)
    pay_frequency = Column(String(32), default="biweekly")  # weekly/biweekly/semimonthly/monthly
    next_pay_date = Column(Date, nullable=True)

engine = create_engine(DB_PATH, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine)

def init_db():
    Base.metadata.create_all(engine)
    return SessionLocal()
