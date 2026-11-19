from fastapi import FastAPI
import os

app = FastAPI()

@app.get("/")
@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/v1/completions")
def completions(payload: dict):
    return {
        "id": "cmpl-sovereign",
        "object": "text_completion",
        "choices": [{"text": "Success", "index": 0}]
    }
