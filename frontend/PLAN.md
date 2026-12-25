# Build Plan — DevShelf

## Objective
A local developer dashboard that displays the real language and tool scan from DevShelf's FastAPI backend. The Home page keeps missing runtimes calm and distinct from scanner errors, and allows a fresh scan on demand.

## Domain Tag
Domain Tag: Developer Tool / IDE

## Selected Design System
Domain Tag: Developer Tool / IDE
Color Palette: Option 1
Typography: Option 1
Rationale: Selected for Developer Tool / IDE from the curated design-system table.

## Design Aesthetic
Dark OLED — focused technical status dashboard with restrained green installed-state accents.

## Pages
- / — Home — live language inventory, installed count, rescan, loading, and error states

## Components
- None — this focused utility dashboard uses purpose-built components rather than marketing-site registry furniture.

## Sections
- Top Bar
- Installed Count
- Language Status Cards
- Footer

## File Structure
frontend/
  index.html
  package.json
  postcss.config.js
  tailwind.config.js
  tsconfig.json
  vite.config.ts
  src/
    App.tsx
    index.css
    main.tsx
