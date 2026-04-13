import winreg
import os
from pathlib import Path

import requests
import rookiepy

from src.models import BrowserInfo

BROWSER_REGISTRY_PATHS = {
    "Chrome": r"SOFTWARE\Google\Chrome\BLBeacon",
    "Edge": r"SOFTWARE\Microsoft\Edge\BLBeacon",
    "Brave": r"SOFTWARE\BraveSoftware\Brave-Browser\BLBeacon",
    "Opera": r"SOFTWARE\Opera Software",
    "Opera GX": r"SOFTWARE\Opera Software",
}

BROWSER_EXE_PATHS = {
    "Chrome": [
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%PROGRAMFILES%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%PROGRAMFILES(X86)%\Google\Chrome\Application\chrome.exe"),
    ],
    "Edge": [
        os.path.expandvars(r"%PROGRAMFILES(X86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%PROGRAMFILES%\Microsoft\Edge\Application\msedge.exe"),
    ],
    "Firefox": [
        os.path.expandvars(r"%PROGRAMFILES%\Mozilla Firefox\firefox.exe"),
        os.path.expandvars(r"%PROGRAMFILES(X86)%\Mozilla Firefox\firefox.exe"),
    ],
    "Brave": [
        os.path.expandvars(r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe"),
        os.path.expandvars(r"%PROGRAMFILES%\BraveSoftware\Brave-Browser\Application\brave.exe"),
    ],
    "Opera": [
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Opera\opera.exe"),
        os.path.expandvars(r"%APPDATA%\Opera Software\Opera Stable\opera.exe"),
    ],
    "Opera GX": [
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Opera GX\opera.exe"),
    ],
    "Vivaldi": [
        os.path.expandvars(r"%LOCALAPPDATA%\Vivaldi\Application\vivaldi.exe"),
    ],
}

ROOKIEPY_BROWSER_MAP = {
    "Chrome": "chrome",
    "Edge": "edge",
    "Firefox": "firefox",
    "Brave": "brave",
    "Opera": "opera",
    "Opera GX": "opera_gx",
    "Vivaldi": "vivaldi",
}


def detect_browsers() -> list[BrowserInfo]:
    """Detect installed browsers on Windows by checking known executable paths."""
    found = []
    for name, paths in BROWSER_EXE_PATHS.items():
        for exe_path in paths:
            if os.path.isfile(exe_path):
                found.append(BrowserInfo(name=name, exe_path=exe_path))
                break
    # Always add manual option
    found.append(BrowserInfo(name="Manual", exe_path="Ручной ввод CAUTH cookie"))
    return found


def manual_cookie_session() -> requests.Session:
    """Create a session using manually provided CAUTH cookie."""
    print("\n[Ручной ввод cookie]")
    print("1. Откройте браузер и перейдите на coursera.org")
    print("2. Откройте DevTools (F12) -> Application -> Cookies -> coursera.org")
    print("3. Найдите cookie с именем 'CAUTH' и скопируйте его значение\n")

    cauth = input("Вставьте значение CAUTH cookie: ").strip()
    if not cauth:
        raise ValueError("CAUTH cookie не может быть пустым")

    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json",
        "Origin": "https://www.coursera.org",
        "Referer": "https://www.coursera.org/",
    })
    session.cookies.set("CAUTH", cauth, domain=".coursera.org", path="/")

    return session


def extract_cookies(browser: BrowserInfo) -> requests.Session:
    """Extract Coursera cookies from the selected browser and return an authenticated session."""
    if browser.name == "Manual":
        return manual_cookie_session()

    rookiepy_name = ROOKIEPY_BROWSER_MAP.get(browser.name)
    if not rookiepy_name:
        raise ValueError(f"Unsupported browser for cookie extraction: {browser.name}")

    cookie_fn = getattr(rookiepy, rookiepy_name, None)
    if cookie_fn is None:
        raise ValueError(f"rookiepy does not support browser: {rookiepy_name}")

    try:
        cookies = cookie_fn(domains=[".coursera.org"])
    except Exception as e:
        from rich.console import Console
        console = Console()
        console.print(f"[yellow]Автоматическое извлечение cookies не удалось: {e}[/yellow]")
        console.print("[yellow]Переключаюсь на ручной ввод...[/yellow]")
        return manual_cookie_session()

    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json",
        "Origin": "https://www.coursera.org",
        "Referer": "https://www.coursera.org/",
    })

    for cookie in cookies:
        session.cookies.set(
            cookie.get("name", ""),
            cookie.get("value", ""),
            domain=cookie.get("domain", ".coursera.org"),
            path=cookie.get("path", "/"),
        )

    return session


def verify_auth(session: requests.Session) -> dict | None:
    """Verify that the session is authenticated by checking Coursera homepage redirect."""
    try:
        resp = session.get("https://www.coursera.org/", allow_redirects=True, timeout=15)
        if resp.status_code == 200:
            # If authenticated, Coursera redirects to a program page or shows the home
            # If not authenticated, it shows login page
            if "/login" not in resp.url and "authMode" not in resp.url:
                # Try to extract user ID from page data
                import re
                user_id_match = re.search(r'"id"\s*:\s*(\d{6,})', resp.text)
                user_id = user_id_match.group(1) if user_id_match else "unknown"
                return {"id": user_id, "authenticated": True, "url": resp.url}
    except requests.RequestException:
        pass
    return None
