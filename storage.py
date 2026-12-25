"""Copy a portable demo into empty BIT tables. Never drop or overwrite existing data."""

from pathlib import Path
import click
from sqlalchemy import create_engine, select, inspect, text, URL
from models import db, User, Term, Course, Mark


def copy_demo(source, target):
    with source.connect() as src, target.begin() as dst:
        tables = [Term.__table__, User.__table__, Course.__table__, Mark.__table__]
        for table in db.metadata.sorted_tables:
            if dst.execute(select(table).limit(1)).first() is not None:
                raise click.ClickException(
                    "BIT tables already contain data. No rows copied."
                )
        for table in tables:
            rows = [dict(row) for row in src.execute(select(table)).mappings()]
            if rows:
                dst.execute(table.insert(), rows)
        # Keep the existing administrator password when upgrading a migrated schema.
        if inspect(dst).has_table("users") and "password_hash" in {
            c["name"] for c in inspect(dst).get_columns("users")
        }:
            old = dst.execute(
                text(
                    "SELECT password_hash FROM users WHERE username='admin' AND role='admin'"
                )
            ).scalar()
            if old and old.startswith(("pbkdf2:", "scrypt:")):
                dst.execute(
                    User.__table__.update()
                    .where(User.login == "admin")
                    .values(password=old)
                )
                click.echo("Kept existing MySQL admin password.")


def register(app):
    @app.cli.command("import-demo")
    def import_demo():
        path = Path(app.instance_path) / "bit.db"
        if db.engine.dialect.name != "mysql" or not path.is_file():
            raise click.ClickException(
                "Requires BIT_STORAGE=mysql and instance/bit.db from the demo ZIP."
            )
        db.create_all()
        source = create_engine(URL.create("sqlite", database=str(path)))
        try:
            copy_demo(source, db.engine)
        finally:
            source.dispose()
        click.echo("Copied demo accounts, subjects and attendance into BIT tables.")
