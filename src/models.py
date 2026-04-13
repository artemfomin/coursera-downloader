from pydantic import BaseModel
from typing import Optional
from enum import Enum


class BrowserInfo(BaseModel):
    name: str
    exe_path: str


class ItemType(str, Enum):
    VIDEO = "video"
    NOTEBOOK = "notebook"
    SUBTITLE = "subtitle"
    SUPPLEMENT = "supplement"


class LessonItem(BaseModel):
    id: str
    name: str
    item_type: ItemType
    url: Optional[str] = None


class ModuleInfo(BaseModel):
    id: str
    name: str
    items: list[LessonItem] = []


class CourseInfo(BaseModel):
    id: str
    slug: str
    name: str
    program_name: Optional[str] = None
    modules: list[ModuleInfo] = []


class DownloadTask(BaseModel):
    source_url: str
    target_path: str
    item_type: ItemType
    name: str
