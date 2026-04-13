# Coursera Content Downloader

A Python CLI tool for downloading Coursera course content including videos, subtitles, and Jupyter notebooks. Authenticates via browser cookies and organizes downloaded files into a structured directory hierarchy.

## Features

- **Browser detection** — Automatically detects installed browsers on Windows (Chrome, Edge, Firefox, Brave, Opera, Vivaldi)
- **Cookie-based authentication** — Extracts session cookies from the selected browser using [rookiepy](https://github.com/thewh1teagle/rookiepy)
- **Manual fallback** — Prompts for manual `CAUTH` cookie input when automatic extraction fails (e.g., Chrome v130+ with app-bound encryption)
- **Course discovery** — Fetches enrolled courses from the Coursera "My Learning" page by parsing Apollo GraphQL state
- **Flexible course selection** — Download courses by full URL or slug (e.g., `https://www.coursera.org/programs/xxx/learn/hsk-1`)
- **Multi-asset downloads** — Videos (1080p preferred), subtitles (VTT/SRT, all languages), and Jupyter notebooks
- **Structured output** — Organizes files into `downloads/Program/Course/Module/videos|subtitles|notebooks|supplements`
- **Rich console UI** — Progress bars and formatted output via the [rich](https://github.com/Textualize/rich) library

## Requirements

- Python 3.10 or higher
- Windows (browser cookie extraction is Windows-specific)
- An active Coursera account with enrolled courses
- A supported browser with an active Coursera session

## Project Structure

```
Coursera/
├── main.py              # CLI entry point
├── requirements.txt     # Python dependencies
├── venv/                # Virtual environment (not committed)
├── downloads/           # Downloaded content (not committed)
└── src/
    ├── __init__.py
    ├── models.py        # Pydantic data models
    ├── browsers.py      # Browser detection and cookie extraction
    ├── coursera_api.py  # Coursera API client
    └── downloader.py    # File downloader with progress bars
```

## Installation

1. Clone or download the repository.

2. Create and activate a virtual environment:

   ```bat
   python -m venv venv
   venv\Scripts\activate
   ```

3. Install dependencies:

   ```bat
   pip install -r requirements.txt
   ```

## Usage

Run the CLI entry point:

```bat
python main.py
```

The interactive flow proceeds as follows:

1. **Select browser** — Choose from the list of detected browsers.
2. **Verify authentication** — The tool attempts to extract the `CAUTH` cookie automatically. If extraction fails, you will be prompted to paste the cookie value manually.
3. **Select courses** — Choose from your enrolled courses fetched from "My Learning", or paste a direct course URL or slug.
4. **Download** — Files are saved to the `downloads/` directory, organized by program, course, and module.

### Manual Cookie Input

If automatic cookie extraction fails (common with Chrome v130+ due to app-bound encryption), you can retrieve the `CAUTH` cookie manually:

1. Open your browser and log in to [coursera.org](https://www.coursera.org).
2. Open Developer Tools (`F12`) and navigate to **Application > Cookies**.
3. Copy the value of the `CAUTH` cookie.
4. Paste it when prompted by the tool.

## Dependencies

| Package        | Purpose                                      |
|----------------|----------------------------------------------|
| `requests`     | HTTP client for Coursera API calls           |
| `rookiepy`     | Browser cookie extraction on Windows         |
| `pydantic`     | Data validation and modelling                |
| `rich`         | Console UI, progress bars, formatted output  |

## Output Structure

```
downloads/
└── Program Name/
    └── Course Name/
        └── Module Name/
            ├── videos/
            ├── subtitles/
            ├── notebooks/
            └── supplements/
```

## Notes

- This tool is intended for personal, offline use of content you are legitimately enrolled in. Review Coursera's [Terms of Service](https://www.coursera.org/about/terms) before use.
- The `downloads/` and `venv/` directories are not committed to version control.
- Video quality defaults to 1080p where available, with automatic fallback to lower resolutions.
- Subtitles are downloaded in all available languages when present.
