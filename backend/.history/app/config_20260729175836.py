# app/config.py
import os
from datetime import timedelta
from dotenv import load_dotenv

# Load environmental configurations from a root .env file
load_dotenv()

class Config:
    """Base application security and driver parameters."""
    SECRET_KEY = os.getenv('SECRET_KEY', 'replace-this-with-a-secure-random-string-in-production')
    
    # Database configuration 
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_DATABASE_URI = os.getenv('DATABASE_URL', 'postgresql://postgres:postgres@localhost:5432/linkup_db')
    
    # Token lifespan rules
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=2)

class DevelopmentConfig(Config):
    DEBUG = True

class ProductionConfig(Config):
    DEBUG = False
    # In production, we force strict SSL policies
    SESSION_COOKIE_SECURE = True
    REMEMBER_COOKIE_SECURE = True

# Map mapping environment tags to classes
config_by_name = {
    'development': DevelopmentConfig,
    'production': ProductionConfig
}