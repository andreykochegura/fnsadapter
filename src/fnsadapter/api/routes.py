from fastapi import APIRouter, HTTPException, Response, status

from fnsadapter.api.schemas import BindUserRequest, UserResponse
from fnsadapter.domain.exceptions import UserAlreadyBoundError, UserNotFoundError
from fnsadapter.engine import dispatcher

router = APIRouter(prefix="/api/users", tags=["users"])


@router.post("/bind", status_code=status.HTTP_202_ACCEPTED, responses={409: {"description": "User already exists"}})
async def bind_user(req: BindUserRequest) -> Response:
    try:
        await dispatcher.bind_user(full_name=req.full_name, inn=req.inn, phone=req.phone, permissions=req.permissions)
    except UserAlreadyBoundError:
        raise HTTPException(status_code=409, detail="User is already registered") from None
    return Response(status_code=202, headers={"Location": f"/api/users/{req.inn}"})


@router.get("/{inn}", response_model=UserResponse, responses={404: {"description": "User not found"}})
async def get_user(inn: str) -> UserResponse:
    if len(inn) != 12 or not inn.isascii() or not inn.isdigit():
        raise HTTPException(status_code=422, detail="INN must contain 12 digits")
    try:
        user = await dispatcher.get_user(inn)
    except UserNotFoundError:
        raise HTTPException(status_code=404, detail="User not found") from None
    return UserResponse.model_validate(user)
