from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from app.core.config import get_settings
from app.db.models import Base
from app.modules.admin import models as admin_models  # noqa: F401
from app.modules.analytics import models as analytics_models  # noqa: F401
from app.modules.finops import models as finops_models  # noqa: F401
from app.modules.listening import models as listening_models  # noqa: F401
from app.modules.practice import models as practice_models  # noqa: F401
from app.modules.practice import shared_review_models  # noqa: F401
from app.modules.practice.ai_gateway import budget  # noqa: F401
from app.modules.practice.ai_gateway import models as gateway_models  # noqa: F401
from app.modules.reading import models as reading_models  # noqa: F401
from app.modules.vocabulary_v1 import models as vocabulary_v1_models  # noqa: F401
from app.modules.writing import models as writing_models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)
config.set_main_option("sqlalchemy.url", get_settings().database_url)
target_metadata = [Base.metadata, shared_review_models.SharedReviewBase.metadata]


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
