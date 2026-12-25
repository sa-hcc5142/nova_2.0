# DevShelf

We kept installing Python packages for different projects, and a few months later we couldn't remember what half of them were for. DevShelf is a small Windows app that shows what's on your PC and helps you keep track of why it's there.

We made it for Build With NOVA 2.0, using NOVA CLI.

![Home page](docs/home.png)

## What it does

**Home** shows which languages and tools you have (Python, Node, Java, GCC/G++, Go, Rust, .NET and Git) and their versions.

**Library** lists your global pip and npm packages. Open one to see what needs it, get a suggested reason for having it, and save your own note.

![Library with a saved note](docs/library.png)

You can also add a project folder. DevShelf reads the code and tells you which packages it imports that aren't installed. For our EEG viewer, it found PySide6 and pyqtgraph missing. It never runs or changes your files.

**Install** checks a PyPI package before you install it: does it fit your Python version, and would it change anything you already have?

![Checking pyqtgraph](docs/install.png)

## Running it

You need Windows, Python 3.11 or newer (with the `py` launcher) and Node.js.

Double-click `start.bat`. The first run takes a while because it sets everything up, then your browser opens at http://127.0.0.1:8000.

If port 8000 is busy, close the old "DevShelf server" window and try again.

To run the tests:

```
.venv\Scripts\python.exe -m pytest
```

## Built with

FastAPI and SQLite for the backend. React, TypeScript, Vite and Tailwind for the frontend.

## Safe by default

- DevShelf runs only on your own PC (127.0.0.1). There's no account and no cloud.
- Project folders are read, never run or changed.
- The package check is a pip dry run, so you see what would change before anything is installed.

## Roadmap

DevShelf currently covers global pip and npm packages, with compatibility checks for pip.

- **Next:** install and uninstall from the app, with a history of every change
- **Then:** compatibility checks for npm
- **Later:** packages inside virtual environments
