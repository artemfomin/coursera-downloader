#!/usr/bin/env python3
"""Coursera Content Downloader — скачивание видео, субтитров и Jupyter notebooks."""

import sys
import os
import re
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.prompt import Prompt, IntPrompt

from src.browsers import detect_browsers, extract_cookies, verify_auth
from src.coursera_api import get_enrollments
from src.downloader import download_course

console = Console()
DOWNLOAD_DIR = Path(__file__).parent / "downloads"


def select_browser():
    """Detect and let user select a browser."""
    console.print("\n[bold]Поиск установленных браузеров...[/bold]")
    browsers = detect_browsers()

    if not browsers:
        console.print("[red]Не найдено ни одного поддерживаемого браузера![/red]")
        sys.exit(1)

    table = Table(title="Установленные браузеры")
    table.add_column("#", style="cyan", width=4)
    table.add_column("Браузер", style="green")
    table.add_column("Путь", style="dim")

    for i, browser in enumerate(browsers, 1):
        table.add_row(str(i), browser.name, browser.exe_path)

    console.print(table)

    while True:
        choice = IntPrompt.ask(
            "\nВыберите браузер, в котором авторизована Coursera",
            default=1,
        )
        if 1 <= choice <= len(browsers):
            return browsers[choice - 1]
        console.print("[red]Некорректный выбор, попробуйте снова[/red]")


def authenticate(browser):
    """Extract cookies and verify authentication."""
    console.print(f"\n[bold]Извлечение cookies из {browser.name}...[/bold]")

    try:
        session = extract_cookies(browser)
    except Exception as e:
        console.print(f"[red]Ошибка извлечения cookies: {e}[/red]")
        console.print("[yellow]Убедитесь, что браузер закрыт и попробуйте снова.[/yellow]")
        sys.exit(1)

    console.print("[bold]Проверка авторизации на Coursera...[/bold]")
    user_info = verify_auth(session)

    if not user_info:
        console.print("[red]Не удалось авторизоваться на Coursera![/red]")
        console.print("[yellow]Убедитесь, что вы залогинены в Coursera в выбранном браузере.[/yellow]")
        sys.exit(1)

    full_name = user_info.get("fullName", user_info.get("name", "Пользователь"))
    console.print(f"[green]Авторизация успешна! Привет, {full_name}![/green]")

    return session


def parse_course_slug(url_or_slug: str) -> str | None:
    """Extract course slug from a Coursera URL or plain slug."""
    url_or_slug = url_or_slug.strip()
    match = re.search(r'/learn/([a-zA-Z0-9_-]+)', url_or_slug)
    if match:
        return match.group(1)
    # If no /learn/ found, treat as plain slug (no spaces, no dots except hyphens)
    if re.match(r'^[a-zA-Z0-9_-]+$', url_or_slug):
        return url_or_slug
    return None


def resolve_course_from_url(session, url_or_slug: str):
    """Resolve a course URL or slug to a CourseInfo object."""
    from src.models import CourseInfo
    slug = parse_course_slug(url_or_slug)
    if not slug:
        console.print(f"[red]Не удалось извлечь slug курса из: {url_or_slug}[/red]")
        return None

    console.print(f"  [dim]Поиск курса по slug: {slug}...[/dim]")
    try:
        resp = session.get(
            f"https://www.coursera.org/api/courses.v1?q=slug&slug={slug}&fields=id,name,slug",
            timeout=15,
        )
        if resp.status_code == 200:
            data = resp.json()
            elements = data.get("elements", [])
            if elements:
                c = elements[0]
                course = CourseInfo(
                    id=str(c["id"]),
                    slug=c["slug"],
                    name=c["name"],
                    program_name="Coursera",
                )
                console.print(f"  [green]Найден курс: {course.name}[/green]")
                return course
    except Exception as e:
        console.print(f"[red]Ошибка при поиске курса: {e}[/red]")

    console.print(f"[red]Курс с slug '{slug}' не найден[/red]")
    return None


def select_courses(session):
    """Get enrollments and let user select courses to download."""
    console.print("\n[bold]Получение списка курсов...[/bold]")
    courses = get_enrollments(session)

    if not courses:
        console.print("[red]Не найдено активных курсов![/red]")
        console.print("[yellow]Убедитесь, что у вас есть записи на курсы в разделе 'Моё обучение'.[/yellow]")
        sys.exit(1)

    table = Table(title="Ваши курсы")
    table.add_column("#", style="cyan", width=4)
    table.add_column("Курс", style="green")
    table.add_column("Slug", style="dim")

    for i, course in enumerate(courses, 1):
        table.add_row(str(i), course.name, course.slug)

    console.print(table)
    console.print(f"\n  Всего курсов: {len(courses)}")
    console.print("  [dim]Или введите URL/slug курса для скачивания по ссылке[/dim]")

    choice = Prompt.ask(
        "\nВведите номера курсов для скачивания (через запятую) или 'all' для всех",
        default="all",
    )

    choice = choice.strip()
    if choice.lower() == "all":
        return courses

    # Check if input looks like a URL or slug (not a number list)
    if "coursera.org" in choice or "/" in choice or (choice and not choice.replace(",", "").replace(" ", "").isdigit()):
        course = resolve_course_from_url(session, choice)
        if course:
            return [course]
        console.print("[yellow]Попробуйте ввести номер из списка.[/yellow]")

    selected = []
    try:
        indices = [int(x.strip()) for x in choice.split(",")]
        for idx in indices:
            if 1 <= idx <= len(courses):
                selected.append(courses[idx - 1])
            else:
                console.print(f"[yellow]Пропущен некорректный номер: {idx}[/yellow]")
    except ValueError:
        console.print("[red]Некорректный ввод. Скачиваю все курсы.[/red]")
        return courses

    if not selected:
        console.print("[yellow]Ничего не выбрано. Скачиваю все курсы.[/yellow]")
        return courses

    return selected


def main():
    console.print("[bold cyan]╔══════════════════════════════════════╗[/bold cyan]")
    console.print("[bold cyan]║   Coursera Content Downloader       ║[/bold cyan]")
    console.print("[bold cyan]╚══════════════════════════════════════╝[/bold cyan]")

    # Step 1: Select browser
    browser = select_browser()

    # Step 2: Authenticate
    session = authenticate(browser)

    # Step 3: Select courses
    courses = select_courses(session)

    # Step 4: Download
    download_path = str(DOWNLOAD_DIR)
    console.print(f"\n[bold]Папка загрузки: {download_path}[/bold]")

    for course in courses:
        download_course(session, course, download_path)

    console.print("\n[bold green]Загрузка завершена![/bold green]")
    console.print(f"Файлы сохранены в: {download_path}")


if __name__ == "__main__":
    main()
