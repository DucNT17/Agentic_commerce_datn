import os
from pathlib import Path
from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI

# Load .env from app directory
env_path = Path(__file__).parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

class AppSettings(BaseSettings):
    """Application-wide settings"""
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    # App Info
    app_name: str = Field(default="E-Commerce Agentic AI", description="Application name")
    app_version: str = Field(default="1.0.0", description="Application version")
    app_env: str = Field(default="development", description="Environment (development/production)")
    debug: bool = Field(default=True, description="Debug mode")
    
    # CORS Settings - for ChatSDK frontend
    cors_origins: List[str] = Field(
        default=["http://localhost:3000", "http://127.0.0.1:3000"],
        description="Allowed CORS origins"
    )
    cors_allow_credentials: bool = True
    cors_allow_methods: List[str] = ["*"]
    cors_allow_headers: List[str] = ["*"]
    
    # JWT Settings
    jwt_secret_key: str = Field(
        default="your-super-secret-key-change-in-production",
        description="Secret key for JWT"
    )
    jwt_algorithm: str = "HS256"
    jwt_expire_hours: int = 24


class LLMConfig(BaseSettings):
    """Cấu hình cho LLM - Google Gemini"""
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    # Google Gemini Configuration
    google_api_key: str = Field(
        default="",
        description="Google API Key for Gemini"
    )
    gemini_model: str = Field(
        default="gemini-2.5-flash",
        description="Gemini model name"
    )
    gemini_temperature: float = Field(
        default=0.3,
        description="Temperature for LLM responses"
    )
    gemini_max_tokens: int | None = Field(
        default=None,
        description="Maximum tokens for LLM responses"
    )


# Initialize settings
settings = AppSettings()
llm_settings = LLMConfig()

# Create LLM instance - Google Gemini
api_key = llm_settings.google_api_key or os.getenv("GOOGLE_API_KEY") or ""

llm = ChatGoogleGenerativeAI(
    model=llm_settings.gemini_model,
    temperature=llm_settings.gemini_temperature,
    max_output_tokens=llm_settings.gemini_max_tokens,
    google_api_key=api_key,
)