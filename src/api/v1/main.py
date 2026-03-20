from fastapi import FastAPI

from src.api.v1.router import first_message, first_message_generate, first_message_state

app = FastAPI(title="First Message Generation API", version="0.1.0")

app.include_router(first_message.router, prefix="/api/v1/first-message", tags=["first-message"])
app.include_router(first_message_generate.router, prefix="/api/v1/first-message", tags=["first-message-generate"])
app.include_router(first_message_state.router, prefix="/api/v1/first-message", tags=["first-message-state"])
