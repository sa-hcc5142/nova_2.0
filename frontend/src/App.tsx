import { useCallback, useEffect, useMemo, useState } from 'react';
import { BrowserRouter, Link, Route, Routes } from 'react-router-dom';
import Layout from './components/layout/Layout';
import Library from './Library';
import Install from './Install';
import {
  AlertTriangle,
  Braces,
  Check,
  CheckCircle2,
  CircleDashed,
  Code2,
  Command,
  Cpu,
  Database,
  GitBranch,
  Layers3,
  LoaderCircle,
  RefreshCw,
  Terminal,
  X,
} from 'lucide-react';

type LanguageStatus = 'installed' | 'not_installed' | 'error';
type Language = {
  id: string;
  name: string;
  status: LanguageStatus;
  version: string | null;
  detail: string | null;
};
type LanguageResponse = { languages: Language[] };

const languageIcons = [Code2, Terminal, Cpu, Database, Layers3, Braces, Command, CircleDashed, GitBranch];

function HomePage() {
  const [languages, setLanguages] = useState<Language[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastScanned, setLastScanned] = useState<Date | null>(null);

  const scan = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await fetch('/api/languages', { headers: { Accept: 'application/json' } });
      if (!response.ok) throw new Error(`The language scan returned HTTP ${response.status}.`);
      const payload = (await response.json()) as LanguageResponse;
      if (!payload || !Array.isArray(payload.languages)) {
        throw new Error('The language scan returned an unexpected response.');
      }
      setLanguages(payload.languages);
      setLastScanned(new Date());
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not reach the local DevShelf service.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void scan();
  }, [scan]);

  const installedCount = useMemo(
    () => languages.filter((language) => language.status === 'installed').length,
    [languages],
  );
  const errorCount = useMemo(
    () => languages.filter((language) => language.status === 'error').length,
    [languages],
  );
  

  return (
    <div className="min-h-screen bg-background text-foreground selection:bg-accent selection:text-on-accent">
      <header className="topbar">
        <div className="topbar-inner">
          <a className="brand" href="#home" aria-label="DevShelf home">
            <span className="brand-mark"><Layers3 size={18} strokeWidth={2.2} /></span>
            <span>dev<span className="brand-light">shelf</span></span>
            <span className="brand-version">LOCAL</span>
          </a>
          <div className="topbar-right">
            <nav aria-label="Main navigation" style={{ display: 'flex', alignItems: 'center', gap: '14px', marginRight: '4px' }}>
              <Link to="/" aria-current="page" style={{ color: 'var(--color-accent)', fontSize: '11px', textDecoration: 'none' }}>Home</Link>
              <Link to="/library" style={{ color: 'var(--color-muted-fg)', fontSize: '11px', textDecoration: 'none' }}>Library</Link>
              <Link to="/install" style={{ color: 'var(--color-muted-fg)', fontSize: '11px', textDecoration: 'none' }}>Install</Link>
            </nav>
            <span className="local-indicator"><span className="pulse-dot" /> LOCAL ENVIRONMENT</span>
            
          </div>
        </div>
      </header>

      <main id="home" className="page-shell">
        <section className="intro">
          <div className="eyebrow"><span className="eyebrow-line" /> DEVELOPER ENVIRONMENT <span className="eyebrow-slash">/</span> OVERVIEW</div>
          <div className="intro-row">
            <div>
              <h1>Your tools,<br className="mobile-break" /> <span>in one place.</span></h1>
              <p className="intro-copy">A live look at the languages and tools available on this machine.</p>
            </div>
            <button className="rescan-button" onClick={() => void scan()} disabled={loading}>
              {loading ? <LoaderCircle className="spin" size={16} /> : <RefreshCw size={16} />}
              <span>{loading ? 'Scanning' : 'Rescan'}</span>
            </button>
          </div>
        </section>

        <section className="overview-grid" aria-label="Scan summary">
          <div className="summary-card installed-summary">
            <div className="summary-top"><span className="summary-label">INSTALLED</span><span className="summary-icon"><Check size={16} /></span></div>
            <div className="summary-value-row">
              <span className="summary-value">{loading && languages.length === 0 ? '—' : installedCount}</span>
              <span className="summary-total">of {languages.length} installed</span>
            </div>
            <div className="meter-track"><span style={{ width: `${languages.length ? (installedCount / languages.length) * 100 : 0}%` }} /></div>
            <div className="summary-foot"><span>{languages.length ? `${Math.round((installedCount / languages.length) * 100)}% of tracked tools` : 'Waiting for first scan'}</span></div>
          </div>
          <div className="summary-card scan-summary">
            <div className="summary-top"><span className="summary-label">SCAN STATUS</span><span className="scan-live"><span className={loading ? 'pulse-dot amber' : 'pulse-dot'} />{loading ? 'IN PROGRESS' : error ? 'NEEDS ATTENTION' : 'UP TO DATE'}</span></div>
            <div className="scan-status-value">{loading ? 'Checking your setup' : error ? 'Scan unavailable' : errorCount > 0 ? `${errorCount} check${errorCount === 1 ? '' : 's'} failed` : 'Everything accounted for'}</div>
            <div className="summary-foot scan-foot"><span>{lastScanned ? `Last checked ${lastScanned.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}` : 'Local checks run in the background'}</span></div>
          </div>
        </section>

        {error && (
          <div className="error-banner" role="alert">
            <AlertTriangle size={18} />
            <div><strong>Couldn’t load your environment</strong><p>{error} Make sure the DevShelf backend is running, then try again.</p></div>
            <button className="error-dismiss" onClick={() => setError(null)} aria-label="Dismiss error"><X size={17} /></button>
          </div>
        )}

        <section className="inventory-section" aria-labelledby="inventory-heading">
          <div className="section-heading">
            <div>
              <div className="eyebrow small-eyebrow"><span className="eyebrow-line" /> YOUR STACK</div>
              <h2 id="inventory-heading">Language inventory <span className="count-chip">{languages.length || '—'}</span></h2>
            </div>
            <div className="section-meta"><span className="legend-dot installed-dot" /> Installed <span className="legend-dot absent-dot" /> Not installed <span className="legend-dot issue-dot" /> Check needed</div>
          </div>

          {loading && languages.length === 0 ? (
            <div className="loading-panel" aria-live="polite">
              <div className="loading-mark"><LoaderCircle className="spin" size={22} /></div>
              <div><strong>Taking a look around</strong><p>Checking the tools available on your machine…</p></div>
              <div className="loading-skeletons"><i /><i /><i /><i /></div>
            </div>
          ) : !error && languages.length === 0 ? (
            <div className="empty-panel"><CircleDashed size={24} /><strong>No languages returned</strong><p>Run another scan to check your local environment.</p></div>
          ) : (
            <div className="language-grid">
              {languages.map((language, index) => {
                const Icon = languageIcons[index % languageIcons.length];
                const installed = language.status === 'installed';
                const hasError = language.status === 'error';
                return (
                  <article className={`language-card ${installed ? 'is-installed' : ''} ${hasError ? 'has-error' : ''}`} key={language.id}>
                    <div className="card-topline"><span className={`card-icon ${installed ? 'icon-installed' : hasError ? 'icon-error' : ''}`}><Icon size={18} strokeWidth={1.8} /></span><span className={`status-pill ${installed ? 'status-installed' : hasError ? 'status-error' : 'status-absent'}`}><span />{installed ? 'Installed' : hasError ? 'Check needed' : 'Not installed'}</span></div>
                    <div className="language-name-row"><h3>{language.name}</h3>{installed && <CheckCircle2 className="card-check" size={17} />}</div>
                    <div className={`language-version ${installed ? '' : 'version-muted'}`}>{installed ? language.version || 'Version detected' : hasError ? 'Unable to verify' : 'No version found'}</div>
                    <div className="card-bottom"><span className="tool-id">{language.id}</span></div>
                    {hasError && language.detail && <p className="detail-note">{language.detail}</p>}
                  </article>
                );
              })}
            </div>
          )}
        </section>

        <footer className="page-footer">
          <span><span className="footer-mark"><Layers3 size={13} /></span> DEV<span>SHELF</span> <b>·</b> A little more clarity for your setup.</span>
          <span className="footer-right">{errorCount > 0 && !loading ? `${errorCount} CHECK${errorCount > 1 ? 'S' : ''} NEEDED` : 'YOUR MACHINE. YOUR TOOLS.'}</span>
        </footer>
      </main>
    </div>
  );
}



function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<HomePage />} />
          <Route path="/library" element={<Library />} />
          <Route path="/install" element={<Install />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;
