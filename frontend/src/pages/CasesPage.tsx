import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Search } from 'lucide-react';
import { api, extractApiError } from '../services/api';
import { EncroachmentCase } from '../types';
import {
  AlertBanner,
  EmptyState,
  LegalDisclaimerBanner,
  LoadingSpinner,
  PageHeader,
  RiskBadge,
  StatusBadge,
} from '../components/UI';
import { humanizeLabel } from '../utils/format';

export const CasesPage: React.FC = () => {
  const [cases, setCases] = useState<EncroachmentCase[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [riskFilter, setRiskFilter] = useState('');
  const [sortBy, setSortBy] = useState('risk_score');
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({
        page: '1',
        page_size: '100',
        sort_by: sortBy,
        sort_dir: 'desc',
      });
      if (search.trim()) params.set('search', search.trim());
      if (statusFilter) params.set('status', statusFilter);
      if (riskFilter) params.set('risk_category', riskFilter);
      const resp = await api.get(`/encroachment/cases?${params.toString()}`);
      setCases(resp.data.items || []);
      setTotal(resp.data.total || 0);
    } catch (err) {
      setError(extractApiError(err, 'Failed to load cases.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [statusFilter, riskFilter, sortBy]);

  return (
    <div className="space-y-4">
      <PageHeader
        title="Potential Encroachment Cases"
        subtitle={`${total} spatial indicator case(s) requiring review and official ownership verification.`}
      />

      <LegalDisclaimerBanner compact />
      {error && <AlertBanner type="error" message={error} onClose={() => setError(null)} />}

      <div className="tw-card flex flex-wrap items-center gap-3 p-3.5">
        <div className="relative min-w-[200px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            type="text"
            className="tw-input pl-9"
            placeholder="Search case, parcel, or district..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && load()}
          />
        </div>
        <select className="tw-select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="">All Statuses</option>
          <option value="NEW">New</option>
          <option value="UNDER_REVIEW">Under Review</option>
          <option value="VERIFICATION_REQUIRED">Verification Required</option>
          <option value="VERIFIED">Verified</option>
          <option value="DISMISSED">Dismissed</option>
          <option value="RESOLVED">Resolved</option>
        </select>
        <select className="tw-select" value={riskFilter} onChange={(e) => setRiskFilter(e.target.value)}>
          <option value="">All Risk Levels</option>
          <option value="CRITICAL">Critical</option>
          <option value="HIGH">High</option>
          <option value="MEDIUM">Medium</option>
          <option value="LOW">Low</option>
        </select>
        <select className="tw-select" value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
          <option value="risk_score">Sort: Risk Score</option>
          <option value="overlap_area_sqm">Sort: Overlap Area</option>
          <option value="created_at">Sort: Created Date</option>
        </select>
        <button onClick={load} className="tw-btn-secondary">Apply</button>
      </div>

      {loading ? (
        <LoadingSpinner label="Loading potential encroachment cases..." />
      ) : cases.length === 0 ? (
        <EmptyState title="No matching cases" description="Adjust filters or run spatial analysis from the AI Detection page." />
      ) : (
        <div className="tw-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-navy-900/70 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Case ID</th>
                <th className="px-4 py-3">Parcel / District</th>
                <th className="px-4 py-3">Building</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Overlap</th>
                <th className="px-4 py-3">Risk</th>
                <th className="px-4 py-3">Assigned</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {cases.map((c) => (
                <tr key={c.id} className="hover:bg-navy-800/40">
                  <td className="px-4 py-3 font-mono text-xs font-semibold text-white">{c.case_code}</td>
                  <td className="px-4 py-3 text-xs">
                    <div className="text-emerald-400 font-medium">{c.parcel_code}</div>
                    <div className="text-slate-500">{c.district}</div>
                  </td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">{c.building_code}</td>
                  <td className="px-4 py-3 text-xs text-slate-300">{humanizeLabel(c.intersection_type)}</td>
                  <td className="px-4 py-3 text-xs text-slate-200">
                    {c.overlap_area_sqm.toFixed(1)} m² ({c.overlap_percentage.toFixed(1)}%)
                  </td>
                  <td className="px-4 py-3"><RiskBadge category={c.risk_category} score={c.risk_score} /></td>
                  <td className="px-4 py-3 text-xs text-slate-400">{c.assigned_officer_name || 'Unassigned'}</td>
                  <td className="px-4 py-3"><StatusBadge status={c.status} /></td>
                  <td className="px-4 py-3">
                    <Link to={`/cases/${c.id}`} className="text-xs font-semibold text-emerald-400 hover:underline">
                      Review →
                    </Link>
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
