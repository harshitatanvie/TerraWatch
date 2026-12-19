import React, { useEffect, useState } from 'react';
import { Download, FilePlus2 } from 'lucide-react';
import { api, extractApiError } from '../services/api';
import { useAuth } from '../contexts/AuthContext';
import { ReportItem } from '../types';
import { AlertBanner, LoadingSpinner, PageHeader } from '../components/UI';
import { formatBytes, formatDate } from '../utils/format';

export const ReportsPage: React.FC = () => {
  const { canEdit } = useAuth();
  const [reports, setReports] = useState<ReportItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [reportType, setReportType] = useState('MONTHLY');
  const [format, setFormat] = useState('PDF');
  const [title, setTitle] = useState('');
  const [generating, setGenerating] = useState(false);
  const [banner, setBanner] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const resp = await api.get('/reports?page_size=50');
      setReports(resp.data.items || []);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const generate = async (e: React.FormEvent) => {
    e.preventDefault();
    setGenerating(true);
    setBanner(null);
    try {
      const resp = await api.post('/reports/generate', {
        report_type: reportType,
        export_format: format,
        title: title.trim() || undefined,
      });
      setBanner({ type: 'success', message: `Generated report ${resp.data.report_code} (${format}).` });
      setTitle('');
      load();
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    } finally {
      setGenerating(false);
    }
  };

  const downloadReport = async (r: ReportItem) => {
    try {
      const resp = await api.get(r.download_url.replace('/api', ''), { responseType: 'blob' });
      const url = URL.createObjectURL(resp.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${r.report_code}.${r.export_format.toLowerCase()}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Reports & Exports"
        subtitle="Generate branded PDF reports (with legal disclaimers), CSV tables, and GeoJSON layers from persisted records."
      />

      {banner && <AlertBanner type={banner.type} message={banner.message} onClose={() => setBanner(null)} />}

      {canEdit && (
        <form onSubmit={generate} className="tw-card flex flex-wrap items-end gap-3 p-4">
          <div>
            <label className="mb-1 block text-xs text-slate-400">Report Type</label>
            <select className="tw-select" value={reportType} onChange={(e) => setReportType(e.target.value)}>
              <option value="MONTHLY">Monthly Monitoring</option>
              <option value="DISTRICT">District Summary</option>
              <option value="PARCEL">Parcel Report</option>
              <option value="CASE">Case Summary</option>
              <option value="TEMPORAL">Temporal Change</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Export Format</label>
            <select className="tw-select" value={format} onChange={(e) => setFormat(e.target.value)}>
              <option value="PDF">PDF</option>
              <option value="CSV">CSV</option>
              <option value="GEOJSON">GeoJSON</option>
            </select>
          </div>
          <div className="min-w-[240px] flex-1">
            <label className="mb-1 block text-xs text-slate-400">Custom Title (optional)</label>
            <input className="tw-input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Q4 2026 Monitoring Digest" />
          </div>
          <button type="submit" disabled={generating} className="tw-btn-primary">
            <FilePlus2 className="h-4 w-4" />
            {generating ? 'Generating...' : 'Generate Report'}
          </button>
        </form>
      )}

      {loading ? (
        <LoadingSpinner label="Loading generated reports..." />
      ) : (
        <div className="tw-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-navy-900/70 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Code</th>
                <th className="px-4 py-3">Title</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Format</th>
                <th className="px-4 py-3">Size</th>
                <th className="px-4 py-3">Created</th>
                <th className="px-4 py-3">Download</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {reports.map((r) => (
                <tr key={r.id} className="hover:bg-navy-800/40">
                  <td className="px-4 py-3 font-mono text-xs text-emerald-400">{r.report_code}</td>
                  <td className="px-4 py-3 text-xs text-white">{r.title}</td>
                  <td className="px-4 py-3 text-xs text-slate-300">{r.report_type}</td>
                  <td className="px-4 py-3"><span className="rounded bg-navy-800 px-2 py-0.5 font-mono text-[11px] text-slate-200">{r.export_format}</span></td>
                  <td className="px-4 py-3 text-xs text-slate-400">{formatBytes(r.file_size_bytes)}</td>
                  <td className="px-4 py-3 text-xs text-slate-400">{formatDate(r.created_at)}</td>
                  <td className="px-4 py-3">
                    <button onClick={() => downloadReport(r)} className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-400 hover:underline">
                      <Download className="h-3.5 w-3.5" /> Download
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
