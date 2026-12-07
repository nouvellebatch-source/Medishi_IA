from alembic import context
from sqlalchemy.engine import make_url

from backend.config import settings
from backend.database import engine
from backend.models import Base
from backend.features.orientacion.infrastructure import models as orientation_models  # noqa: F401


if context.is_offline_mode():
    context.configure(dialect_name=make_url(settings().database_url).get_backend_name(),
                      target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
