# DevShelf

A small local Windows app that shows the programming languages and packages on your PC and helps you remember why you installed them.

## Features

- **Home:** shows which languages and tools are installed (Python, Node, Java, GCC/G++, Go, Rust, .NET, Git), with a Rescan button.
- **Library:** lists global pip and npm packages, with search, filters and sorting.
- **Details panel:** shows each package's info and docs link, suggests a reason you might have it, and lets you save your own note.
- **Add folder:** reads your project folders (read only) to see which packages your code uses.
- **Install page:** checks if a PyPI package is compatible with your Python version. It does not install anything yet.

## Requirements

- Windows
- Python 3.11 or newer (with the `py` launcher)
- Node.js

## How to run

1. Double-click `start.bat`.
2. Wait for setup to finish (the first run takes longer).
3. The browser opens at http://127.0.0.1:8000.

If it says port 8000 is in use, close the old "DevShelf server" window and try again.

## Tests

```
.venv\Scripts\python.exe -m pytest
```

## Stack

- Backend: Python, FastAPI, SQLite
- Frontend: React, Vite, TypeScript, Tailwind, lucide-react

## Limitations

- Install, uninstall and History are not built yet.
- Only global pip and npm packages are listed.
- Runs on 127.0.0.1 only. No login, cloud or AI features.
