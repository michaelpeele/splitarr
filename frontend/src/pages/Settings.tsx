import { useEffect, useState } from 'react'
import { api } from '../api/client'

export default function Settings() {
  const [folders, setFolders] = useState<any[]>([])
  const [newFolderPath, setNewFolderPath] = useState('')
  const [outputPath, setOutputPath] = useState('')
  const [blackThreshold, setBlackThreshold] = useState(0.10)
  const [autoSplit, setAutoSplit] = useState(false)
  const [probeOnScan, setProbeOnScan] = useState(false)

  useEffect(() => {
    api.getFolders().then(setFolders).catch(console.error)
    api.getSettings().then((s) => {
      setOutputPath(s.output_folder?.value || '')
      setBlackThreshold(s.black_threshold?.value ?? 0.10)
      setAutoSplit(s.auto_split?.value ?? false)
      setProbeOnScan(s.probe_on_scan?.value ?? false)
    }).catch(console.error)
  }, [])

  const handleAddFolder = async () => {
    if (!newFolderPath.trim()) return
    try {
      await api.addFolder({ path: newFolderPath.trim(), recursive: true, enabled: true })
      setNewFolderPath('')
      api.getFolders().then(setFolders).catch(console.error)
    } catch (err) {
      console.error(err)
      alert('Failed to add folder. Check that the path is valid and accessible.')
    }
  }

  const handleDeleteFolder = async (id: number) => {
    try {
      await api.deleteFolder(id)
      api.getFolders().then(setFolders).catch(console.error)
    } catch (err) {
      console.error(err)
    }
  }

  const saveSetting = async (key: string, value: any) => {
    try {
      await api.updateSetting(key, { value })
    } catch (err) {
      console.error(`Failed to save ${key}`, err)
    }
  }

  return (
    <div>
      <h2 style={{ marginBottom: '24px' }}>Settings</h2>

      {/* Watch Folders */}
      <Section title="Watch Folders">
        <div style={{ display: 'flex', gap: '8px', marginBottom: '16px' }}>
          <input
            value={newFolderPath}
            onChange={(e) => setNewFolderPath(e.target.value)}
            placeholder="/path/to/downloads"
            style={inputStyle}
          />
          <button onClick={handleAddFolder} className="primary">Add Folder</button>
        </div>
        {folders.length === 0 ? (
          <p style={{ color: '#999', fontSize: '14px' }}>
            No watch folders configured. Add the folder where your downloads land.
          </p>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Path</th>
                <th>Recursive</th>
                <th>Enabled</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {folders.map((folder) => (
                <tr key={folder.id}>
                  <td>{folder.path}</td>
                  <td>{folder.recursive ? 'Yes' : 'No'}</td>
                  <td>{folder.enabled ? 'Yes' : 'No'}</td>
                  <td>
                    <button className="danger" onClick={() => handleDeleteFolder(folder.id)}>Remove</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Section>

      {/* Output Settings */}
      <Section title="Output">
        <label style={{ display: 'block', marginBottom: '8px', color: '#999' }}>
          Output folder (where split files are written):
        </label>
        <div style={{ display: 'flex', gap: '8px' }}>
          <input
            value={outputPath}
            onChange={(e) => setOutputPath(e.target.value)}
            style={inputStyle}
            placeholder="/path/to/library"
          />
          <button onClick={() => saveSetting('output_folder', outputPath)} className="primary">Save</button>
        </div>
        <p style={{ color: '#666', fontSize: '13px', marginTop: '8px' }}>
          If empty, split files are written next to the source file.
        </p>
      </Section>

      {/* Detection Settings */}
      <Section title="Detection">
        <div style={{ marginBottom: '16px' }}>
          <label style={{ display: 'block', marginBottom: '8px', color: '#999' }}>
            Black frame threshold (0-1, lower = more sensitive): {blackThreshold.toFixed(2)}
          </label>
          <input
            type="range"
            min="0.01"
            max="0.50"
            step="0.01"
            value={blackThreshold}
            onChange={(e) => {
              const val = parseFloat(e.target.value)
              setBlackThreshold(val)
              saveSetting('black_threshold', val)
            }}
            style={{ width: '300px' }}
          />
        </div>
      </Section>

      {/* Automation */}
      <Section title="Automation">
        <ToggleRow
          label="Global auto-split"
          description="When enabled, files are split automatically without manual review (if a confident split point is found)."
          checked={autoSplit}
          onChange={(val) => { setAutoSplit(val); saveSetting('auto_split', val) }}
        />
        <ToggleRow
          label="Probe file durations on library scan"
          description="By default, Splitarr only parses filenames. Enable this to probe every file's duration and flag potential double episodes based on runtime."
          checked={probeOnScan}
          onChange={(val) => { setProbeOnScan(val); saveSetting('probe_on_scan', val) }}
        />
      </Section>
    </div>
  )
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div style={{
      background: '#1a1a1a',
      borderRadius: '6px',
      padding: '24px',
      marginBottom: '24px',
    }}>
      <h3 style={{ marginBottom: '16px', color: '#fff', fontSize: '16px' }}>{title}</h3>
      {children}
    </div>
  )
}

function ToggleRow({ label, description, checked, onChange }: {
  label: string
  description: string
  checked: boolean
  onChange: (val: boolean) => void
}) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
      <div>
        <div style={{ fontWeight: 500, marginBottom: '4px' }}>{label}</div>
        <div style={{ color: '#999', fontSize: '13px' }}>{description}</div>
      </div>
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        style={{ width: '20px', height: '20px' }}
      />
    </div>
  )
}

const inputStyle: React.CSSProperties = {
  background: '#222',
  border: '1px solid #444',
  color: '#fff',
  padding: '8px 12px',
  borderRadius: '4px',
  flex: 1,
  fontSize: '14px',
}
