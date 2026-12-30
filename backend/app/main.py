from fastapi import FastAPI

app = FastAPI(title="Ferrejeff POS + inspección con YOLO", version="0.1.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"estado": "ok"}
