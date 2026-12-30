from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://ferrejeff:ferrejeff@localhost:5432/ferrejeff"
    # Valor provisional: el anteproyecto lo trata como hiperparámetro a optimizar.
    # En producción vive en la tabla `configuracion`.
    umbral_confianza: float = 0.5
    # Carpeta donde se guardan las imágenes de las inspecciones (auditoría y dataset).
    almacen_imagenes: str = "almacen_imagenes"

    # Qué servicio de inferencia usar. Hoy solo existe "mock" (no detecta nada).
    inferencia: str = "mock"

    # Sin valor por defecto a propósito: un secreto por defecto acaba en producción.
    secret_key: str
    token_minutos: int = 480  # una jornada

    @field_validator("secret_key")
    @classmethod
    def _secreto_largo(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("SECRET_KEY debe tener al menos 32 caracteres")
        return v


settings = Settings()
