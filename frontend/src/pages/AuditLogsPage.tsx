import React, { useEffect, useState } from 'react';
import { Search } from 'lucide-react';
import { api } from '../services/api';
import { AuditLogItem } from '../types';
import { LoadingSpinner, PageHeader } from '../components/UI';

export const AuditLogsPage: React.FC = () => {
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const q = search.trim() ? `&search=${encodeURIComponent(search.trim())}` : '';
      const resp = await api.get(`/audit-logs?page_size=60${q}`);
      setLogs(resp.data.items || []);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="space-y-4">
      <PageHeader
        title="Audit Logs"
        subtitle="Immutable record of authentication, parcel uploads, spatial runs, case decisions, and administrative changes."
      />

      <div className="tw-card flex items-center gap-3 p-3.5">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            className="tw-input pl-9"
            placeholder="Filter by actor email, action, or summary..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && load()}
          />
        </div>
        <button onClick={load} className="tw-btn-secondary">Filter</button>
      </div>

      {loading ? (
        <LoadingSpinner label="Loading audit trail..." />
      ) : (
        <div className="tw-card overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-navy-900/70 uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Timestamp</th>
                <th className="px-4 py-3">Actor</th>
                <th className="px-4 py-3">Action</th>
                <th className="px-4 py-3">Resource</th>
                <th className="px-4 py-3">Summary</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {logs.map((l) => (
                <tr key={l.id} className="hover:bg-navy-800/40">
                  <td className="whitespace-nowrap px-4 py-2.5 font-mono text-slate-400">
                    {l.created_at ? new Date(l.created_at).toLocaleString() : '—'}
                  </td>
                  <td className="px-4 py-2.5">
                    <div className="text-slate-200">{l.actor_email}</div>
                    <div className="text-[10px] text-slate-500">{l.actor_role}</div>
                  </td>
                  <td className="px-4 py-2.5 font-mono text-emerald-400">{l.action}</td>
                  <td className="px-4 py-2.5 text-slate-400">{l.resource_type}</td>
                  <td className="px-4 py-2.5 text-slate-200">{l.summary}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
