import { FormEvent, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, ArrowDownToLine, CheckCircle2, LoaderCircle, Search } from 'lucide-react';

type CheckResult = {
  check_id: string;
  status: 'Looks compatible' | 'Check these changes' | 'Not compatible' | 'Could not check';
  message: string;
  package?: string;
  environment?: string;
  description?: string;
  latest_version?: string;
  requires_python?: string | null;
  link?: string;
  python_version?: string;
  added?: Array<{ name: string; version: string }>;
  changed?: Array<{ name: string; old_version: string; new_version: string }>;
};

type EnvironmentResponse = { environments?: string[]; detail?: string };

const responseError = async (response: Response) => {
  const payload = await response.json().catch(() => null) as { detail?: string } | null;
  return payload?.detail || `The request failed (HTTP ${response.status}).`;
};

export default function Install() {
  const [name, setName] = useState('');
  const [environments, setEnvironments] = useState<string[]>([]);
  const [environment, setEnvironment] = useState('');
  const [loadingEnvironments, setLoadingEnvironments] = useState(true);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CheckResult | null>(null);

  useEffect(() => {
    let active = true;
    fetch('/api/environments', { headers: { Accept: 'application/json' } })
      .then(async response => {
        const payload = await response.json().catch(() => null) as EnvironmentResponse | null;
        if (!response.ok) throw new Error(payload?.detail || `Could not load Python environments (HTTP ${response.status}).`);
        if (active) {
          const available = payload?.environments || [];
          setEnvironments(available);
          setEnvironment(available[0] || '');
        }
      })
      .catch(cause => {
        if (active) setError(cause instanceof Error ? cause.message : 'Could not load Python environments.');
      })
      .finally(() => { if (active) setLoadingEnvironments(false); });
    return () => { active = false; };
  }, []);

  const runCheck = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const packageName = name.trim();
    if (!packageName) {
      setError('Enter a PyPI package name to check.');
      setResult(null);
      return;
    }

    setChecking(true);
    setError(null);
    setResult(null);
    try {
      const sessionResponse = await fetch('/api/session', { headers: { Accept: 'application/json' } });
      const session = await sessionResponse.json().catch(() => null) as { token?: string; detail?: string } | null;
      if (!sessionResponse.ok || !session?.token) {
        throw new Error(session?.detail || `Could not start a local session (HTTP ${sessionResponse.status}).`);
      }

      const response = await fetch('/api/check', {
        method: 'POST',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
          'X-DevShelf-Token': session.token,
        },
        body: JSON.stringify({ name: packageName, environment: environment || undefined }),
      });
      if (!response.ok) throw new Error(await responseError(response));
      setResult(await response.json() as CheckResult);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not check this package.');
    } finally {
      setChecking(false);
    }
  };

  const resultTone = result?.status === 'Looks compatible'
    ? 'status-installed'
    : result?.status === 'Not compatible' || result?.status === 'Could not check'
      ? 'status-error'
      : '';

  return (
    <div className="page-shell">
      <nav aria-label="Main navigation" style={{ display: 'flex', gap: '14px', marginBottom: '16px' }}>
        <Link to="/" style={{ color: 'var(--color-muted-fg)', fontSize: '11px', textDecoration: 'none' }}>Home</Link>
        <Link to="/library" style={{ color: 'var(--color-muted-fg)', fontSize: '11px', textDecoration: 'none' }}>Library</Link>
        <Link to="/install" aria-current="page" style={{ color: 'var(--color-accent)', fontSize: '11px', textDecoration: 'none' }}>Install</Link>
      </nav>
      <section className="intro">
        <div className="eyebrow"><span className="eyebrow-line" /> PACKAGE TOOLS <span className="eyebrow-slash">/</span> CHECK</div>
        <div className="intro-row">
          <div>
            <h1>Check a package<span>.</span></h1>
            <p className="intro-copy">Review PyPI details and compatibility before making any changes.</p>
          </div>
        </div>
      </section>

      <section className="summary-card" aria-labelledby="check-heading">
        <div className="summary-top">
          <span className="summary-label">PIP COMPATIBILITY</span>
          <span className="summary-icon"><Search size={16} /></span>
        </div>
        <h2 id="check-heading">Look up a package</h2>
        <p className="intro-copy">DevShelf checks the latest PyPI release against a scanned global Python environment. This does not install or change anything.</p>
        <form onSubmit={runCheck} style={{ display: 'flex', flexWrap: 'wrap', gap: 10, marginTop: 18 }}>
          <label htmlFor="package-name" className="summary-label" style={{ width: '100%' }}>PYPI PACKAGE NAME</label>
          <input
            id="package-name"
            name="package"
            autoComplete="off"
            maxLength={214}
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="e.g. requests"
            disabled={checking}
            style={{ flex: '1 1 250px', minWidth: 0, height: 40, padding: '0 12px', color: 'var(--color-fg)', background: 'var(--color-bg)', border: '1px solid var(--color-border)', borderRadius: 7 }}
          />
          <label htmlFor="python-environment" className="summary-label" style={{ width: '100%', marginTop: 8 }}>SCANNED PYTHON ENVIRONMENT</label>
          <select
            id="python-environment"
            value={environment}
            onChange={(event) => setEnvironment(event.target.value)}
            disabled={checking || loadingEnvironments || environments.length === 0}
            style={{ flex: '1 1 250px', minWidth: 0, height: 40, padding: '0 12px', color: 'var(--color-fg)', background: 'var(--color-bg)', border: '1px solid var(--color-border)', borderRadius: 7 }}
          >
            {environments.length === 0 && <option value="">{loadingEnvironments ? 'Loading environments…' : 'No scanned environments available'}</option>}
            {environments.map((path) => <option key={path} value={path}>{path}</option>)}
          </select>
          <button className="rescan-button" type="submit" disabled={checking || loadingEnvironments || !environment || !name.trim()}>
            {checking ? <LoaderCircle className="spin" size={16} /> : <Search size={16} />}
            <span>{checking ? 'Checking' : 'Check package'}</span>
          </button>
        </form>
      </section>

      {error && (
        <div className="error-banner" role="alert" style={{ margin: '16px 0 0' }}>
          <AlertTriangle size={18} />
          <div><strong>Couldn’t check this package</strong><p>{error}</p></div>
        </div>
      )}

      {result && (
        <section className="inventory-section" aria-live="polite" style={{ marginTop: 24 }}>
          <div className="summary-card">
            <div className="summary-top">
              <span className="summary-label">COMPATIBILITY RESULT</span>
              <span className={`status-pill ${resultTone}`}><span />{result.status}</span>
            </div>
            <h2>{result.package || name.trim()} {result.latest_version ? <span className="count-chip">{result.latest_version}</span> : null}</h2>
            <p className="intro-copy">{result.message}</p>
            {result.description && <p className="detail-note" style={{ fontSize: 12, marginTop: 14 }}>{result.description}</p>}
            <div className="section-meta" style={{ marginTop: 14 }}>
              {result.environment && <span>Python environment: {result.environment}</span>}
              {result.python_version && <span> · Python {result.python_version}</span>}
              {result.requires_python && <span> · Requires Python {result.requires_python}</span>}
              {result.link && <a href={result.link} target="_blank" rel="noreferrer" style={{ color: 'var(--color-accent)', display: 'inline-flex', alignItems: 'center', gap: 5 }}>PyPI details <ArrowDownToLine size={13} /></a>}
            </div>
          </div>

          {result.added && result.added.length > 0 && (
            <div className="summary-card" style={{ marginTop: 12 }}>
              <div className="summary-top"><span className="summary-label">WOULD BE ADDED</span><span className="summary-icon"><CheckCircle2 size={16} /></span></div>
              <ul style={{ margin: '14px 0 0', paddingLeft: 20, color: 'var(--color-fg)', fontSize: 12, lineHeight: 1.9 }}>
                {result.added.map((item) => <li key={`${item.name}@${item.version}`}>{item.name} <span className="tool-id">{item.version}</span></li>)}
              </ul>
            </div>
          )}

          {result.changed && result.changed.length > 0 && (
            <div className="summary-card" style={{ marginTop: 12, borderColor: 'color-mix(in srgb, var(--color-destructive) 45%, var(--color-border))' }}>
              <div className="summary-top"><span className="summary-label">WOULD CHANGE</span><span className="status-pill status-error"><span />Review carefully</span></div>
              <ul style={{ margin: '14px 0 0', paddingLeft: 20, color: 'var(--color-fg)', fontSize: 12, lineHeight: 1.9 }}>
                {result.changed.map((item) => <li key={item.name}>{item.name}: {item.old_version} → {item.new_version}</li>)}
              </ul>
            </div>
          )}
        </section>
      )}

      <footer className="page-footer"><span>DEV<span>SHELF</span> <b>·</b> Review first. Decide later.</span><span className="footer-right">NO CHANGES MADE BY THIS CHECK</span></footer>
    </div>
  );
}
