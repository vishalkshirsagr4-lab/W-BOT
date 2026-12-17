from pydantic import BaseModel, Field


class IncomingMessage(BaseModel):
    message_id: str = Field(min_length=1, max_length=160)
    chat_id: str = Field(min_length=1, max_length=160)
    sender_id: str = Field(min_length=1, max_length=160)
    sender_name: str = Field(default="", max_length=120)
    text: str = Field(min_length=1, max_length=12000)
    is_group: bool = False



from typing import Literal


class ReminderAck(BaseModel):
    status: Literal["sent", "failed"]
    error: str = Field(default="", max_length=500)
