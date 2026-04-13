import re
import json
import requests
from rich.console import Console

from src.models import CourseInfo, ModuleInfo, LessonItem, ItemType

console = Console()
BASE_URL = "https://www.coursera.org/api"


def get_enrollments(session: requests.Session) -> list[CourseInfo]:
    """Get all active course enrollments by parsing the My Learning page Apollo state."""
    console.print("  [dim]Загрузка страницы My Learning...[/dim]")
    resp = session.get(
        "https://www.coursera.org/my-learning?myLearningTab=IN_PROGRESS",
        timeout=30,
    )
    if resp.status_code != 200:
        console.print(f"[red]Ошибка загрузки My Learning: HTTP {resp.status_code}[/red]")
        return []

    # Extract __APOLLO_STATE__ from the page
    match = re.search(r'window\.__APOLLO_STATE__\s*=\s*(\{.+?\});\s*\n', resp.text, re.DOTALL)
    if not match:
        console.print("[red]Не удалось найти данные Apollo State на странице[/red]")
        return []

    try:
        apollo_state = json.loads(match.group(1))
    except json.JSONDecodeError as e:
        console.print(f"[red]Ошибка парсинга Apollo State: {e}[/red]")
        return []

    courses = []

    # Find UnifiedHomeQueries and extract enrolled product cards
    uhq = apollo_state.get("UnifiedHomeQueries:{}", {})
    for key, value in uhq.items():
        if "queryEnrolledProductCards" not in key:
            continue
        if not isinstance(value, dict):
            continue

        elements = value.get("elements", [])
        for elem in elements:
            typename = elem.get("__typename", "")

            # Extract program name
            program_ref = elem.get("program", {})
            program_name = None
            if isinstance(program_ref, dict) and "__ref" in program_ref:
                program_obj = apollo_state.get(program_ref["__ref"], {})
                program_name = program_obj.get("name")

            if "SpecializationCard" in typename:
                # Specialization: extract all courses within it
                spec_ref = elem.get("specialization") or elem.get("s12n") or {}
                spec_name = None
                if isinstance(spec_ref, dict) and "__ref" in spec_ref:
                    spec_obj = apollo_state.get(spec_ref["__ref"], {})
                    spec_name = spec_obj.get("name")

                courses_in_s12n = elem.get("coursesInS12n", [])
                for course_card in courses_in_s12n:
                    course_data = course_card.get("course", {})
                    if course_data and course_data.get("id"):
                        courses.append(CourseInfo(
                            id=str(course_data["id"]),
                            slug=course_data.get("slug", ""),
                            name=course_data.get("name", "Unknown"),
                            program_name=program_name or spec_name or "Coursera",
                        ))

            elif "CourseCard" in typename:
                # Individual course enrollment
                course_data = elem.get("course", {})
                if course_data and course_data.get("id"):
                    courses.append(CourseInfo(
                        id=str(course_data["id"]),
                        slug=course_data.get("slug", ""),
                        name=course_data.get("name", "Unknown"),
                        program_name=program_name or "Coursera",
                    ))

    return courses


def get_course_materials(session: requests.Session, course_slug: str) -> list[ModuleInfo]:
    """Get the full course content structure (modules, lessons, items)."""
    url = f"{BASE_URL}/onDemandCourseMaterials.v2"
    params = {
        "q": "slug",
        "slug": course_slug,
        "includes": "modules,lessons,items",
        "fields": ",".join([
            "onDemandCourseMaterialModules.v1(name,slug,description,timeCommitment,lessonIds,optional,learningObjectives)",
            "onDemandCourseMaterialLessons.v1(name,slug,timeCommitment,elementIds,optional,trackId)",
            "onDemandCourseMaterialItems.v2(name,slug,timeCommitment,contentSummary,isLocked,lockableByItem,itemLockedReasonCode,trackId)",
        ]),
        "showLockedItems": "true",
    }

    resp = session.get(url, params=params, timeout=30)
    modules = []

    if resp.status_code != 200:
        console.print(f"[yellow]Не удалось получить материалы курса {course_slug}: HTTP {resp.status_code}[/yellow]")
        return modules

    data = resp.json()
    linked = data.get("linked", {})

    module_list = linked.get("onDemandCourseMaterialModules.v1", [])
    item_list = linked.get("onDemandCourseMaterialItems.v2", [])
    lesson_list = linked.get("onDemandCourseMaterialLessons.v1", [])

    item_map = {item["id"]: item for item in item_list}
    lesson_map = {lesson["id"]: lesson for lesson in lesson_list}

    for mod in module_list:
        module_items = []
        lesson_ids = mod.get("lessonIds", [])

        for lesson_id in lesson_ids:
            lesson = lesson_map.get(lesson_id, {})
            element_ids = lesson.get("elementIds", [])

            for elem_id in element_ids:
                # elementIds have format "item~XXXXX"
                raw_id = elem_id.replace("item~", "")
                item = item_map.get(raw_id, {})
                if not item:
                    continue

                content_summary = item.get("contentSummary", {})
                type_name = content_summary.get("typeName", "")

                item_type = _map_item_type(type_name)
                if item_type:
                    module_items.append(LessonItem(
                        id=str(raw_id),
                        name=_sanitize_name(item.get("name", f"item_{raw_id}")),
                        item_type=item_type,
                    ))

        modules.append(ModuleInfo(
            id=str(mod.get("id", "")),
            name=_sanitize_name(mod.get("name", "Unknown Module")),
            items=module_items,
        ))

    return modules


