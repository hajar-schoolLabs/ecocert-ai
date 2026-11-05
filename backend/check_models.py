from sqlalchemy.orm import configure_mappers

from app.core.database import Base
import app.models


def main():
    configure_mappers()

    # Vérifier les références des clés étrangères.
    for table in Base.metadata.tables.values():
        for foreign_key in table.foreign_keys:
            _ = foreign_key.column

    tables = sorted(Base.metadata.tables)

    print("Relations et références : OK")
    print(f"Nombre de tables : {len(tables)}")

    for table_name in tables:
        print(f"- {table_name}")

    if len(tables) != 12:
        raise RuntimeError(
            f"12 tables attendues, {len(tables)} trouvées."
        )


if __name__ == "__main__":
    main()