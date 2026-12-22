from langchain_ollama import ChatOllama

from app.core.config import get_settings

settings = get_settings()


llm = ChatOllama(
    model=settings.model_name,
    base_url=settings.ollama_base_url,
    temperature=settings.ollama_temperature,
    num_predict=settings.max_tokens,
)
