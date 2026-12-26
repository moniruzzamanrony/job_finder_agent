"""Column types shared by models."""

from sqlalchemy import JSON, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

# A list of strings: a native ARRAY on PostgreSQL, JSON on SQLite (the tests' database).
TextList = JSON().with_variant(ARRAY(Text), "postgresql")
ShortTextList = JSON().with_variant(ARRAY(String(50)), "postgresql")

# A JSON object: JSONB on PostgreSQL (indexable, queryable), JSON on SQLite.
JsonDocument = JSON().with_variant(JSONB(), "postgresql")
