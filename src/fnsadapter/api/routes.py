from fastapi import APIRouter, HTTPException, Response, status

from fnsadapter.api.schemas import (
    INN,
    BindUserRequest,
    UserHistoryResponse,
    UserResponse,
)
from fnsadapter.domain.exceptions import UserAlreadyBoundError, UserNotFoundError
from fnsadapter.engine import dispatcher

router = APIRouter(prefix="/api/users", tags=["users"])


@router.post(
    "/bind",
    summary="Запустить привязку самозанятого к партнёру",
    description=(
        "Создаёт заявку на привязку, сохраняет разрешения "
        "и ставит отправку запроса в очередь; SOAP-вызов "
        "выполняется фоновым обработчиком"
    ),
    status_code=status.HTTP_202_ACCEPTED,
    responses={
        409: {"description": "Пользователь уже зарегистрирован"},
        422: {"description": "Некорректные параметры запроса"},
    },
)
async def bind_user(req: BindUserRequest) -> Response:
    try:
        await dispatcher.bind_user(
            full_name=req.full_name,
            inn=req.inn,
            phone=req.phone,
            permissions=req.permissions,
        )
    except UserAlreadyBoundError:
        raise HTTPException(status_code=409, detail="User is already registered") from None
    return Response(status_code=202, headers={"Location": f"/api/users/{req.inn}"})


@router.get(
    "/{inn}",
    summary="Возвращает текущий статус привязки самозанятого по ИНН",
    description=(
        "Возвращает текущий статус привязки, "
        "данные пользователя и подтверждённые "
        "разрешения по ИНН"
    ),
    response_model=UserResponse,
    responses={
        404: {"description": "Пользователь не найден"},
        422: {"description": "Некорректный ИНН"},
    },
)
async def get_user(inn: INN) -> UserResponse:
    try:
        user = await dispatcher.get_user(inn)
    except UserNotFoundError:
        raise HTTPException(status_code=404, detail=f"User not found: {inn}") from None
    return UserResponse.model_validate(user)


@router.get(
    "/history/{inn}",
    summary="Получить историю SOAP-обмена",
    description="Возвращает историю SOAP-лога по ИНН пользователя",
    response_model=UserHistoryResponse,
    responses={
        404: {"description": "Пользователь не найден"},
        422: {"description": "Некорректный ИНН"},
    },
)
async def get_history(inn: INN) -> UserHistoryResponse:
    try:
        history = await dispatcher.get_history(inn)
    except UserNotFoundError:
        raise HTTPException(status_code=404, detail=f"User not found: {inn}") from None
    return UserHistoryResponse.model_validate(history)
