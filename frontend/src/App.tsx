import { useEffect, useMemo, useState } from 'react'
import { Activity, ArrowDownToLine, Bell, Check, ChevronDown, CircleAlert, Cpu, Plus, Radio, Router, Search, Server, Trash2, X } from 'lucide-react'

type Device = { id: number; name: string; host: string; site: string; vendor: string; snmp_port: number; status: string; last_seen: string | null }
type Metric = { id: number; device_id: number; name: string; value: number; unit: string; collected_at: string }
type Summary = { devices_total: number; devices_online: number; metrics_total: number }
const api = (path: string, init?: RequestInit) => fetch(`/api${path}`, { ...init, headers: { 'Content-Type': 'application/json', ...init?.headers } })

function App() {
  const [devices, setDevices] = useState<Device[]>([])
  const [metrics, setMetrics] = useState<Metric[]>([])
  const [summary, setSummary] = useState<Summary>({ devices_total: 0, devices_online: 0, metrics_total: 0 })
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [search, setSearch] = useState('')
  const [siteFilter, setSiteFilter] = useState('All sites')
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState({ name: '', host: '', site: '', snmp_port: '161' })

  async function refresh() {
    try {
      const [deviceResponse, metricResponse, summaryResponse] = await Promise.all([api('/devices'), api('/metrics?limit=250'), api('/summary')])
      if (!deviceResponse.ok || !metricResponse.ok || !summaryResponse.ok) throw new Error('API request failed')
      setDevices(await deviceResponse.json())
      setMetrics(await metricResponse.json())
      setSummary(await summaryResponse.json())
      setError('')
    } catch {
      setError('Monitoring API is unavailable. Check that the services are running.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void refresh()
    const timer = window.setInterval(() => void refresh(), 15000)
    return () => window.clearInterval(timer)
  }, [])

  const sites = useMemo(() => ['All sites', ...new Set(devices.map((device) => device.site))], [devices])
  const filteredDevices = devices.filter((device) =>
    `${device.name} ${device.host} ${device.site}`.toLowerCase().includes(search.toLowerCase()) &&
    (siteFilter === 'All sites' || device.site === siteFilter),
  )
  const latestByDevice = useMemo(() => {
    const map = new Map<number, Metric[]>()
    for (const metric of metrics) map.set(metric.device_id, [...(map.get(metric.device_id) ?? []), metric])
    return map
  }, [metrics])
  const onlinePercent = summary.devices_total ? Math.round((summary.devices_online / summary.devices_total) * 100) : 0

  async function addDevice(event: React.FormEvent) {
    event.preventDefault()
    const response = await api('/devices', { method: 'POST', body: JSON.stringify({ ...form, snmp_port: Number(form.snmp_port), site: form.site || 'Unassigned' }) })
    if (!response.ok) {
      const body = await response.json().catch(() => null)
      setError(body?.detail ?? 'Could not add device.')
      return
    }
    setForm({ name: '', host: '', site: '', snmp_port: '161' })
    setShowForm(false)
    await refresh()
  }

  async function removeDevice(id: number) {
    if (!window.confirm('Remove this device and its collected measurements?')) return
    await api(`/devices/${id}`, { method: 'DELETE' })
    await refresh()
  }

  function exportCsv() {
    const rows = [['device', 'host', 'site', 'status', 'metric', 'value', 'unit', 'collected_at']]
    for (const device of devices) for (const metric of latestByDevice.get(device.id) ?? []) rows.push([device.name, device.host, device.site, device.status, metric.name, String(metric.value), metric.unit, metric.collected_at])
    const csv = rows.map((row) => row.map((field) => `"${field.replace(/"/g, '""')}"`).join(',')).join('\n')
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }))
    link.download = 'netpulse-metrics.csv'
    link.click()
    URL.revokeObjectURL(link.href)
  }

  return (
    <main className="app-shell">
      <aside className="rail">
        <div className="brand-mark"><Activity size={21} strokeWidth={2.5} /></div>
        <div className="rail-divider" />
        <button className="rail-button active" aria-label="Network overview" title="Network overview"><Radio size={19} /></button>
        <button className="rail-button" aria-label="Devices" title="Devices"><Router size={19} /></button>
        <button className="rail-button" aria-label="Alerts" title="Alerts"><Bell size={19} /></button>
        <div className="rail-spacer" />
        <div className="avatar">NP</div>
      </aside>

      <section className="workspace">
        <header className="topbar">
          <div className="breadcrumb"><span>Network operations</span><span className="slash">/</span><strong>Overview</strong></div>
          <div className="topbar-right"><span className="live-dot" /><span className="live-label">LIVE MONITORING</span><span className="topbar-divider" /><span className="updated">Auto-refresh · 15 sec</span></div>
        </header>

        <div className="content">
          <div className="page-heading">
            <div><p className="eyebrow">CISCO INFRASTRUCTURE</p><h1>Network overview</h1><p className="subheading">A clear read on your connected estate.</p></div>
            <button className="button primary" onClick={() => setShowForm(true)}><Plus size={16} /> Add device</button>
          </div>

          {error && <div className="notice" role="alert"><CircleAlert size={17} />{error}<button onClick={() => setError('')} aria-label="Dismiss alert"><X size={15} /></button></div>}

          <section className="metrics-grid" aria-label="Network summary">
            <article className="metric-card"><div className="metric-top"><span>Monitored devices</span><div className="metric-icon cyan"><Server size={17} /></div></div><div className="metric-number">{summary.devices_total.toString().padStart(2, '0')}<small> devices</small></div><div className="metric-foot">Across {sites.length - 1} {sites.length === 2 ? 'site' : 'sites'}</div></article>
            <article className="metric-card"><div className="metric-top"><span>Online now</span><div className="metric-icon green"><Check size={17} /></div></div><div className="metric-number">{summary.devices_online.toString().padStart(2, '0')}<small> / {summary.devices_total.toString().padStart(2, '0')}</small></div><div className="metric-foot"><span className="foot-highlight">{onlinePercent}%</span> availability</div></article>
            <article className="metric-card"><div className="metric-top"><span>Samples collected</span><div className="metric-icon coral"><Activity size={17} /></div></div><div className="metric-number">{summary.metrics_total.toLocaleString()}<small> samples</small></div><div className="metric-foot">SNMPv3 telemetry records</div></article>
            <article className="metric-card status-card"><div className="metric-top"><span>Poller status</span><div className="metric-icon amber"><Cpu size={17} /></div></div><div className="status-value"><span className="status-indicator" />{error ? 'API unreachable' : 'Operational'}</div><div className="metric-foot">Secure SNMPv3 · authPriv</div></article>
          </section>

          <section className="panel device-panel">
            <div className="panel-heading"><div><div className="title-line"><h2>Managed devices</h2><span className="count-pill">{filteredDevices.length}</span></div><p>Live inventory and latest polling state</p></div><div className="panel-actions"><button className="button quiet" onClick={exportCsv} disabled={!metrics.length}><ArrowDownToLine size={15} /> Export CSV</button></div></div>
            <div className="filters"><label className="search-box"><Search size={16} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search devices or sites" aria-label="Search devices or sites" /></label><label className="select-box"><select value={siteFilter} onChange={(event) => setSiteFilter(event.target.value)} aria-label="Filter by site">{sites.map((site) => <option key={site}>{site}</option>)}</select><ChevronDown size={14} /></label></div>
            <div className="table-wrap"><table><thead><tr><th>DEVICE</th><th>SITE</th><th>STATUS</th><th>UPTIME</th><th>INTERFACES</th><th>LAST POLL</th><th><span className="sr-only">Actions</span></th></tr></thead><tbody>
              {loading ? <tr><td className="empty-state" colSpan={7}>Loading device inventory…</td></tr> : filteredDevices.length === 0 ? <tr><td className="empty-state" colSpan={7}>{devices.length ? 'No devices match this filter.' : 'No devices registered yet. Add your first device to begin monitoring.'}</td></tr> : filteredDevices.map((device) => {
                const deviceMetrics = latestByDevice.get(device.id) ?? []
                const uptime = deviceMetrics.find((metric) => metric.name === 'system_uptime')
                const interfaces = deviceMetrics.find((metric) => metric.name === 'interface_count')
                return <tr key={device.id}><td><div className="device-name"><span className="device-icon"><Router size={16} /></span><span><strong>{device.name}</strong><small>{device.host}:{device.snmp_port}</small></span></div></td><td><span className="site-name">{device.site}</span></td><td><span className={`badge ${device.status}`}><i />{device.status}</span></td><td className="mono">{uptime ? `${Math.floor(uptime.value / 86400)}d ${Math.floor((uptime.value % 86400) / 3600)}h` : '—'}</td><td className="mono">{interfaces ? interfaces.value : '—'}</td><td className="last-poll">{device.last_seen ? new Date(device.last_seen).toLocaleString() : 'Awaiting first poll'}</td><td><button className="icon-button danger" aria-label={`Remove ${device.name}`} title="Remove device" onClick={() => void removeDevice(device.id)}><Trash2 size={15} /></button></td></tr>
              })}
            </tbody></table></div>
            <div className="table-footer"><span><span className="footer-pulse" /> Data refreshes automatically every 15 seconds</span><span>{summary.metrics_total.toLocaleString()} total samples <span className="footer-separator">·</span> SNMPv3</span></div>
          </section>

          <footer className="page-footer"><span>NETPULSE <span className="footer-separator">/</span> NETWORK OBSERVABILITY</span><span>Monitoring only devices you administer</span></footer>
        </div>
      </section>

      {showForm && <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setShowForm(false) }}><form className="modal" onSubmit={addDevice}><div className="modal-header"><div><p className="eyebrow">DEVICE INVENTORY</p><h2>Register a device</h2></div><button type="button" className="icon-button" onClick={() => setShowForm(false)} aria-label="Close"><X size={18} /></button></div><label>Device name<input required autoFocus value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} placeholder="core-switch-01" /></label><label>Hostname or IP address<input required value={form.host} onChange={(event) => setForm({ ...form, host: event.target.value })} placeholder="192.0.2.10" /></label><div className="form-row"><label>Site<input value={form.site} onChange={(event) => setForm({ ...form, site: event.target.value })} placeholder="HQ · Building A" /></label><label>SNMP port<input type="number" min="1" max="65535" required value={form.snmp_port} onChange={(event) => setForm({ ...form, snmp_port: event.target.value })} /></label></div><p className="form-note"><CircleAlert size={15} /> Configure matching SNMPv3 authPriv credentials on the poller before collection begins.</p><div className="modal-actions"><button type="button" className="button quiet" onClick={() => setShowForm(false)}>Cancel</button><button type="submit" className="button primary"><Plus size={16} /> Register device</button></div></form></div>}
    </main>
  )
}

export default App
