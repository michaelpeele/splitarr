import { useEffect, useState } from 'react';
import {
  api,
  type BackendArchivedFile,
  type BackendPaths,
  type BackendPlexStatus,
} from '../api/client';
import Icon from '../components/atoms/Icon';
import ShellCard from '../components/molecules/ShellCard';
import { useLibrary } from '../context/LibraryContext';

export default function Settings() {
  const {
    libraries,
    selectedLibraryId,
    selectedLibrary,
    roots,
    error,
    selectLibrary,
    syncLibrary,
    createLibrary,
    deleteLibrary,
    addRoot,
    deleteRoot,
  } = useLibrary();
  const [newLibrary, setNewLibrary] = useState('');
  const [newRoot, setNewRoot] = useState('');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [probeOnScan, setProbeOnScan] = useState(false);
  const [autoSplit, setAutoSplit] = useState(false);
  const [seasonThreshold, setSeasonThreshold] = useState(3);
  const [showThreshold, setShowThreshold] = useState(5);
  const [settingsReady, setSettingsReady] = useState(false);
  const [paths, setPaths] = useState<BackendPaths | null>(null);
  const [outputDraft, setOutputDraft] = useState('');
  const [outputError, setOutputError] = useState('');
  const [outputMode, setOutputMode] = useState<'source' | 'folder'>('source');
  const [archiveDraft, setArchiveDraft] = useState('');
  const [archiveRetention, setArchiveRetention] = useState(7);
  const [archiveOriginal, setArchiveOriginal] = useState(true);
  const [archive, setArchive] = useState<BackendArchivedFile[]>([]);
  const [plex, setPlex] = useState<BackendPlexStatus | null>(null);
  const [plexBusy, setPlexBusy] = useState(false);
  const [plexError, setPlexError] = useState('');

  useEffect(() => {
    let cancelled = false;
    api
      .getSettings()
      .then((settings) => {
        if (cancelled) return;
        const read = (key: string): unknown => {
          const raw: unknown = settings[key];
          return raw && typeof raw === 'object' && 'value' in raw
            ? (raw as { value: unknown }).value
            : raw;
        };
        setProbeOnScan(Boolean(read('probe_on_scan')));
        setAutoSplit(Boolean(read('auto_split')));
        const season = Number(read('season_auto_threshold'));
        const show = Number(read('show_auto_threshold'));
        if (Number.isFinite(season) && season > 0) setSeasonThreshold(season);
        if (Number.isFinite(show) && show > 0) setShowThreshold(show);
      })
      .catch(() => undefined)
      .finally(() => {
        if (!cancelled) setSettingsReady(true);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const loadPaths = async () => {
    const data = await api.getPaths();
    setPaths(data);
    setOutputDraft(data.output_folder);
    setOutputMode(data.output_mode === 'folder' ? 'folder' : 'source');
    setArchiveDraft(data.archive_folder ?? '');
    setArchiveRetention(data.archive_retention_days ?? 7);
    setArchiveOriginal(data.archive_original ?? true);
  };

  const loadPlex = async () => {
    const [status, rows] = await Promise.all([
      api.getPlexStatus(),
      api.getArchive().catch(() => [] as BackendArchivedFile[]),
    ]);
    setPlex(status);
    setArchive(rows);
  };

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      try {
        await loadPaths();
      } catch {
        // Settings stay at their defaults when the API is unreachable.
      }
      if (!cancelled) await loadPlex().catch(() => undefined);
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const saveOutputFolder = () => {
    if (busy) return;
    setOutputError('');
    void run(async () => {
      try {
        await api.updateSetting('output_folder', { value: outputDraft.trim() });
        await loadPaths();
        setNotice(
          outputDraft.trim()
            ? 'Split output folder saved.'
            : 'Split output uses the default folder.',
        );
      } catch (err) {
        setOutputError(err instanceof Error ? err.message : String(err));
      }
    });
  };

  const savePlacement = (mode: 'source' | 'folder') => {
    if (busy || mode === outputMode) return;
    setOutputError('');
    void run(async () => {
      try {
        await api.updateSetting('output_mode', { value: mode });
        await loadPaths();
        setNotice(
          mode === 'source'
            ? 'Splits are written beside the source file.'
            : 'Splits are written to the output folder.',
        );
      } catch (err) {
        setOutputError(err instanceof Error ? err.message : String(err));
      }
    });
  };

  const saveArchive = () => {
    if (busy) return;
    void run(async () => {
      await api.updateSetting('archive_original', { value: archiveOriginal });
      await api.updateSetting('archive_retention_days', { value: archiveRetention });
      await api.updateSetting('archive_folder', { value: archiveDraft.trim() });
      await loadPaths();
      await loadPlex();
      setNotice('Archive settings saved.');
    });
  };

  const saveThresholds = () => {
    if (busy) return;
    void run(async () => {
      try {
        await api.updateSetting('season_auto_threshold', { value: seasonThreshold });
        await api.updateSetting('show_auto_threshold', { value: showThreshold });
        setNotice(
          `Auto-split thresholds saved: ${seasonThreshold} per season, ${showThreshold} per show.`,
        );
      } catch (err) {
        setNotice(err instanceof Error ? err.message : String(err));
      }
    });
  };

  const connectPlex = () => {
    if (plexBusy) return;
    setPlexError('');
    void (async () => {
      setPlexBusy(true);
      try {
        const start = await api.startPlexOAuth();
        window.open(start.auth_url, '_blank', 'noopener');
        setNotice(
          'Authorise Splitarr in the Plex window. This page updates when Plex confirms.',
        );
        for (let attempt = 0; attempt < 90; attempt += 1) {
          const result = await api.pollPlexOAuth(start.pin_id);
          if (result.status === 'linked') {
            setPlex(await api.getPlexStatus());
            setNotice(`Plex connected as ${result.account_name || 'your account'}.`);
            return;
          }
          await new Promise((resolve) => window.setTimeout(resolve, 2000));
        }
        setPlexError('Plex did not confirm the link. Check the Plex window and try again.');
      } catch (err) {
        setPlexError(err instanceof Error ? err.message : String(err));
      } finally {
        setPlexBusy(false);
      }
    })();
  };

  const savePlexRefresh = (next: boolean) => {
    if (!plex) return;
    void (async () => {
      setPlex({ ...plex, refresh_on_split: next });
      try {
        setPlex(await api.updatePlexSettings({ refresh_on_split: next }));
      } catch {
        setPlex(plex);
        setNotice('Could not save the Plex setting.');
      }
    })();
  };

  const disconnectPlex = () => {
    if (busy || plexBusy) return;
    void run(async () => {
      setPlex(await api.unlinkPlex());
      setNotice('Plex disconnected. Splits still run; no scans are triggered.');
    });
  };

  const rescanPlex = () => {
    if (busy || plexBusy) return;
    void run(async () => {
      setPlex(await api.refreshPlex());
      setNotice('Plex rescan requested.');
    });
  };

  const purgeArchive = () => {
    if (busy) return;
    void run(async () => {
      const result = await api.purgeArchive();
      await loadPlex();
      setNotice(
        result.deleted > 0
          ? `${result.deleted} expired archive file(s) deleted.`
          : 'Nothing is past the retention window.',
      );
    });
  };

  const toggleProbe = async (next: boolean) => {
    setProbeOnScan(next);
    try {
      await api.updateSetting('probe_on_scan', { value: next });
      setNotice(next ? 'Runtime probing enabled for scans.' : 'Runtime probing disabled for scans.');
    } catch {
      setProbeOnScan(!next);
      setNotice('Could not save the probing setting.');
    }
  };

  const toggleAutoSplit = async (next: boolean) => {
    setAutoSplit(next);
    try {
      await api.updateSetting('auto_split', { value: next });
      setNotice(
        next
          ? 'Auto-split enabled: eligible analyses split without review.'
          : 'Auto-split disabled: new analyses wait for review.',
      );
    } catch {
      setAutoSplit(!next);
      setNotice('Could not save the auto-split setting.');
    }
  };

  const run = async (action: () => Promise<void>) => {
    setBusy(true)
    setNotice('')
    try {
      await action()
    } finally {
      setBusy(false)
    }
  }

  const handleCreateLibrary = () => {
    const name = newLibrary.trim()
    if (!name || busy) return
    void run(async () => {
      const created = await createLibrary(name)
      if (created) {
        setNewLibrary('')
        setNotice(`Library "${created.name}" created.`)
      }
    })
  }

  const handleDeleteLibrary = () => {
    if (!selectedLibrary || busy) return
    if (!window.confirm(`Delete library "${selectedLibrary.name}"?`)) return
    void run(async () => {
      const deleted = await deleteLibrary(selectedLibrary.id)
      if (deleted) setNotice('Library deleted.')
    })
  }

  const handleAddRoot = () => {
    const path = newRoot.trim()
    if (!path || !selectedLibraryId || busy) return
    void run(async () => {
      const created = await addRoot(selectedLibraryId, path)
      if (created) {
        setNewRoot('')
        setNotice('Include root added.')
      }
    })
  }

  const handleSync = () => {
    if (!selectedLibraryId || busy) return
    void run(async () => {
      const result = await syncLibrary()
      if (result) {
        setNotice(`Sync complete · ${result.synced} staged · ${result.hidden} hidden.`)
      }
    })
  }

  return (
    <div className="page">
      <div className="page-header">
        <h2>Settings</h2>
        <p className="muted">Local metadata libraries · TV only</p>
      </div>

      {error && (
        <div className="error-banner" role="alert">
          <Icon name="close" size={13} /> {error}
        </div>
      )}
      {notice && <div className="notice-banner"><Icon name="check" size={13} /> {notice}</div>}

      <section className="panel settings-section">
        <div className="section-title">
          <Icon name="plex" size={18} color="#2e7d32" />
          <h3>Plex</h3>
        </div>
        <p className="muted tiny">
          After a split, Splitarr asks Plex to rescan the folder that changed. No Sonarr step is
          needed: Plex reads the files themselves, so a path-scoped scan is enough.
        </p>
        {plex?.linked ? (
          <>
            <div className="plex-status">
              <span className="status-chip approved-chip">
                <Icon name="check" size={12} /> Linked
              </span>
              <span className="muted tiny">
                {plex.account_name || 'Plex account'}
                {plex.server_name ? ` · ${plex.server_name}` : ''}
              </span>
            </div>
            {plex.server_url && (
              <div className="admin-list">
                <div className="admin-row">
                  <Icon name="folder" size={13} />
                  <span className="admin-path" title={plex.server_url}>
                    Server: {plex.server_url}
                  </span>
                </div>
              </div>
            )}
            <div className="plex-status">
              <label className="toggle-row">
                <input
                  type="checkbox"
                  checked={plex.refresh_on_split}
                  onChange={(event) => savePlexRefresh(event.target.checked)}
                />
                <span>Rescan Plex after each split</span>
              </label>
              <button className="ghost" type="button" onClick={rescanPlex} disabled={busy || plexBusy}>
                <Icon name="scan" size={12} /> Rescan now
              </button>
              <button className="danger" type="button" onClick={disconnectPlex} disabled={busy || plexBusy}>
                Disconnect
              </button>
            </div>
            {plex.last_status && (
              <p className="muted tiny">
                Last scan: {plex.last_status}
                {plex.last_at ? ` · ${plex.last_at}` : ''}
              </p>
            )}
          </>
        ) : (
          <div className="plex-status">
            <span className="status-chip muted-chip">Not connected</span>
            <button className="primary" type="button" onClick={connectPlex} disabled={plexBusy}>
              {plexBusy ? 'Waiting for Plex…' : 'Connect to Plex'}
            </button>
          </div>
        )}
        {plexError && (
          <div className="error-banner" role="alert" style={{ marginTop: '10px' }}>
            <Icon name="close" size={13} /> {plexError}
          </div>
        )}
      </section>

      <section className="panel settings-section">
        <div className="section-title">
          <Icon name="folder" size={18} color="#2e7d32" />
          <h3>Library metadata</h3>
        </div>
        <p className="muted tiny">
          TV only. The TMDB key is read from the server environment; it is not stored in the UI.
          Include roots define what a library scan may read. Hides apply only after Sync.
        </p>

        <div className="admin-grid">
          <div className="admin-block">
            <h4 className="group-title">Create library</h4>
            <div className="admin-form">
              <input
                value={newLibrary}
                onChange={(event) => setNewLibrary(event.target.value)}
                placeholder="Library name"
                aria-label="New library name"
              />
              <button className="ghost" type="button" onClick={handleCreateLibrary} disabled={busy || !newLibrary.trim()}>
                <Icon name="plus" size={12} /> Add
              </button>
            </div>
          </div>

          <div className="admin-block">
            <h4 className="group-title">Selected library</h4>
            <div className="admin-form">
              <select
                value={selectedLibraryId ?? ''}
                onChange={(event) => selectLibrary(Number(event.target.value))}
                disabled={libraries.length === 0}
                aria-label="Selected library"
              >
                {libraries.length === 0 && <option value="">No libraries</option>}
                {libraries.map((library) => (
                  <option key={library.id} value={library.id}>{library.name}</option>
                ))}
              </select>
              <button className="danger" type="button" onClick={handleDeleteLibrary} disabled={busy || !selectedLibrary}>
                <Icon name="trash" size={12} /> Delete
              </button>
              <button className="ghost" type="button" onClick={handleSync} disabled={busy || !selectedLibraryId}>
                <Icon name="sync" size={12} /> Sync
              </button>
            </div>
          </div>
        </div>

        <div className="admin-block root-block">
          <h4 className="group-title">Include-only roots</h4>
          <div className="admin-form">
            <input
              value={newRoot}
              onChange={(event) => setNewRoot(event.target.value)}
              placeholder="/path/to/tv"
              aria-label="New include root path"
              disabled={!selectedLibraryId}
            />
            <button className="ghost" type="button" onClick={handleAddRoot} disabled={busy || !selectedLibraryId || !newRoot.trim()}>
              <Icon name="plus" size={12} /> Add root
            </button>
          </div>
          <div className="admin-list">
            {roots.length === 0 ? (
              <p className="muted tiny">No include roots for this library.</p>
            ) : (
              roots.map((root) => (
                <div className="admin-row" key={root.id}>
                  <Icon name="folder" size={13} />
                  <span className="admin-path" title={root.path}>{root.path}</span>
                  <button
                    className="icon-button action-hide"
                    type="button"
                    onClick={() =>
                      void run(async () => {
                        const removed = await deleteRoot(root.libraryId, root.id)
                        if (removed) setNotice('Root deleted.')
                      })
                    }
                    disabled={busy}
                    aria-label={`Delete root ${root.path}`}
                    title="Delete root"
                  >
                    <Icon name="trash" size={13} />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      </section>

      <section className="panel settings-section">
        <div className="section-title">
          <Icon name="scissors" size={18} color="#2e7d32" />
          <h3>Split output</h3>
        </div>
        <p className="muted tiny">
          Splits default to the folder the source file came from, which is the folder Plex
          watches. Pick a separate folder to keep them out of the library.
        </p>
        <label className="toggle-row">
          <input
            type="radio"
            name="split-placement"
            checked={outputMode === 'source'}
            onChange={() => savePlacement('source')}
            disabled={busy}
          />
          <span>Beside the source file (recommended)</span>
        </label>
        <label className="toggle-row">
          <input
            type="radio"
            name="split-placement"
            checked={outputMode === 'folder'}
            onChange={() => savePlacement('folder')}
            disabled={busy}
          />
          <span>In a separate output folder</span>
        </label>
        <div className="admin-form" style={{ marginTop: '8px' }}>
          <input
            value={outputDraft}
            onChange={(event) => setOutputDraft(event.target.value)}
            placeholder="/output"
            aria-label="Split output folder"
          />
          <button className="ghost" type="button" onClick={saveOutputFolder} disabled={busy}>
            <Icon name="check" size={12} /> Save
          </button>
          <button
            className="text-button"
            type="button"
            onClick={() => {
              setOutputDraft('');
              setOutputError('');
            }}
            disabled={busy}
          >
            Use default
          </button>
        </div>
        {outputError && (
          <div className="error-banner" role="alert" style={{ marginTop: '10px' }}>
            <Icon name="close" size={13} /> {outputError}
          </div>
        )}
        <div className="admin-list">
          <div className="admin-row">
            <Icon name="folder" size={13} />
            <span className="admin-path" title={paths?.output_folder || undefined}>
              Container: {paths?.output_folder || 'next to each source file'}
            </span>
          </div>
          {paths?.host_output_folder && (
            <div className="admin-row">
              <Icon name="folder" size={13} />
              <span className="admin-path" title={paths.host_output_folder}>
                Host: {paths.host_output_folder}
              </span>
            </div>
          )}
        </div>
        <p className="muted tiny" style={{ marginTop: '8px' }}>
          {paths?.output_folder_source === 'setting'
            ? 'Using the folder saved here.'
            : paths?.output_folder_source === 'env'
              ? 'Using the OUTPUT_DIR environment variable.'
              : 'No output folder configured.'}
          {outputMode === 'source'
            ? ' The folder above is only a fallback when the media folder is not writable.'
            : ' Splits are written to the folder above.'}
        </p>

        <h4 className="group-title" style={{ marginTop: '16px' }}>
          Pre-split originals
        </h4>
        <label className="toggle-row">
          <input
            type="checkbox"
            checked={archiveOriginal}
            onChange={(event) => setArchiveOriginal(event.target.checked)}
          />
          <span>Archive the original after a split</span>
        </label>
        <div className="admin-form">
          <input
            value={archiveDraft}
            onChange={(event) => setArchiveDraft(event.target.value)}
            placeholder="Beside each source (.splitarr-archive)"
            aria-label="Archive folder"
          />
          <input
            type="number"
            min={0}
            max={3650}
            value={archiveRetention}
            onChange={(event) => setArchiveRetention(Number(event.target.value))}
            aria-label="Archive retention days"
            style={{ width: '84px' }}
          />
          <span className="muted tiny">days</span>
          <button className="ghost" type="button" onClick={saveArchive} disabled={busy}>
            <Icon name="check" size={12} /> Save
          </button>
        </div>
        <p className="muted tiny">
          {archive.length} archived file(s) · kept {paths?.archive_retention_days ?? 7} day(s), then
          deleted. A re-split restores the original instantly while it is still archived; after
          that, the two split files are merged back together first.{' '}
          <button className="text-button" type="button" onClick={purgeArchive} disabled={busy}>
            Purge expired now
          </button>
        </p>
      </section>

      <section className="panel settings-section">
        <div className="section-title">
          <Icon name="activity" size={18} color="#2e7d32" />
          <h3>Scanning</h3>
        </div>
        <p className="muted tiny">
          “Refresh metadata” reads titles and artwork. Runtime probing ffprobes every file
          (about a second each on network storage), so it is off by default and can be run
          on demand from the Library and show pages with “Probe shows”.
        </p>
        <label className="toggle-row">
          <input
            type="checkbox"
            checked={probeOnScan}
            disabled={!settingsReady}
            onChange={(event) => void toggleProbe(event.target.checked)}
          />
          <span>Probe file runtimes during metadata scans</span>
        </label>
      </section>

      <section className="panel settings-section">
        <div className="section-title">
          <Icon name="candidate" size={18} color="#2e7d32" />
          <h3>Auto-split learning</h3>
        </div>
        <p className="muted tiny">
          Accepted split points are advisory: they never switch splitting on by themselves, so a
          manual queue stays manual. Auto-split runs only for shows set to Always split (or when the
          global auto-split setting is enabled); these counts are the target used by the progress hint
          on each show page.
        </p>
        <label className="toggle-row">
          <input
            type="checkbox"
            checked={autoSplit}
            disabled={!settingsReady}
            onChange={(event) => void toggleAutoSplit(event.target.checked)}
          />
          <span>Split dual episodes automatically for new analyses</span>
        </label>
        <div className="admin-form">
          <label className="muted tiny" htmlFor="season-threshold">Per season</label>
          <input
            id="season-threshold"
            type="number"
            min={1}
            max={100}
            value={seasonThreshold}
            disabled={!settingsReady || busy}
            onChange={(event) => setSeasonThreshold(Number(event.target.value))}
            style={{ width: '84px', flex: '0 0 84px' }}
          />
          <label className="muted tiny" htmlFor="show-threshold">Per show</label>
          <input
            id="show-threshold"
            type="number"
            min={1}
            max={100}
            value={showThreshold}
            disabled={!settingsReady || busy}
            onChange={(event) => setShowThreshold(Number(event.target.value))}
            style={{ width: '84px', flex: '0 0 84px' }}
          />
          <button
            className="ghost"
            type="button"
            onClick={saveThresholds}
            disabled={!settingsReady || busy}
          >
            <Icon name="check" size={12} /> Save
          </button>
        </div>
      </section>

      <div className="shell-grid">
        <ShellCard to="/updates" icon="updates" title="Updates" description="Version status and release notes (UI shell)" />
        <ShellCard to="/activity" icon="activity" title="Activity" description="Recent events and scan progress (UI shell)" />
        <ShellCard to="/log" icon="log" title="Log" description="Log viewer and filters (UI shell)" />
      </div>
    </div>
  );
}
