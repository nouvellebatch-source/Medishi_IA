from pathlib import Path
import argparse

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from pydantic import ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError


def migration_config() -> Config:
    config = Config()
    path = Path(__file__).resolve().parent / 'migrations'
    config.set_main_option('script_location', path.as_posix())
    return config


def check_database(config: Config) -> bool:
    try:
        from backend.database import engine

        with engine.connect() as connection:
            connection.execute(text('SELECT 1'))
            current = set(MigrationContext.configure(connection).get_current_heads())
    except ValidationError:
        print('Configuración inválida. Revise las variables de entorno de Medishi.')
        return False
    except (SQLAlchemyError, ValueError):
        print('No se pudo consultar la base. Revise host, puerto, contraseña y certificado CA.')
        return False

    expected = set(ScriptDirectory.from_config(config).get_heads())
    if current != expected:
        print('Conexión correcta. El esquema requiere revisión o migraciones.')
        return False
    print('Conexión correcta. El esquema de Medishi está actualizado.')
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description='Aplica las migraciones del MVP')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--sql', action='store_true', help='imprime el SQL para una base vacía sin conectarse')
    mode.add_argument('--check', action='store_true', help='comprueba conexión y revisión sin escribir en la base')
    args = parser.parse_args()
    config = migration_config()
    if args.check:
        raise SystemExit(0 if check_database(config) else 1)
    command.upgrade(config, 'head', sql=args.sql)
    if not args.sql:
        print('Migraciones del MVP aplicadas.')


if __name__ == '__main__':
    main()
