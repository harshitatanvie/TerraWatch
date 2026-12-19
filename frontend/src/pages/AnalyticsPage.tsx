import React, { useEffect, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../services/api';
import { LoadingSpinner, PageHeader } from '../components/UI';

const PALETTE = ['#10b981', '#3b82f6', '#f97316', '#ef4444', '#a855f7', '#eab308'];

export const AnalyticsPage: React.FC = () => {
  const [riskDist, setRiskDist] = useState<{
    by_risk_category: Array<{ category: string; count: number }>;
    by_status: Array<{ status: string; count: number }>;
    by_land_classification: Array<{ classification: string; count: number }>;
  } | null>(null);
  const [trends, setTrends] = useState<{
    monthly_case_trends: Array<{ month: string; cases: number; affected_area_sqm: number }>;
    building_detection_trends: Array<{ month: string; total: number; new: number }>;
  } | null>(null);
  const [geo, setGeo] = useState<{
    by_district: Array<{ district: string; cases: number; affected_area_sqm: number }>;
    by_parcel: Array<{ parcel_code: string; affected_area_sqm: number; cases: number }>;
  } | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      api.get('/analytics/risk-distribution'),
      api.get('/analytics/trends'),
      api.get('/analytics/geographical'),
    ])
      .then(([rd, tr, ge]) => {
        setRiskDist(rd.data);
        setTrends(tr.data);
        setGeo(ge.data);
      })
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingSpinner label="Aggregating database analytics..." />;

  const tooltipStyle = { backgroundColor: '#0f172a', border: '1px solid #334155', borderRadius: 8, color: '#f1f5f9' };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Risk Analytics"
        subtitle="All charts are queried dynamically from persisted parcels, detections, and computed spatial intersections."
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="tw-card p-5">
          <h2 className="mb-3 text-sm font-semibold text-white">Monthly Potential Case Trends</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trends?.monthly_case_trends || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="month" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} allowDecimals={false} />
                <Tooltip contentStyle={tooltipStyle} />
                <Area type="monotone" dataKey="cases" stroke="#f97316" fill="#f97316" fillOpacity={0.2} name="Cases" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="tw-card p-5">
          <h2 className="mb-3 text-sm font-semibold text-white">Newly Detected Buildings Over Time</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={trends?.building_detection_trends || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="month" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} allowDecimals={false} />
                <Tooltip contentStyle={tooltipStyle} />
                <Legend />
                <Line type="monotone" dataKey="total" stroke="#3b82f6" strokeWidth={2} name="Total" />
                <Line type="monotone" dataKey="new" stroke="#f97316" strokeWidth={2} name="New" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="tw-card p-5">
          <h2 className="mb-3 text-sm font-semibold text-white">Cases by Land Classification</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={riskDist?.by_land_classification || []} dataKey="count" nameKey="classification" outerRadius={85}>
                  {(riskDist?.by_land_classification || []).map((_, idx) => (
                    <Cell key={idx} fill={PALETTE[idx % PALETTE.length]} />
                  ))}
                </Pie>
                <Tooltip contentStyle={tooltipStyle} />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="tw-card p-5">
          <h2 className="mb-3 text-sm font-semibold text-white">Affected Area by Parcel (m²)</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={geo?.by_parcel || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="parcel_code" tick={{ fill: '#94a3b8', fontSize: 10 }} />
                <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="affected_area_sqm" name="Affected m²" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="tw-card p-5 lg:col-span-2">
          <h2 className="mb-3 text-sm font-semibold text-white">Case Verification Status Distribution</h2>
          <div className="h-60">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={riskDist?.by_status || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                <XAxis dataKey="status" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} allowDecimals={false} />
                <Tooltip contentStyle={tooltipStyle} />
                <Bar dataKey="count" name="Cases" fill="#3b82f6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
};
