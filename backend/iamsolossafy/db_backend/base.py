from typing import Any

from django.db import models
from django.db.backends.ddl_references import Statement
from django.db.backends.postgresql import base, operations, schema


def on_delete_sql(field: Any) -> str:
    on_delete = getattr(field.remote_field, "on_delete", None)
    if on_delete is models.CASCADE:
        return " ON DELETE CASCADE"
    if on_delete is models.SET_NULL:
        return " ON DELETE SET NULL"
    if on_delete is models.RESTRICT:
        return " ON DELETE RESTRICT"
    return ""  # PROTECT, DO_NOTHING → NO ACTION (파이썬 쪽에서 막음)


class DatabaseSchemaEditor(schema.DatabaseSchemaEditor):
    # 열 추가 시에도 아래 _create_fk_sql 경로를 타도록 인라인 FK를 끈다.
    sql_create_column_inline_fk = None  # type: ignore[assignment]
    sql_create_fk = (
        "ALTER TABLE %(table)s ADD CONSTRAINT %(name)s FOREIGN KEY (%(column)s) "
        "REFERENCES %(to_table)s (%(to_column)s)%(on_delete)s"
    )

    def _create_fk_sql(self, model: Any, field: Any, suffix: str) -> Statement:
        statement: Statement = super()._create_fk_sql(model, field, suffix)  # type: ignore[misc]
        statement.parts.pop("deferrable", None)
        statement.parts["on_delete"] = on_delete_sql(field)  # type: ignore[assignment]
        return statement

    def alter_field(self, model: Any, old_field: Any, new_field: Any, strict: bool = False) -> None:
        super().alter_field(model, old_field, new_field, strict)
        # Django는 on_delete를 DB와 무관한 속성으로 보아 바뀌어도 DDL을 내지 않는다. 여기서는 FK를 다시 만든다.
        if (
            old_field.remote_field
            and new_field.remote_field
            and new_field.db_constraint
            and on_delete_sql(old_field) != on_delete_sql(new_field)
        ):
            for name in self._constraint_names(model, [new_field.column], foreign_key=True):  # type: ignore[attr-defined]
                self.execute(self._delete_fk_sql(model, name))  # type: ignore[attr-defined]
            self.execute(self._create_fk_sql(model, new_field, "_fk_%(to_table)s_%(to_column)s"))


class DatabaseOperations(operations.DatabaseOperations):
    def sql_flush(self, style: Any, tables: Any, *, reset_sequences: bool = False, allow_cascade: bool = False) -> Any:
        # 구현점 2·3·4 테이블은 Django가 모르는(managed=False, 설계 SQL로 만든) 테이블이라 flush 대상에 없다.
        # 그 테이블이 app_user 등을 참조하므로 TRUNCATE ... CASCADE 로 같이 비운다 (테스트의 transactional_db).
        return super().sql_flush(style, tables, reset_sequences=reset_sequences, allow_cascade=True)


class DatabaseWrapper(base.DatabaseWrapper):
    SchemaEditorClass = DatabaseSchemaEditor
    ops_class = DatabaseOperations
