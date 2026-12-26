"""018 additive schema phase. MySQL 8.0+/9.x. No application data rewrite.

Import apply_expand(cursor) from the deployment/test harness after the approved
backup and readiness checks. DDL implicitly commits; rerunning validates existing
objects before skipping them. The module has no automatic connection or CLI to
avoid accidentally running against a personal DB during development.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Column:
    table: str
    name: str
    sql_type: str
    nullable: str = "YES"
    default: str | None = None
    charset: str | None = None
    collation: str | None = None

    @property
    def definition(self):
        parts = [self.sql_type]
        if self.charset:
            parts += [f"CHARACTER SET {self.charset}", f"COLLATE {self.collation}"]
        parts.append("NULL" if self.nullable == "YES" else "NOT NULL")
        if self.default is not None:
            parts.append(f"DEFAULT '{self.default}'")
        return " ".join(parts)


PURPOSE_TYPE = "enum('TRIP','WORK','LIFE','PICK')"
COLUMNS = (
    Column("trip_location_list", "trip_country_id", "int"),
    Column("country_list", "map_code", "varchar(3)", charset="ascii", collation="ascii_bin"),
    Column("trip_list", "trip_type", PURPOSE_TYPE),
    Column("trip_country_list", "visit_purpose", PURPOSE_TYPE),
    Column("trip_location_list", "visit_purpose", PURPOSE_TYPE),
    Column("country_list", "pick_yn", "char(1)", "NO", "N"),
    Column("location_list", "pick_yn", "char(1)", "NO", "N"),
)
INDEXES = (
    ("country_list", "uq_018_map_code", ("map_code",)),
    ("trip_country_list", "uq_018_country_parent", ("trip_country_id", "trip_id", "country_id")),
)
FK_NAME = "fk_018_location_country_visit"
FK_CHILD = ("trip_country_id", "trip_id", "country_id")


def _column(cursor, column):
    cursor.execute("""
        SELECT COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT, CHARACTER_SET_NAME, COLLATION_NAME
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND COLUMN_NAME=%s
    """, (column.table, column.name))
    row = cursor.fetchone()
    if row is None:
        return None
    actual = tuple(row)
    expected = (column.sql_type, column.nullable, column.default)
    # MySQL 8.0 may return integer display width on pre-existing schemas.
    actual_type = actual[0]
    if column.sql_type == "int" and actual_type == "int(11)":
        actual_type = "int"
    if (actual_type, *actual[1:3]) != expected:
        raise RuntimeError(f"018 column definition mismatch: {column.table}.{column.name}: {actual!r}")
    if column.charset and actual[3:] != (column.charset, column.collation):
        raise RuntimeError(f"018 character set mismatch: {column.table}.{column.name}: {actual!r}")
    return True


def _index(cursor, table, name, columns):
    cursor.execute("""
        SELECT COLUMN_NAME, NON_UNIQUE, SUB_PART
        FROM information_schema.STATISTICS
        WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND INDEX_NAME=%s
        ORDER BY SEQ_IN_INDEX
    """, (table, name))
    actual = list(cursor.fetchall())
    if not actual:
        return None
    if actual != [(column, 0, None) for column in columns]:
        raise RuntimeError(f"018 index definition mismatch: {table}.{name}: {actual!r}")
    return True


def _fk(cursor):
    cursor.execute("""
        SELECT COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME, REFERENCED_TABLE_SCHEMA
        FROM information_schema.KEY_COLUMN_USAGE
        WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='trip_location_list' AND CONSTRAINT_NAME=%s
        ORDER BY ORDINAL_POSITION
    """, (FK_NAME,))
    actual = list(cursor.fetchall())
    if not actual:
        return None
    cursor.execute("SELECT DATABASE()")
    schema = cursor.fetchone()[0]
    expected = [(column, "trip_country_list", column, schema) for column in FK_CHILD]
    if actual != expected:
        raise RuntimeError(f"018 FK definition mismatch: {actual!r}")
    cursor.execute("""
        SELECT UPDATE_RULE, DELETE_RULE FROM information_schema.REFERENTIAL_CONSTRAINTS
        WHERE CONSTRAINT_SCHEMA=DATABASE() AND CONSTRAINT_NAME=%s
    """, (FK_NAME,))
    rules = cursor.fetchone()
    if not rules or any(rule not in {"RESTRICT", "NO ACTION"} for rule in rules):
        raise RuntimeError(f"018 FK rule mismatch: {rules!r}")
    return True


def apply_expand(cursor):
    """Apply only additions; verify and skip identical existing definitions.

    Caller must use a tuple cursor, select a disposable database or a separately
    approved deployment target, and stop writers before running. Existing legacy
    columns/views are not modified. Personal DB data is never accessed by this
    module implicitly. For rollback, follow backup restoration procedure.
    """
    for column in COLUMNS:
        if not _column(cursor, column):
            cursor.execute(f"ALTER TABLE `{column.table}` ADD COLUMN `{column.name}` {column.definition}")
            if not _column(cursor, column):
                raise RuntimeError(f"018 column not created: {column.table}.{column.name}")
    for table, name, columns in INDEXES:
        if not _index(cursor, table, name, columns):
            names = ", ".join(f"`{column}`" for column in columns)
            cursor.execute(f"ALTER TABLE `{table}` ADD UNIQUE INDEX `{name}` ({names})")
            if not _index(cursor, table, name, columns):
                raise RuntimeError(f"018 index not created: {name}")
    if not _fk(cursor):
        cursor.execute(f"""
            ALTER TABLE trip_location_list ADD CONSTRAINT `{FK_NAME}`
            FOREIGN KEY (trip_country_id, trip_id, country_id)
            REFERENCES trip_country_list (trip_country_id, trip_id, country_id)
            ON UPDATE RESTRICT ON DELETE RESTRICT
        """)
        if not _fk(cursor):
            raise RuntimeError("018 composite FK not created")


def create_review_tables(cursor):
    """Create distinct country/city review relations with both endpoints bound to the same entity.

    ON DELETE CASCADE removes stale reviews without deleting either visit. A
    purpose change is a business rule handled by the application; it must
    invalidate affected reviews even if the referenced identifiers remain.
    """
    extra = ("trip_location_list", "uq_018_location_review_parent", ("trip_location_id", "trip_id", "country_id", "location_id"))
    if not _index(cursor, *extra):
        cursor.execute("""ALTER TABLE trip_location_list ADD UNIQUE INDEX uq_018_location_review_parent
                          (trip_location_id,trip_id,country_id,location_id)""")
    for kind in ("country", "location"):
        location = kind == "location"
        additional = "location_id INT NOT NULL," if location else ""
        trailing = ",location_id" if location else ""
        cursor.execute(f"""CREATE TABLE IF NOT EXISTS trip_{kind}_review (
            life_visit_id INT NOT NULL, ordinary_visit_id INT NOT NULL,
            life_trip_id INT NOT NULL, ordinary_trip_id INT NOT NULL,
            country_id INT NOT NULL,{additional}
            state ENUM('confirmed_duplicate','confirmed_independent','unreviewed') NOT NULL DEFAULT 'unreviewed',
            updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            PRIMARY KEY(life_visit_id,ordinary_visit_id),
            CONSTRAINT fk_018_{kind}_life_review FOREIGN KEY(life_visit_id,life_trip_id,country_id{trailing})
              REFERENCES trip_{kind}_list(trip_{kind}_id,trip_id,country_id{trailing}) ON DELETE CASCADE ON UPDATE RESTRICT,
            CONSTRAINT fk_018_{kind}_ordinary_review FOREIGN KEY(ordinary_visit_id,ordinary_trip_id,country_id{trailing})
              REFERENCES trip_{kind}_list(trip_{kind}_id,trip_id,country_id{trailing}) ON DELETE CASCADE ON UPDATE RESTRICT
        ) ENGINE=InnoDB""")
        for prefix in ("life","ordinary"):
            cursor.execute("""SELECT COLUMN_NAME,REFERENCED_TABLE_NAME,REFERENCED_COLUMN_NAME
                FROM information_schema.KEY_COLUMN_USAGE
                WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND CONSTRAINT_NAME=%s ORDER BY ORDINAL_POSITION""",
                           (f"trip_{kind}_review",f"fk_018_{kind}_{prefix}_review"))
            fields=[(f"{prefix}_visit_id",f"trip_{kind}_id"),(f"{prefix}_trip_id","trip_id"),("country_id","country_id")]
            if location: fields.append(("location_id","location_id"))
            if list(cursor.fetchall()) != [(a,f"trip_{kind}_list",b) for a,b in fields]:
                raise RuntimeError(f"018 review FK mismatch: {kind}/{prefix}")
            cursor.execute("""SELECT UPDATE_RULE,DELETE_RULE FROM information_schema.REFERENTIAL_CONSTRAINTS
                WHERE CONSTRAINT_SCHEMA=DATABASE() AND CONSTRAINT_NAME=%s""", (f"fk_018_{kind}_{prefix}_review",))
            rule = cursor.fetchone()
            if not rule or rule[0] not in ("RESTRICT","NO ACTION") or rule[1]!="CASCADE":
                raise RuntimeError(f"018 review FK actions mismatch: {kind}/{prefix}")
