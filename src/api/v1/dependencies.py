import re

from fastapi import HTTPException, Query


def validate_acid(acid: str = Query(..., description="Account ID")) -> str:
    if not re.match(r"^[a-zA-Z0-9]{1,64}$", acid):
        raise HTTPException(
            status_code=422,
            detail="acid must be alphanumeric and between 1 and 64 characters",
        )
    return acid
