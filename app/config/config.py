"""
Application Settings - Config for FastAPI and ChatSDK Integration
"""
import os
from typing import List
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

load_dotenv()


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
    """Cấu hình cho LLM"""
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    # OpenAI Configuration
    openai_api_key: str = Field(
        default="",
        description="OpenAI API Key"
    )
    openai_model: str = Field(
        default="gpt-4o-mini",
        description="OpenAI model name"
    )
    openai_temperature: float = Field(
        default=0.3,
        description="Temperature for LLM responses"
    )
    openai_max_tokens: int | None = Field(
        default=None,
        description="Maximum tokens for LLM responses"
    )


# Initialize settings
settings = AppSettings()
llm_settings = LLMConfig()

# Create LLM instance
api_key = llm_settings.openai_api_key or os.getenv("OPENAI_API_KEY") or ""

llm = ChatOpenAI(
    model=llm_settings.openai_model,
    temperature=llm_settings.openai_temperature,
    max_tokens=llm_settings.openai_max_tokens,
    api_key=api_key,
)