import os
from pathlib import Path

import requests
from rich.console import Console
from rich.progress import Progress, BarColumn, DownloadColumn, TransferSpeedColumn, TimeRemainingColumn

from src.models import CourseInfo, ModuleInfo, LessonItem, ItemType, DownloadTask
from src import coursera_api

console = Console()


def download_file(session: requests.Session, url: str, target_path: str) -> bool:
    """Download a file with progress bar."""
    target = Path(target_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.exists() and target.stat().st_size > 0:
        return True

    try:
        resp = session.get(url, stream=True, timeout=60)
        resp.raise_for_status()
        total = int(resp.headers.get("content-length", 0))

        with Progress(
            "[progress.description]{task.description}",
            BarColumn(),
            DownloadColumn(),
            TransferSpeedColumn(),
            TimeRemainingColumn(),
        ) as progress:
            task = progress.add_task(target.name[:40], total=total)
            with open(target_path, "wb") as f:
                for chunk in resp.iter_content(chunk_size=8192):
                    f.write(chunk)
                    progress.update(task, advance=len(chunk))

        return True
    except Exception as e:
        console.print(f"[red]Ошибка загрузки {target.name}: {e}[/red]")
        if target.exists():
            target.unlink()
        return False


def download_course(
    session: requests.Session,
    course: CourseInfo,
    base_path: str,
) -> None:
    """Download all materials for a single course."""
    program_dir = course.program_name or "Coursera"
    course_dir = course.name
    course_path = Path(base_path) / _sanitize(program_dir) / _sanitize(course_dir)

    console.print(f"\n[bold cyan]Обработка курса: {course.name}[/bold cyan]")

    modules = coursera_api.get_course_materials(session, course.slug)
    if not modules:
        console.print(f"[yellow]Нет доступных материалов для курса {course.name}[/yellow]")
        return

    course.modules = modules
    total_items = sum(len(m.items) for m in modules)
    console.print(f"  Найдено {len(modules)} модулей, {total_items} элементов")

    for i, module in enumerate(modules, 1):
        module_path = course_path / _sanitize(f"{i:02d}. {module.name}")
        console.print(f"\n  [bold]Модуль {i}: {module.name}[/bold]")

        for j, item in enumerate(module.items, 1):
            prefix = f"{j:02d}. {item.name}"

            if item.item_type == ItemType.VIDEO:
                _download_video(session, course.id, item, module_path, prefix)
            elif item.item_type == ItemType.NOTEBOOK:
                _download_assets(session, course.id, item, module_path / "notebooks", prefix)
            elif item.item_type == ItemType.SUPPLEMENT:
                _download_assets(session, course.id, item, module_path / "supplements", prefix)


def _download_video(
    session: requests.Session,
    course_id: str,
    item: LessonItem,
    module_path: Path,
    prefix: str,
) -> None:
    """Download video and its subtitles."""
    video_data = coursera_api.get_video_url(session, course_id, item.id)

    video_url = video_data.get("video_url")
    if video_url:
        video_dir = module_path / "videos"
        video_path = str(video_dir / f"{_sanitize(prefix)}.mp4")
        console.print(f"    [green]Видео:[/green] {item.name}")
        download_file(session, video_url, video_path)

    subtitles = video_data.get("subtitles", {})
    if subtitles:
        sub_dir = module_path / "subtitles"
        for lang, sub_url in subtitles.items():
            if isinstance(sub_url, dict):
                sub_url = sub_url.get("url", "")
            if sub_url:
                if sub_url.startswith("/"):
                    sub_url = f"https://www.coursera.org{sub_url}"
                ext = ".vtt" if "vtt" in str(sub_url).lower() else ".srt"
                sub_path = str(sub_dir / f"{_sanitize(prefix)}.{lang}{ext}")
                console.print(f"    [blue]Субтитры ({lang}):[/blue] {item.name}")
                download_file(session, sub_url, sub_path)


def _download_assets(
    session: requests.Session,
    course_id: str,
    item: LessonItem,
    target_dir: Path,
    prefix: str,
) -> None:
    """Download item assets (notebooks, supplements)."""
    assets = coursera_api.get_item_assets(session, course_id, item.id)

    for asset in assets:
        url = asset.get("url", "")
        name = asset.get("name", "file")
        ext = asset.get("extension", "")
        if ext and not name.endswith(f".{ext}"):
            name = f"{name}.{ext}"

        if url.startswith("/"):
            url = f"https://www.coursera.org{url}"
        file_path = str(target_dir / f"{_sanitize(prefix)}_{_sanitize(name)}")
        console.print(f"    [magenta]Файл:[/magenta] {name}")
        download_file(session, url, file_path)


def _sanitize(name: str) -> str:
    """Sanitize a string for use as a file/folder name on Windows."""
    invalid_chars = '<>:"/\\|?*'
    for ch in invalid_chars:
        name = name.replace(ch, "_")
    name = name.strip(". ")
    if len(name) > 100:
        name = name[:100]
    return name
