Build "DevShelf", a local Windows app that shows the programming languages and packages on my PC, helps me remember why I installed each one, and lets me check, install and remove packages without a terminal. Users are students and beginner developers.

WORKING STYLE
- Build one phase at a time. After each phase, run the app and its tests, fix errors, tell me what to check, then STOP until I say "next".
- Keep it simple. No login, cloud, Docker or AI features inside the app.
- Never show fake data as real. Show clear loading, empty and error states.
- Never install or uninstall any package or tool on my PC as a test without asking me. Put the app's own Python dependencies in a .venv inside this folder. Never list that .venv in the app.

STACK
- Backend: Python, FastAPI, SQLite
- Frontend: React, Vite, TypeScript, Tailwind, lucide-react
- FastAPI serves the built frontend on 127.0.0.1 only
- start.bat: double-click to set up, start and open the browser

DATA
- Item: name, kind (language, tool, package), manager, environment, version, location, description, docs link, install date, date confidence, removable.
- Store notes and action history in SQLite, keyed by manager + environment + name, so they survive rescans.
- Install date is "known" only if DevShelf installed it, "estimated" from file dates, otherwise "unknown".

PHASE 1A: LANGUAGES
- Detect all Python versions (py launcher, then PATH), Node, Java, GCC/G++, Go, Rust, .NET and Git. Show missing ones as "Not installed".
- Run checks in parallel with timeouts. One failure must not break the others.
- Build a simple Home page with a card for each language, its version and status, and a Rescan button.

PHASE 1B: PACKAGES
- List pip packages for each global Python and global npm packages. Use JSON output or package metadata, not text parsing.
- Resolve Windows launchers such as npm.cmd correctly.
- Add a Library page with search, manager and Python version filters, and sorting.

PHASE 2: "WHY DO I HAVE THIS?"
- Clicking an item opens a details panel with its fields, documentation link, "Needed by" and an editable note.
- Suggest a reason with simple rules, strongest evidence first:
  1. Imported in my code: "Used in sales-report (3 files)"
  2. Listed in requirements.txt, pyproject.toml or package.json: "Listed in portfolio-site"
  3. Required by another package: "Needed by pandas"
  4. Package description: "Usually used for..."
  5. Nothing found: "No clue found. Add your own note."
- Show the evidence and a High or Low confidence badge, with Accept, Edit and Dismiss buttons. A suggestion becomes a note only after I accept or edit it. Never overwrite my notes on a rescan.
- "Add folder" lets me enter project folder paths. Read only those folders and never run or change their files. Skip node_modules, venv, .venv, .git, dist and build. Limit time and file size, and skip unreadable files.
- Parse Python imports with ast. Match import names to packages using installed metadata, for example cv2 to opencv-python.
- Never say "unused" or "last used".

PHASE 3: CHECK, INSTALL AND REMOVE (pip and global npm only)
- Install flow: choose manager and Python version, enter the exact package name, look it up on PyPI or npm, show its description and link, run the check, ask "Why do you need this?", then confirm.
- Compatibility check, in plain English:
  - Compare the required Python or Node version with mine.
  - For pip, use a dry run with a JSON report to show what will be added or changed, with old and new versions.
  - Show "Looks compatible", "Check these changes" or "Not compatible". Block "Not compatible". If the check fails, say "Could not check" and do not call it safe.
- Install the exact version that was checked. Use only prebuilt pip packages (--only-binary=:all:) in both the dry run and the install, and --ignore-scripts for npm. Explain clearly when this prevents an install.
- Uninstall flow: show what depends on it, warn, then confirm. Block pip, setuptools, wheel, npm and corepack.
- Show progress, a plain-English result and expandable technical details. Save every attempt, including failures, to a History page, then rescan. Save my reason as the note after a successful install.

PHASE 4: POLISH
- Sidebar: Home, Library, Install, History. Friendly, readable design with light and dark modes.
- README with setup, features, stack and limitations.
- Only if everything above works: warn when a pip change would break the requirements of an installed package.

SECURITY
- Use a fixed list of backend actions. Never accept raw commands from the frontend.
- Use subprocess argument lists with shell=False. If a .cmd launcher needs cmd.exe, strictly validate every argument first.
- Validate names against PyPI and npm naming rules. Reject flags, URLs, paths and shell characters.
- Require a random per-session token on every state-changing request, and check the Origin and Host headers.
- Allow only one install or uninstall at a time.

TESTS
Mock all package-manager commands. Test the scanners, one scanner failing, name validation, import matching, notes surviving a rescan, the compatibility check and blocked removals.

DONE WHEN
I can double-click start.bat, see my real languages and packages, accept or edit a suggested reason, check and install a small package, see it in History, and safely remove it, without typing a command.

Start with Phase 1A only. First check which languages this PC has, give me a short plan, then build it.
