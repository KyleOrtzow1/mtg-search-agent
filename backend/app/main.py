from fastapi import FastAPI

app = FastAPI(title="MTG Search Agent")


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}
