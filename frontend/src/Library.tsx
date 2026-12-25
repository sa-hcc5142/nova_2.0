import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, ExternalLink, Layers3, LoaderCircle, Search, X } from 'lucide-react';

type PackageSuggestion = {
  text: string;
  evidence: string | null;
  confidence: 'High' | 'Low' | null;
};

type PackageRecord = {
  name: string;
  version: string | null;
  manager: string;
  environment: string;
  description: string | null;
  docs_url?: string | null;
  location?: string | null;
  required_by: string[];
  used_in?: Array<{ name: string; files: number; paths: string[] }>;
  note?: string | null;
  suggestion?: PackageSuggestion | null;
};

type PackagesResponse = { packages: PackageRecord[] };
type ProjectRecord = {
  name: string;
  path: string;
  python_files_read: number;
  warnings: string[];
  missing_imports: string[];
};
type ProjectsResponse = { projects: ProjectRecord[] };
type ManagerFilter = 'all' | 'npm' | 'pip';
type NoteRequest = Pick<PackageRecord, 'manager' | 'environment' | 'name'> & { note: string };

const packageKey = (item: PackageRecord) => `${item.manager}:${item.environment}:${item.name}`;
const firstSentence = (text: string) => text.trim().match(/^.*?[.!?](?:\s|$)/)?.[0].trim() || text.trim();

