from pydantic import BaseModel, ConfigDict


class BaseSchema(BaseModel):
    """Base for response schemas: model_validate() can read ORM objects directly."""

    model_config = ConfigDict(from_attributes=True)
