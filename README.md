# DSH2MD — DeepSeek Harness chat exporter to Markdown

[Русская версия · Russian](README_RU.md)

DSH2MD is a lightweight desktop utility that exports chat sessions from
[DeepSeek Harness](https://github.com/deepseek-ai/DeepSeek-Harness) into clean
Markdown files, delivered as ZIP archives. The application operates entirely
locally and does not transmit any data to third-party services.

## Features

- **Markdown export** — visible user and assistant messages are extracted in
  chronological order;
- **Optional reasoning** — the model's hidden reasoning blocks can be included
  as collapsible `<details>` sections;
- **ZIP packaging** — results are packed into a single archive while preserving
  the workspace folder structure;
- **Session UID filter** — export a single session by its identifier;
- **Workspace grouping** — sessions are grouped by workspace in the selection
  dialog;
- **Bilingual interface** — Russian and English, switchable in the upper-right
  corner;
- **Local-first** — reads `.zstd` session logs directly from disk; no data
  leaves the machine.

## Screenshots

![Main window — Russian](screenshots/main_ru.png)

![Main window — English](screenshots/main_en.png)

## How DSH2MD differs from other tools

Several DeepSeek Harness plugins already export sessions to Markdown (for
example, `dsh-session-md-export`, `dsh-export-plugin`, `dsh-chat-exporter`).
DSH2MD takes a deliberately different approach:

| | Typical DSH export plugins | DSH2MD |
|---|---|---|
| Type | Plugin installed inside DSH | **Standalone desktop application** |
| Runtime | Requires a running DSH Host | Works offline, reads files directly |
| Implementation | JavaScript / Node | Python + pywebview |
| Installation | Install plugin + restart DSH | Run a single `.exe` |
| Interface | Inside the DSH web UI | Native window (WebView2) |
| Bilingual RU/EN | Often not | Yes |
| ZIP + workspace grouping | Rare | Yes |
| Reads the log | Through the DSH runtime API | Directly from `session.v4.jsonl.zstd` |

In short, DSH2MD does not require modifying your DeepSeek Harness installation:
it reads the session logs directly from disk and works even when DSH is closed.

**Performance note:** a lighter Tkinter-based variant of the GUI is also
available. The pywebview build was chosen for its web-like appearance, at the
cost of higher startup overhead and slightly slower rendering.

## Installation

### Pre-built executable (Windows)

Download `DSH2MD.exe` from the [Releases](../../releases) page and run it. No
Python installation is required.

### From source

```bash
pip install -r requirements.txt
python export_gui.py
```

## Usage

1. Launch the application.
2. In **Input**, select a folder containing `session.v4.jsonl.zstd` files, or a
   single `.zstd` file.
3. Optionally, enter a **Session UID** to export a specific session.
4. In **Output folder**, choose the destination directory.
5. Click **Convert**.

When the input folder contains multiple sessions and no UID is provided, a
dialog appears in which the desired chats can be selected with checkboxes.

## Archive structure

```
workspace_name/
    chat_title_YYYYMMDD_HHMMSS.md
```

## Configuration

When the **"Remember"** checkboxes are enabled, the application writes a small
`DSH2MD_config.json` file next to the executable in order to persist the input
and output paths between launches. This file is created only when the
corresponding checkboxes are used.

## Building from source

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name DSH2MD \
  --collect-all webview --collect-all clr_loader --collect-all pythonnet \
  export_gui.py
```

## Privacy

The application is fully local. It reads session logs
(`session.v4.jsonl.zstd`) from the local DeepSeek Harness profile directory and
writes Markdown and ZIP files to the location you specify. No network requests
are performed, and no analytics or telemetry are included.

## Disclaimer

This is an **unofficial** tool and is **not affiliated with or endorsed by
DeepSeek**. It reads DeepSeek Harness's internal `session.v4.jsonl.zstd` storage
format, which may change without notice in future versions of DeepSeek Harness.

## Integrity (SHA-256)

| File | SHA-256 |
|---|---|
| `export_gui.py` | `E12F9FBF0EB4F57F74BBA7A98AF60B9316BE14E66A529C462A3C386B37C29934` |
| `DSH2MD.exe` | `177CEB9CD8E6392ADF718E1F5F82E8598138459059CB21FDC0F5334F5667A9D7` |

Verify with Windows PowerShell:

```powershell
Get-FileHash export_gui.py -Algorithm SHA256
Get-FileHash DSH2MD.exe -Algorithm SHA256
```

## Topics

`deepseek-harness` · `dsh` · `deepseek` · `chat-export` · `session-export` ·
`markdown` · `python` · `pywebview` · `bilingual` · `local-first`

## License

[MIT](LICENSE)