def get_video_url(session: requests.Session, course_id: str, item_id: str) -> dict:
    """Get video and subtitle URLs for a specific lecture item."""
    url = f"{BASE_URL}/onDemandLectureVideos.v1/{course_id}~{item_id}"
    params = {
        "includes": "video",
        "fields": "onDemandVideos.v1(sources,subtitles,subtitlesVtt)",
    }

    resp = session.get(url, params=params, timeout=30)
    result = {"video_url": None, "subtitles": {}}

    if resp.status_code != 200:
        return result

    data = resp.json()
    linked = data.get("linked", {})
    videos = linked.get("onDemandVideos.v1", [])

    if videos:
        video = videos[0]
        sources = video.get("sources", {})

        # New format: sources.byResolution.{resolution}.mp4VideoUrl
        by_resolution = sources.get("byResolution", {})
        if by_resolution:
            for resolution in ["1080p", "720p", "540p", "360p", "240p"]:
                res_data = by_resolution.get(resolution, {})
                mp4_url = res_data.get("mp4VideoUrl")
                if mp4_url:
                    result["video_url"] = mp4_url
                    break

        # Fallback: old format with direct resolution keys
        if not result["video_url"]:
            for resolution in ["1080p", "720p", "540p", "360p"]:
                if resolution in sources:
                    result["video_url"] = sources[resolution].get("mp4VideoUrl")
                    if result["video_url"]:
                        break

        subtitles_vtt = video.get("subtitlesVtt", {})
        subtitles = video.get("subtitles", {})
        result["subtitles"] = subtitles_vtt if subtitles_vtt else subtitles

    return result


def get_item_assets(session: requests.Session, course_id: str, item_id: str) -> list[dict]:
    """Get downloadable assets (notebooks, PDFs, etc.) for a specific item."""
    url = f"{BASE_URL}/onDemandLectureAssets.v1/{course_id}~{item_id}"
    params = {
        "includes": "openCourseAssets",
        "fields": "openCourseAssets.v1(typeName,name,url,extension)",
    }

    resp = session.get(url, params=params, timeout=30)
    assets = []

    if resp.status_code != 200:
        return assets

    data = resp.json()
    linked = data.get("linked", {})
    asset_list = linked.get("openCourseAssets.v1", [])

    for asset in asset_list:
        url_val = asset.get("url", {})
        if isinstance(url_val, dict):
            download_url = url_val.get("url", "")
        else:
            download_url = str(url_val)

        if download_url:
            assets.append({
                "name": asset.get("name", "asset"),
                "url": download_url,
                "extension": asset.get("extension", ""),
                "type": asset.get("typeName", ""),
            })

    return assets


def _map_item_type(type_name: str) -> ItemType | None:
    """Map Coursera content type to our ItemType enum."""
    type_name = type_name.lower()
    if type_name in ("lecture", "video"):
        return ItemType.VIDEO
    elif type_name in ("notebook", "ungradedlab", "ungradedlti"):
        return ItemType.NOTEBOOK
    elif type_name in ("supplement", "reading"):
        return ItemType.SUPPLEMENT
    return None


def _sanitize_name(name: str) -> str:
    """Sanitize a name for use as a file/folder name."""
    invalid_chars = '<>:"/\\|?*'
    for ch in invalid_chars:
        name = name.replace(ch, "_")
    name = name.strip(". ")
    if len(name) > 100:
        name = name[:100]
    return name
