from sqlalchemy import Integer
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.db.base import Base


def test_base_is_declarative_base() -> None:
    assert issubclass(Base, DeclarativeBase)
    assert Base.metadata is not None


def test_models_register_tables_in_base_metadata() -> None:
    class MetadataProbe(Base):
        __tablename__ = "metadata_probe"

        id: Mapped[int] = mapped_column(Integer, primary_key=True)

    try:
        assert "metadata_probe" in Base.metadata.tables
        assert Base.metadata.tables["metadata_probe"] is MetadataProbe.__table__
    finally:
        Base.metadata.remove(MetadataProbe.__table__)