export default function Library() {
  const [packages, setPackages] = useState<PackageRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [manager, setManager] = useState<ManagerFilter>('all');
  const [selectedPackage, setSelectedPackage] = useState<PackageRecord | null>(null);
  const [dismissedSuggestions, setDismissedSuggestions] = useState<Set<string>>(new Set());
  const [editingNote, setEditingNote] = useState(false);
  const [draftNote, setDraftNote] = useState('');
  const [savingNote, setSavingNote] = useState(false);
  const [noteMessage, setNoteMessage] = useState<string | null>(null);
  const [noteError, setNoteError] = useState<string | null>(null);
  const [sessionToken, setSessionToken] = useState<string | null>(null);
  const [projects, setProjects] = useState<ProjectRecord[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<string | null>(null);
  const [projectPath, setProjectPath] = useState('');
  const [projectActionPath, setProjectActionPath] = useState<string | null>(null);

  const loadPackages = async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch('/api/packages', { headers: { Accept: 'application/json' } });
      if (!response.ok) throw new Error(`The package scan returned HTTP ${response.status}.`);
      const payload = (await response.json()) as PackagesResponse;
      if (!payload || !Array.isArray(payload.packages)) {
        throw new Error('The package scan returned an unexpected response.');
      }
      setPackages(payload.packages);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not reach the local DevShelf service.');
    } finally {
      setLoading(false);
    }
  };

  const loadProjects = async () => {
    setProjectsLoading(true);
    setProjectsError(null);
    try {
      const response = await fetch('/api/projects', { headers: { Accept: 'application/json' } });
      if (!response.ok) throw new Error(await responseError(response));
      const payload = (await response.json()) as ProjectsResponse;
      if (!payload || !Array.isArray(payload.projects)) {
        throw new Error('The saved projects response was unexpected.');
      }
      setProjects(payload.projects);
    } catch (cause) {
      setProjectsError(cause instanceof Error ? cause.message : 'Could not load saved projects.');
    } finally {
      setProjectsLoading(false);
    }
  };

  useEffect(() => {
    void loadPackages();
    void loadProjects();
  }, []);

  const changeProject = async (method: 'POST' | 'DELETE', path: string) => {
    const normalizedPath = path.trim();
    if (!normalizedPath) {
      setProjectsError('Enter a folder path first.');
      return;
    }
    setProjectActionPath(normalizedPath);
    setProjectsError(null);
    try {
      const token = await ensureSessionToken();
      const response = await fetch('/api/projects', {
        method,
        headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-DevShelf-Token': token },
        body: JSON.stringify({ path: normalizedPath }),
      });
      if (!response.ok) throw new Error(await responseError(response));
      if (method === 'POST') setProjectPath('');
      await Promise.all([loadProjects(), loadPackages()]);
    } catch (cause) {
      setProjectsError(cause instanceof Error ? cause.message : 'Could not update saved projects.');
    } finally {
      setProjectActionPath(null);
    }
  };

  useEffect(() => {
    if (!selectedPackage) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') closeDetails();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [selectedPackage]);

  const closeDetails = () => {
    setSelectedPackage(null);
    setEditingNote(false);
    setDraftNote('');
    setNoteMessage(null);
    setNoteError(null);
  };

  const openDetails = (item: PackageRecord) => {
    setSelectedPackage(item);
    setEditingNote(false);
    setDraftNote(item.note || '');
    setNoteMessage(null);
    setNoteError(null);
  };

  const ensureSessionToken = async () => {
    if (sessionToken) return sessionToken;
    const response = await fetch('/api/session', { headers: { Accept: 'application/json' } });
    const payload = await response.json().catch(() => null) as { token?: string; detail?: string } | null;
    if (!response.ok || !payload?.token) {
      throw new Error(payload?.detail || `Could not start a local session (HTTP ${response.status}).`);
    }
    setSessionToken(payload.token);
    return payload.token;
  };

  const responseError = async (response: Response) => {
    const payload = await response.json().catch(() => null) as { detail?: string } | null;
    return payload?.detail || `The request failed (HTTP ${response.status}).`;
  };

  const savePackageNote = async (note: string) => {
    if (!selectedPackage) return;
    setSavingNote(true);
    setNoteMessage(null);
    setNoteError(null);
    try {
      const token = await ensureSessionToken();
      const body: NoteRequest = {
        manager: selectedPackage.manager,
        environment: selectedPackage.environment,
        name: selectedPackage.name,
        note: note.slice(0, 500),
      };
      const response = await fetch('/api/notes', {
        method: 'PUT',
        headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-DevShelf-Token': token },
        body: JSON.stringify(body),
      });
      if (!response.ok) throw new Error(await responseError(response));
      setPackages((current) => current.map((item) => packageKey(item) === packageKey(selectedPackage) ? { ...item, note: body.note } : item));
      setSelectedPackage((current) => current ? { ...current, note: body.note } : current);
      setDraftNote(body.note);
      setEditingNote(false);
      setNoteMessage('Note saved.');
    } catch (cause) {
      setNoteError(cause instanceof Error ? cause.message : 'Could not save this note.');
    } finally {
      setSavingNote(false);
    }
  };

  const deletePackageNote = async () => {
    if (!selectedPackage) return;
    setSavingNote(true);
    setNoteMessage(null);
    setNoteError(null);
    try {
      const token = await ensureSessionToken();
      const body: Omit<NoteRequest, 'note'> = {
        manager: selectedPackage.manager,
        environment: selectedPackage.environment,
        name: selectedPackage.name,
      };
      const response = await fetch('/api/notes', {
        method: 'DELETE',
        headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-DevShelf-Token': token },
        body: JSON.stringify(body),
      });
      if (!response.ok) throw new Error(await responseError(response));
      setPackages((current) => current.map((item) => packageKey(item) === packageKey(selectedPackage) ? { ...item, note: null } : item));
      setSelectedPackage((current) => current ? { ...current, note: null } : current);
      setDraftNote('');
      setNoteMessage('Note deleted.');
    } catch (cause) {
      setNoteError(cause instanceof Error ? cause.message : 'Could not delete this note.');
    } finally {
      setSavingNote(false);
    }
  };

  const npmCount = useMemo(() => packages.filter((item) => item.manager.toLowerCase() === 'npm').length, [packages]);
  const visiblePackages = useMemo(() => {
    const query = search.trim().toLowerCase();
    return packages
      .filter((item) => manager === 'all' || item.manager.toLowerCase() === manager)
      .filter((item) => !query || [item.name, item.version, item.manager, item.environment, item.description, ...(item.required_by || [])]
        .some((value) => value?.toLowerCase().includes(query)))
      .sort((left, right) => left.name.localeCompare(right.name, undefined, { sensitivity: 'base' }));
  }, [packages, manager, search]);

  const tableStyle = { width: '100%', borderCollapse: 'collapse' as const, minWidth: '780px' };
  const headerCellStyle = { padding: '12px 14px', textAlign: 'left' as const, color: 'var(--color-muted-fg)', fontSize: '9px', fontWeight: 600, letterSpacing: '1px', textTransform: 'uppercase' as const, borderBottom: '1px solid color-mix(in srgb, var(--color-border) 52%, transparent)' };
  const cellStyle = { padding: '13px 14px', textAlign: 'left' as const, verticalAlign: 'top' as const, fontSize: '11px', borderBottom: '1px solid color-mix(in srgb, var(--color-border) 27%, transparent)' };

  const suggestionText = selectedPackage?.suggestion?.text ? firstSentence(selectedPackage.suggestion.text) : null;
  const evidence = selectedPackage?.suggestion?.evidence?.trim() || '';
  const showEvidence = Boolean(evidence && suggestionText && !suggestionText.toLowerCase().includes(evidence.toLowerCase()));
  const selectedKey = selectedPackage ? packageKey(selectedPackage) : '';
  const suggestionDismissed = selectedKey ? dismissedSuggestions.has(selectedKey) : false;

  return (
    <div className="min-h-screen bg-background text-foreground selection:bg-accent selection:text-on-accent">
      <header className="topbar">
        <div className="topbar-inner">
          <Link className="brand" to="/" aria-label="DevShelf home">
            <span className="brand-mark"><Layers3 size={18} strokeWidth={2.2} /></span>
            <span>dev<span className="brand-light">shelf</span></span>
            <span className="brand-version">LOCAL</span>
          </Link>
          <div className="topbar-right">
            <nav aria-label="Main navigation" style={{ display: 'flex', alignItems: 'center', gap: '14px', marginRight: '4px' }}>
              <Link to="/" style={{ color: 'var(--color-muted-fg)', fontSize: '11px', textDecoration: 'none' }}>Home</Link>
              <Link to="/library" aria-current="page" style={{ color: 'var(--color-accent)', fontSize: '11px', textDecoration: 'none' }}>Library</Link>
              <Link to="/install" style={{ color: 'var(--color-muted-fg)', fontSize: '11px', textDecoration: 'none' }}>Install</Link>
            </nav>
            <span className="local-indicator"><span className="pulse-dot" /> LOCAL ENVIRONMENT</span>
          </div>
        </div>
      </header>

      <main className="page-shell">
        <section className="intro">
          <div className="eyebrow"><span className="eyebrow-line" /> DEVELOPER ENVIRONMENT <span className="eyebrow-slash">/</span> LIBRARY</div>
          <div className="intro-row">
            <div>
              <h1>Package <span>library.</span></h1>
              <p className="intro-copy">Installed packages across your global package managers.</p>
            </div>
          </div>
        </section>

        <section className="inventory-section" aria-labelledby="packages-heading">
          <div className="section-heading">
            <div>
              <div className="eyebrow small-eyebrow"><span className="eyebrow-line" /> INSTALLED PACKAGES</div>
              <h2 id="packages-heading">Package inventory <span className="count-chip">{loading ? '—' : packages.length}</span></h2>
            </div>
            <div className="section-meta">{loading ? 'Loading packages' : `${visiblePackages.length} shown · ${packages.length} total`}</div>
          </div>

          <section className="summary-card" aria-labelledby="my-projects-heading" style={{ minHeight: 0, marginBottom: '14px', padding: '13px 14px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: '12px', flexWrap: 'wrap', marginBottom: '5px' }}>
              <h3 id="my-projects-heading" style={{ margin: 0, fontSize: '13px' }}>My projects</h3>
              <span style={{ color: 'var(--color-muted-fg)', fontSize: '10px' }}>DevShelf only reads these folders. It never changes or runs your files.</span>
            </div>
            <form onSubmit={(event) => { event.preventDefault(); void changeProject('POST', projectPath); }} style={{ display: 'flex', gap: '8px', marginTop: '10px' }}>
              <input
                aria-label="Folder path"
                type="text"
                value={projectPath}
                onChange={(event) => setProjectPath(event.target.value)}
                placeholder="Paste a folder path…"
                style={{ flex: '1 1 220px', minWidth: 0, padding: '8px 9px', border: '1px solid color-mix(in srgb, var(--color-border) 65%, transparent)', borderRadius: '6px', background: 'var(--color-bg)', color: 'var(--color-fg)', font: 'inherit', fontSize: '11px' }}
              />
              <button type="submit" disabled={projectActionPath !== null} style={primaryButtonStyle}>{projectActionPath === projectPath.trim() ? 'Adding…' : 'Add folder'}</button>
            </form>
            {projectsLoading ? (
              <p role="status" style={{ margin: '10px 0 0', color: 'var(--color-muted-fg)', fontSize: '11px' }}>Loading saved projects…</p>
            ) : projects.length > 0 ? (
              <ul style={{ listStyle: 'none', padding: 0, margin: '10px 0 0', display: 'grid', gap: '8px' }}>
                {projects.map((project) => (
                  <li key={project.path} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '12px', paddingTop: '8px', borderTop: '1px solid color-mix(in srgb, var(--color-border) 35%, transparent)' }}>
                    <div style={{ minWidth: 0, fontSize: '11px' }}>
                      <strong style={{ display: 'block', overflowWrap: 'anywhere' }}>{project.name}</strong>
                      <span style={{ color: 'var(--color-muted-fg)' }}>{project.python_files_read} Python {project.python_files_read === 1 ? 'file' : 'files'} read</span>
                      {project.missing_imports?.length > 0 && <p style={{ margin: '4px 0 0', color: 'var(--color-muted-fg)', overflowWrap: 'anywhere' }}>Imported but not installed: {project.missing_imports.join(', ')}</p>}
                      {project.warnings?.map((warning) => <p key={warning} style={{ margin: '4px 0 0', color: 'var(--color-destructive)', overflowWrap: 'anywhere' }}>Warning: {warning}</p>)}
                    </div>
                    <button type="button" disabled={projectActionPath !== null} onClick={() => void changeProject('DELETE', project.path)} style={dangerButtonStyle}>{projectActionPath === project.path ? 'Removing…' : 'Remove'}</button>
                  </li>
                ))}
              </ul>
            ) : <p style={{ margin: '9px 0 0', color: 'var(--color-muted-fg)', fontSize: '11px' }}>No folders saved yet.</p>}
            {projectsError && <p role="alert" style={{ margin: '8px 0 0', color: 'var(--color-destructive)', fontSize: '11px', overflowWrap: 'anywhere' }}>Couldn’t update projects: {projectsError}</p>}
          </section>

          <div className="summary-card" style={{ minHeight: 0, marginBottom: '14px', padding: '12px', display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
            <label style={{ display: 'flex', alignItems: 'center', gap: '8px', flex: '1 1 240px', minWidth: 0, color: 'var(--color-muted-fg)' }}>
              <Search size={15} aria-hidden="true" />
              <input
                aria-label="Search packages"
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search packages…"
                style={{ width: '100%', minWidth: 0, padding: '8px 9px', border: '1px solid color-mix(in srgb, var(--color-border) 65%, transparent)', borderRadius: '6px', background: 'var(--color-bg)', color: 'var(--color-fg)', font: 'inherit', fontSize: '11px' }}
              />
            </label>
            <label style={{ display: 'flex', alignItems: 'center', gap: '9px', color: 'var(--color-muted-fg)', fontSize: '10px' }}>
              Manager
              <select
                aria-label="Filter by manager"
                value={manager}
                onChange={(event) => setManager(event.target.value as ManagerFilter)}
                style={{ padding: '8px 25px 8px 9px', border: '1px solid color-mix(in srgb, var(--color-border) 65%, transparent)', borderRadius: '6px', background: 'var(--color-bg)', color: 'var(--color-fg)', font: 'inherit', fontSize: '11px' }}
              >
                <option value="all">All managers</option>
                <option value="npm">npm</option>
                <option value="pip">pip</option>
              </select>
            </label>
          </div>

          {loading ? (
            <div className="loading-panel" aria-live="polite">
              <div className="loading-mark"><LoaderCircle className="spin" size={22} /></div>
              <div><strong>Loading packages</strong><p>Checking your global package managers…</p></div>
            </div>
          ) : error ? (
            <div className="error-banner" role="alert">
              <AlertTriangle size={18} />
              <div><strong>Couldn’t load your packages</strong><p>{error} Make sure the DevShelf backend is running.</p></div>
            </div>
          ) : visiblePackages.length === 0 && manager === 'npm' && npmCount === 0 ? (
            <div className="empty-panel"><strong>No global npm packages found</strong></div>
          ) : visiblePackages.length === 0 && packages.length === 0 && npmCount === 0 ? (
            <div className="empty-panel"><strong>No global npm packages found</strong></div>
          ) : visiblePackages.length === 0 ? (
            <div className="empty-panel"><strong>No packages match your search</strong><p>Try a different name or manager.</p></div>
          ) : (
            <div className="summary-card" style={{ minHeight: 0, padding: 0, overflowX: 'auto' }}>
              <table style={tableStyle}>
                <thead>
                  <tr>
                    <th scope="col" style={headerCellStyle}>Name</th>
                    <th scope="col" style={headerCellStyle}>Version</th>
                    <th scope="col" style={headerCellStyle}>Manager</th>
                    <th scope="col" style={headerCellStyle}>Environment</th>
                    <th scope="col" style={headerCellStyle}>Short description</th>
                    <th scope="col" style={headerCellStyle}>Needed by</th>
                  </tr>
                </thead>
                <tbody>
                  {visiblePackages.map((item) => (
                    <tr
                      key={packageKey(item)}
                      onClick={() => openDetails(item)}
                      onKeyDown={(event) => {
                        if (event.key === 'Enter' || event.key === ' ') {
                          event.preventDefault();
                          openDetails(item);
                        }
                      }}
                      tabIndex={0}
                      role="button"
                      aria-label={`Show details for ${item.name}`}
                      style={{ cursor: 'pointer' }}
                    >
                      <td style={{ ...cellStyle, color: 'var(--color-fg)', fontWeight: 500 }}>
                        {item.name}{item.note?.trim() && <span style={{ marginLeft: '7px', padding: '2px 5px', borderRadius: '99px', background: 'color-mix(in srgb, var(--color-accent) 13%, transparent)', color: 'var(--color-accent)', fontSize: '9px', fontWeight: 600, whiteSpace: 'nowrap' }}>My note</span>}
                      </td>
                      <td style={{ ...cellStyle, color: 'var(--color-muted-fg)', fontVariantNumeric: 'tabular-nums' }}>{item.version || '—'}</td>
                      <td style={cellStyle}><span className="status-pill status-installed">{item.manager}</span></td>
                      <td style={{ ...cellStyle, color: 'var(--color-muted-fg)' }}>{item.environment}</td>
                      <td style={{ ...cellStyle, color: 'var(--color-muted-fg)', maxWidth: '260px' }}>{item.description || '—'}</td>
                      <td style={{ ...cellStyle, color: 'var(--color-muted-fg)', maxWidth: '220px' }}>{item.required_by?.length ? item.required_by.join(', ') : '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <footer className="page-footer">
          <span><span className="footer-mark"><Layers3 size={13} /></span> DEV<span>SHELF</span> <b>·</b> A little more clarity for your setup.</span>
          <span className="footer-right">{loading ? 'SCANNING PACKAGES' : `${packages.length} PACKAGES FOUND`}</span>
        </footer>
      </main>

      {selectedPackage && (
        <div
          role="presentation"
          onMouseDown={(event) => { if (event.target === event.currentTarget) closeDetails(); }}
          style={{ position: 'fixed', inset: 0, zIndex: 50, background: 'color-mix(in srgb, var(--color-bg) 62%, transparent)', display: 'flex', justifyContent: 'flex-end' }}
        >
          <aside
            role="dialog"
            aria-modal="true"
            aria-labelledby="package-details-title"
            style={{ width: 'min(460px, 100vw)', height: '100%', overflowY: 'auto', background: 'var(--color-bg)', borderLeft: '1px solid var(--color-border)', boxShadow: '-18px 0 50px color-mix(in srgb, var(--color-bg) 60%, transparent)', padding: '24px', boxSizing: 'border-box' }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '16px', marginBottom: '24px' }}>
              <div>
                <div className="eyebrow small-eyebrow"><span className="eyebrow-line" /> PACKAGE DETAILS</div>
                <h2 id="package-details-title" style={{ margin: '10px 0 5px', overflowWrap: 'anywhere' }}>{selectedPackage.name}</h2>
                <div style={{ color: 'var(--color-muted-fg)', fontSize: '11px' }}>{selectedPackage.version || 'Version unavailable'} · {selectedPackage.manager}</div>
              </div>
              <button type="button" aria-label="Close package details" onClick={closeDetails} style={{ flex: '0 0 auto', display: 'grid', placeItems: 'center', width: '34px', height: '34px', border: '1px solid var(--color-border)', borderRadius: '6px', background: 'var(--color-bg)', color: 'var(--color-fg)', cursor: 'pointer' }}>
                <X size={16} />
              </button>
            </div>

            <div style={{ display: 'grid', gap: '18px' }}>
              <section>
                <h3 style={{ margin: '0 0 7px', fontSize: '11px', textTransform: 'uppercase', letterSpacing: '0.8px', color: 'var(--color-muted-fg)' }}>Description</h3>
                <p style={{ margin: 0, fontSize: '13px', lineHeight: 1.6 }}>{selectedPackage.description || 'No description available.'}</p>
              </section>
              <section>
                <h3 style={{ margin: '0 0 7px', fontSize: '11px', textTransform: 'uppercase', letterSpacing: '0.8px', color: 'var(--color-muted-fg)' }}>Documentation</h3>
                {selectedPackage.docs_url ? (
                  <a href={selectedPackage.docs_url} target="_blank" rel="noreferrer" style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', color: 'var(--color-accent)', fontSize: '12px', overflowWrap: 'anywhere' }}>
                    Open documentation <ExternalLink size={13} />
                  </a>
                ) : <p style={{ margin: 0, fontSize: '12px', color: 'var(--color-muted-fg)' }}>No documentation link available.</p>}
              </section>
              <section>
                <h3 style={{ margin: '0 0 7px', fontSize: '11px', textTransform: 'uppercase', letterSpacing: '0.8px', color: 'var(--color-muted-fg)' }}>Location</h3>
                <p style={{ margin: 0, fontSize: '12px', lineHeight: 1.5, overflowWrap: 'anywhere' }}>{selectedPackage.location || 'Location unavailable.'}</p>
              </section>
              <section>
                <h3 style={{ margin: '0 0 7px', fontSize: '11px', textTransform: 'uppercase', letterSpacing: '0.8px', color: 'var(--color-muted-fg)' }}>Used in</h3>
                {selectedPackage.used_in?.length ? (
                  <ul style={{ margin: 0, paddingLeft: '17px', display: 'grid', gap: '8px', fontSize: '12px', lineHeight: 1.5 }}>
                    {selectedPackage.used_in.map((usage) => (
                      <li key={usage.name}>
                        <strong>{usage.name}</strong>
                        <ul style={{ margin: '3px 0 0', paddingLeft: '17px', color: 'var(--color-muted-fg)' }}>
                          {usage.paths.map((path) => <li key={path} style={{ overflowWrap: 'anywhere' }}>{path}</li>)}
                        </ul>
                      </li>
                    ))}
                  </ul>
                ) : <p style={{ margin: 0, fontSize: '12px', color: 'var(--color-muted-fg)' }}>Not used by a saved project.</p>}
              </section>
              <section>
                <h3 style={{ margin: '0 0 7px', fontSize: '11px', textTransform: 'uppercase', letterSpacing: '0.8px', color: 'var(--color-muted-fg)' }}>Needed by</h3>
                <p style={{ margin: 0, fontSize: '12px', lineHeight: 1.5 }}>{selectedPackage.required_by?.length ? selectedPackage.required_by.join(', ') : 'No packages depend on this package.'}</p>
              </section>

              <section style={{ borderTop: '1px solid var(--color-border)', paddingTop: '18px' }} aria-labelledby="why-package-title">
                <h3 id="why-package-title" style={{ margin: '0 0 12px', fontSize: '14px' }}>Why do I have this?</h3>
                {selectedPackage.note != null ? (
                  <>
                    {editingNote ? (
                      <div>
                        <textarea
                          aria-label="Your package note"
                          value={draftNote}
                          onChange={(event) => setDraftNote(event.target.value.slice(0, 500))}
                          maxLength={500}
                          rows={5}
                          style={{ width: '100%', boxSizing: 'border-box', padding: '10px', border: '1px solid var(--color-border)', borderRadius: '6px', background: 'var(--color-bg)', color: 'var(--color-fg)', font: 'inherit', fontSize: '12px', lineHeight: 1.5, resize: 'vertical' }}
                        />
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '12px', marginTop: '7px', color: 'var(--color-muted-fg)', fontSize: '10px' }}>
                          <span>{draftNote.length}/500 characters</span>
                          <div style={{ display: 'flex', gap: '8px' }}>
                            <button type="button" disabled={savingNote} onClick={() => { setEditingNote(false); setDraftNote(selectedPackage.note || ''); }} style={secondaryButtonStyle}>Cancel</button>
                            <button type="button" disabled={savingNote} onClick={() => void savePackageNote(draftNote)} style={primaryButtonStyle}>{savingNote ? 'Saving…' : 'Save note'}</button>
                          </div>
                        </div>
                      </div>
                    ) : (
                      <>
                        <p style={{ margin: '0 0 12px', whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', fontSize: '12px', lineHeight: 1.6 }}>{selectedPackage.note}</p>
                        <div style={{ display: 'flex', gap: '8px' }}>
                          <button type="button" disabled={savingNote} onClick={() => { setDraftNote(selectedPackage.note || ''); setEditingNote(true); setNoteMessage(null); setNoteError(null); }} style={secondaryButtonStyle}>Edit</button>
                          <button type="button" disabled={savingNote} onClick={() => void deletePackageNote()} style={dangerButtonStyle}>{savingNote ? 'Deleting…' : 'Delete'}</button>
                        </div>
                      </>
                    )}
                  </>
                ) : suggestionDismissed ? (
                  <div style={{ color: 'var(--color-muted-fg)', fontSize: '12px' }}>
                    <p style={{ margin: '0 0 9px' }}>Suggestion dismissed for now.</p>
                    <button type="button" onClick={() => setDismissedSuggestions((current) => { const next = new Set(current); next.delete(selectedKey); return next; })} style={secondaryButtonStyle}>Show suggestion</button>
                  </div>
                ) : (
                  <>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '9px' }}>
                      <span style={{ padding: '3px 7px', borderRadius: '99px', background: selectedPackage.suggestion?.confidence === 'High' ? 'color-mix(in srgb, var(--color-accent) 16%, transparent)' : 'color-mix(in srgb, var(--color-muted-fg) 14%, transparent)', color: selectedPackage.suggestion?.confidence === 'High' ? 'var(--color-accent)' : 'var(--color-muted-fg)', fontSize: '10px', fontWeight: 600 }}>
                        {selectedPackage.suggestion?.confidence || 'Low'} confidence
                      </span>
                    </div>
                    <p style={{ margin: '0 0 8px', fontSize: '12px', lineHeight: 1.6 }}>{suggestionText || 'No suggestion available. Add your own note.'}</p>
                    {showEvidence && <p style={{ margin: '0 0 12px', color: 'var(--color-muted-fg)', fontSize: '11px', lineHeight: 1.5 }}>Evidence: {evidence}</p>}
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '8px' }}>
                      <button type="button" disabled={savingNote} onClick={() => void savePackageNote(suggestionText || selectedPackage.suggestion?.text || '')} style={primaryButtonStyle}>{savingNote ? 'Saving…' : 'Accept'}</button>
                      <button type="button" disabled={savingNote} onClick={() => { setDraftNote(suggestionText || selectedPackage.suggestion?.text || ''); setEditingNote(true); setNoteMessage(null); setNoteError(null); }} style={secondaryButtonStyle}>Edit</button>
                      <button type="button" disabled={savingNote} onClick={() => setDismissedSuggestions((current) => new Set(current).add(selectedKey))} style={secondaryButtonStyle}>Dismiss</button>
                    </div>
                    {editingNote && (
                      <div style={{ marginTop: '12px' }}>
                        <textarea
                          aria-label="Edit suggested package note"
                          value={draftNote}
                          onChange={(event) => setDraftNote(event.target.value.slice(0, 500))}
                          maxLength={500}
                          rows={5}
                          style={{ width: '100%', boxSizing: 'border-box', padding: '10px', border: '1px solid var(--color-border)', borderRadius: '6px', background: 'var(--color-bg)', color: 'var(--color-fg)', font: 'inherit', fontSize: '12px', lineHeight: 1.5, resize: 'vertical' }}
                        />
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '12px', marginTop: '7px', color: 'var(--color-muted-fg)', fontSize: '10px' }}>
                          <span>{draftNote.length}/500 characters</span>
                          <div style={{ display: 'flex', gap: '8px' }}>
                            <button type="button" disabled={savingNote} onClick={() => setEditingNote(false)} style={secondaryButtonStyle}>Cancel</button>
                            <button type="button" disabled={savingNote} onClick={() => void savePackageNote(draftNote)} style={primaryButtonStyle}>{savingNote ? 'Saving…' : 'Save note'}</button>
                          </div>
                        </div>
                      </div>
                    )}
                  </>
                )}
                {savingNote && <p role="status" style={{ margin: '12px 0 0', color: 'var(--color-muted-fg)', fontSize: '11px' }}>Saving your note…</p>}
                {noteMessage && <p role="status" style={{ margin: '12px 0 0', color: 'var(--color-accent)', fontSize: '11px' }}>{noteMessage}</p>}
                {noteError && <p role="alert" style={{ margin: '12px 0 0', color: 'var(--color-destructive)', fontSize: '11px' }}>Couldn’t save this change: {noteError}</p>}
              </section>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}

const primaryButtonStyle = { padding: '7px 11px', border: '1px solid var(--color-accent)', borderRadius: '5px', background: 'var(--color-accent)', color: 'var(--color-on-accent)', font: 'inherit', fontSize: '11px', fontWeight: 600, cursor: 'pointer' };
const secondaryButtonStyle = { padding: '7px 11px', border: '1px solid var(--color-border)', borderRadius: '5px', background: 'var(--color-bg)', color: 'var(--color-fg)', font: 'inherit', fontSize: '11px', cursor: 'pointer' };
const dangerButtonStyle = { ...secondaryButtonStyle, color: 'var(--color-destructive)' };
