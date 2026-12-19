import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Clock,
  FileWarning,
  Layers,
  Map as MapIcon,
  Maximize2,
  ShieldAlert,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../services/api';
import { AnalyticsOverview, EncroachmentCase } from '../types';
import {
  AlertBanner,
  LegalDisclaimerBanner,
  LoadingSpinner,
  PageHeader,
  RiskBadge,
  StatusBadge,
} from '../components/UI';
import { formatArea } from '../utils/format';

const RISK_COLORS: Record<string, string> = {
  CRITICAL: '#ef4444',
  HIGH: '#f97316',
  MEDIUM: '#eab308',
  LOW: '#10b981',
};

export const OverviewPage: React.FC = () => {
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [riskDist, setRiskDist] = useState<Array<{ category: string; count: number }>>([]);
  const [districtData, setDistrictData] = useState<Array<{ district: string; cases: number; affected_area_sqm: number }>>([]);
  const [recentCases, setRecentCases] = useState<EncroachmentCase[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const load = async () => {
      try {
        const [ov, rd, geo, cs] = await Promise.all([
          api.get('/analytics/overview'),
          api.get('/analytics/risk-distribution'),
          api.get('/analytics/geographical'),
          api.get('/encroachment/cases?page=1&page_size=6&sort_by=risk_score&sort_dir=desc'),
        ]);
        setOverview(ov.data);
        setRiskDist(rd.data.by_risk_category || []);
        setDistrictData(geo.data.by_district || []);
        setRecentCases(cs.data.items || []);
      } catch {
        setError('Failed to load overview metrics from backend.');
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  if (loading) return <LoadingSpinner label="Loading TerraWatch overview..." />;
  if (error || !overview) return <AlertBanner type="error" message={error || 'Unable to load dashboard.'} />;

  const kpis = [
    { label: 'Monitored Parcels', value: overview.total_monitored_parcels, sub: `${overview.total_restricted_zones} restricted zones`, icon: Layers, tone: 'text-emerald-400' },
    { label: 'Monitored Area', value: formatArea(overview.total_monitored_area_sqm), sub: 'Projected UTM CRS', icon: Maximize2, tone: 'text-blue-400' },
    { label: 'Detected Buildings', value: overview.total_detected_buildings, sub: `${overview.newly_detected_buildings} newly detected`, icon: Building2, tone: 'text-slate-200' },
    { label: 'Potential Cases', value: overview.potential_encroachment_cases, sub: `Avg risk ${overview.avg_risk_score.toFixed(1)}`, icon: FileWarning, tone: 'text-orange-400' },
    { label: 'Critical Risk Cases', value: overview.critical_cases, sub: `${overview.high_cases} high risk`, icon: ShieldAlert, tone: 'text-red-400' },
    { label: 'Under Verification', value: overview.cases_under_verification, sub: `${overview.verified_cases} verified`, icon: Clock, tone: 'text-amber-300' },
    { label: 'Resolved Cases', value: overview.resolved_cases, sub: `${overview.dismissed_cases} dismissed`, icon: CheckCircle2, tone: 'text-emerald-400' },
    { label: 'Affected Area', value: formatArea(overview.potentially_affected_area_sqm), sub: 'Calculated polygon overlap', icon: AlertTriangle, tone: 'text-orange-400' },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Command Overview"
        subtitle="Live land parcel monitoring metrics computed directly from persisted spatial records."
        actions={
          <>
            <Link to="/gis-map" className="tw-btn-primary">
              <MapIcon className="h-4 w-4" /> Open GIS Map
            </Link>
            <Link to="/cases" className="tw-btn-secondary">
              Review Cases
            </Link>
          </>
        }
      />

      <LegalDisclaimerBanner compact />

      {/* KPI Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {kpis.map((k) => {
          const Icon = k.icon;
          return (
            <div key={k.label} className="tw-card p-4">
              <div className="flex items-start justify-between">
                <div>
                  <p className="text-xs font-medium uppercase tracking-wider text-slate-400">{k.label}</p>
                  <p className="mt-2 text-2xl font-bold text-white">{k.value}</p>
                  <p className="mt-1 text-xs text-slate-500">{k.sub}</p>
                </div>
                <div className={`rounded-lg bg-navy-800 p-2 ${k.tone}`}>
                  <Icon className="h-5 w-5" />
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-5">
        <div className="tw-card p-5 lg:col-span-2">
          <h2 className="mb-4 text-sm font-semibold text-white">Cases by Risk Category</h2>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={riskDist} dataKey="count" nameKey="category" innerRadius={50} outerRadius={80} paddingAngle={3}>
                  {riskDist.map((entry) => (
                    <Cell key={entry.category} fill={RISK_COLORS[entry.category] || '#64748b'} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155', borderRadius: 8, color: '#f1f5f9' }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="mt-2 flex flex-wrap justify-center gap-3 text-xs">
            {riskDist.map((r) => (
              <span key={r.category} className="flex items-center gap-1.5 text-slate-300">
                <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: RISK_COLORS[r.category] }} />
                {r.category}: {r.count}
              </span>
            ))}
          </div>
        </div>

        <div className="tw-card p-5 lg:col-span-3">
          <h2 className="mb-4 text-sm font-semibold text-white">Potential Cases by District</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={districtData} margin={{ top: 8, right: 12, left: -12, bottom: 24 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="district" tick={{ fill: '#94a3b8', fontSize: 11 }} angle={-15} textAnchor="end" interval={0} />
                <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} allowDecimals={false} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155', borderRadius: 8, color: '#f1f5f9' }}
                />
                <Bar dataKey="cases" name="Potential Cases" fill="#f97316" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Priority Cases Table */}
      <div className="tw-card overflow-hidden">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-3.5">
          <h2 className="text-sm font-semibold text-white">Highest-Risk Potential Cases</h2>
          <Link to="/cases" className="text-xs font-medium text-emerald-400 hover:underline">
            View all cases →
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-navy-900/70 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Case</th>
                <th className="px-4 py-3">Parcel</th>
                <th className="px-4 py-3">Overlap</th>
                <th className="px-4 py-3">Risk</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {recentCases.map((c) => (
                <tr key={c.id} className="hover:bg-navy-800/40">
                  <td className="px-4 py-3 font-mono text-xs font-semibold text-white">{c.case_code}</td>
                  <td className="px-4 py-3 text-xs text-slate-300">
                    <div>{c.parcel_code}</div>
                    <div className="text-slate-500">{c.district}</div>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-300">
                    {c.overlap_area_sqm.toFixed(1)} m² ({c.overlap_percentage.toFixed(1)}%)
                  </td>
                  <td className="px-4 py-3">
                    <RiskBadge category={c.risk_category} score={c.risk_score} />
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={c.status} />
                  </td>
                  <td className="px-4 py-3">
                    <Link to={`/cases/${c.id}`} className="text-xs font-medium text-emerald-400 hover:underline">
                      Inspect
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};
