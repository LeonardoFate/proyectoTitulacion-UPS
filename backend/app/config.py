from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://ferrejeff:ferrejeff@localhost:5432/ferrejeff"
    # Valor provisional: el anteproyecto lo trata como hiperparámetro a optimizar.
    # En producción vive en la tabla `configuracion`.
    umbral_confianza: float = 0.5
    # Carpeta donde se guardan las imágenes de las inspecciones (auditoría y dataset).
    almacen_imagenes: str = "almacen_imagenes"


settings = Settings()
