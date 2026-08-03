import os
import sys
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Setup database session
DATABASE_URL = "postgresql://app_user:AppUser%40%402026@35.196.169.166:5432/postgres"
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)
db = SessionLocal()

# Set session info WITH A TRANSACTION (which triggers after_begin)
db.info["bypass_rls"] = True

# Import models
sys.path.append(os.path.abspath("."))
from app.models import Cliente

# We start a transaction! This will fire set_tenant_on_begin
with db.begin():
    res_cli = db.query(Cliente).first()
    print(f"Primeiro cliente: {res_cli}")
