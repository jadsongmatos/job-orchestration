#!/usr/bin/env python3
"""
Script to initialize the database tables for the job orchestration system.
"""

import os
from sqlalchemy import create_engine
from src.db.models import Base

def init_db():
    # Create database URL - get from environment or use defaults
    db_user = os.getenv("POSTGRES_USER", "temporal")
    db_pwd = os.getenv("POSTGRES_PWD", "temporal")
    db_host = os.getenv("POSTGRES_HOST", "localhost")
    db_port = os.getenv("DB_PORT", "5432")
    db_name = os.getenv("POSTGRES_DB", "temporal")
    
    database_url = f"postgresql://{db_user}:{db_pwd}@{db_host}:{db_port}/{db_name}"
    
    # Create engine
    engine = create_engine(database_url)
    
    # Create all tables
    print("Creating database tables...")
    Base.metadata.create_all(engine)
    print("Database tables created successfully!")

if __name__ == "__main__":
    init_db()