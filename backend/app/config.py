"""Configuration management for ApexAI Dev backend."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False

    # AI Models
    gemini_api_key: str = ""
    gemini_model: str = "gemini-1.5-pro"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "deepseek-coder-v2"
    ollama_vision_model: str = "llava"

    # Neo4j (Graph Database)
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "apexai-dev"

    # ChromaDB (Vector Store)
    chroma_host: str = "localhost"
    chroma_port: int = 8100
    chroma_collection: str = "apexai_code"

    # Redis (Session Store)
    redis_url: str = "redis://localhost:6379/0"

    # Docker Sandbox
    docker_image: str = "apexai-sandbox:latest"
    docker_timeout: int = 120
    sandbox_workspace: str = "/workspace"

    # Project
    project_root: str = ""
    project_name: str = "ApexOS"
    dotnet_version: str = "8.0"

    model_config = {"env_prefix": "APEXAI_", "env_file": ".env"}


settings = Settings()
