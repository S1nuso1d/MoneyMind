from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_telegram_user
from app.db.session import get_db_session
from app.models import Category, Transaction, User
from app.schemas.category import CategoryCreate, CategoryRead, CategoryUpdate

router = APIRouter(prefix="/categories", tags=["categories"])

CurrentUser = Annotated[User, Depends(get_current_telegram_user)]
DatabaseSession = Annotated[AsyncSession, Depends(get_db_session)]


@router.get("", response_model=list[CategoryRead], summary="List the current user's categories")
async def list_categories(
    user: CurrentUser,
    session: DatabaseSession,
    kind: Literal["income", "expense"] | None = None,
) -> list[Category]:
    statement = select(Category).where(Category.user_id == user.id)
    if kind is not None:
        statement = statement.where(Category.kind == kind)
    statement = statement.order_by(Category.kind, Category.name, Category.id)
    result = await session.scalars(statement)
    return list(result.all())


@router.post(
    "",
    response_model=CategoryRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a category for the current user",
)
async def create_category(
    payload: CategoryCreate,
    user: CurrentUser,
    session: DatabaseSession,
) -> Category:
    duplicate = await session.scalar(
        select(Category.id).where(
            Category.user_id == user.id,
            Category.kind == payload.kind,
            Category.name == payload.name,
        )
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A category with this name and type already exists.",
        )

    category = Category(
        user_id=user.id,
        kind=payload.kind,
        name=payload.name,
        color=payload.color,
        icon=payload.icon,
    )
    session.add(category)
    await session.commit()
    await session.refresh(category)
    return category


async def get_owned_category(
    category_id: UUID,
    user: User,
    session: AsyncSession,
) -> Category:
    category = await session.scalar(
        select(Category).where(
            Category.id == category_id,
            Category.user_id == user.id,
        )
    )
    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found.",
        )
    return category


@router.patch(
    "/{category_id}",
    response_model=CategoryRead,
    summary="Update one of the current user's categories",
)
async def update_category(
    category_id: UUID,
    payload: CategoryUpdate,
    user: CurrentUser,
    session: DatabaseSession,
) -> Category:
    category = await get_owned_category(category_id, user, session)
    changes = payload.model_dump(exclude_unset=True)

    if "name" in changes:
        duplicate = await session.scalar(
            select(Category.id).where(
                Category.user_id == user.id,
                Category.kind == category.kind,
                Category.name == changes["name"],
                Category.id != category.id,
            )
        )
        if duplicate is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A category with this name and type already exists.",
            )

    for field, value in changes.items():
        setattr(category, field, value)

    await session.commit()
    await session.refresh(category)
    return category


@router.delete(
    "/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete one of the current user's categories",
)
async def delete_category(
    category_id: UUID,
    user: CurrentUser,
    session: DatabaseSession,
) -> Response:
    category = await get_owned_category(category_id, user, session)
    linked_transaction_id = await session.scalar(
        select(Transaction.id)
        .where(Transaction.category_id == category.id)
        .limit(1)
    )
    if linked_transaction_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This category is used by transactions and cannot be deleted.",
        )
    await session.delete(category)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
