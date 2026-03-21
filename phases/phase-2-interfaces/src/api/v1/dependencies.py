import re

from fastapi import HTTPException, Header


def validate_acid(x_account_id: str = Header(..., alias="X-Account-Id")) -> str:
    if not re.match(r"^[a-zA-Z0-9]{1,64}$", x_account_id):
        raise HTTPException(
            status_code=422,
            detail="acid must be alphanumeric and between 1 and 64 characters",
        )
    return x_account_id
