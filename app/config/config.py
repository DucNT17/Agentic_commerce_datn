import os
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

load_dotenv()


class LLMConfig(BaseSettings):
    """Cấu hình cho LLM"""
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"  # Bỏ qua các biến môi trường không được định nghĩa trong class
    )
    
    # OpenAI Configuration
    openai_api_key: str = Field(
        default="",
        description="OpenAI API Key (đọc từ biến môi trường OPENAI_API_KEY trong .env)"
    )
    openai_model: str = Field(
        default="gpt-4o-mini",
        description="OpenAI model name (e.g., gpt-4o-mini, gpt-4o, gpt-3.5-turbo)"
    )
    openai_temperature: float = Field(
        default=0.3,
        description="Temperature for LLM responses (0.0 = deterministic)"
    )
    openai_max_tokens: int | None = Field(
        default=None,
        description="Maximum tokens for LLM responses"
    )


# Khởi tạo cấu hình LLM
llm_settings = LLMConfig()

# Tạo instance LLM 
api_key = llm_settings.openai_api_key or os.getenv("OPENAI_API_KEY") or ""

llm = ChatOpenAI(
    model=llm_settings.openai_model,
    temperature=llm_settings.openai_temperature,
    max_tokens=llm_settings.openai_max_tokens,
    api_key=api_key,
)