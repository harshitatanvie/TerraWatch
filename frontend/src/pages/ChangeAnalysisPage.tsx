import React, { useEffect, useState } from 'react';
import { AlertTriangle, GitCompare, Play } from 'lucide-react';
import { api, extractApiError } from '../services/api';
import { useAuth } from '../contexts/AuthContext';
import { ChangeComparison, Parcel, SatelliteImage } from '../types';
import { AlertBanner, EmptyState, LoadingSpinner, PageHeader } from '../components/UI';

export const ChangeAnalysisPage: React.FC = () => {
  const { canEdit } = useAuth();
  const [comparisons, setComparisons] = useState<ChangeComparison[]>([]);
  const [parcels, setParcels] = useState<Parcel[]>([]);
  const [images, setImages] = useState<SatelliteImage[]>([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [banner, setBanner] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  const [parcelId, setParcelId] = useState('');
  const [histDate, setHistDate] = useState('2025-01-15');
  const [recentDate, setRecentDate] = useState('2026-12-01');

  const load = async () => {
    setLoading(true);
    try {
      const [c, p, i] = await Promise.all([
        api.get('/change-detection?page_size=25'),
        api.get('/parcels?page_size=100'),
        api.get('/imagery?georeferenced_only=true&page_size=50'),
      ]);
      setComparisons(c.data.items || []);
      setParcels(p.data.items || []);
      setImages(i.data.items || []);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const runComparison = async () => {
    setRunning(true);
    setBanner(null);
    try {
      const georef = images.filter((im) => !parcelId || im.parcel_id === parcelId);
      const resp = await api.post('/change-detection/run', {
        parcel_id: parcelId || undefined,
        historical_image_id: georef.length >= 2 ? georef[georef.length - 1].id : undefined,
        recent_image_id: georef.length >= 2 ? georef[0].id : undefined,
        historical_date: histDate,
        recent_date: recentDate,
      });
      setBanner({
        type: 'success',
        message: `Comparison ${resp.data.comparison_code}: +${resp.data.new_buildings_count} new, -${resp.data.removed_buildings_count} removed, ${resp.data.modified_buildings_count} modified.`,
      });
      load();
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    } finally {
      setRunning(false);
    }
  };

  if (loading) return <LoadingSpinner label="Loading temporal change comparisons..." />;

  const histPreview = images.find((im) => im.acquisition_date <= '2025-06-01');
  const recentPreview = images.find((im) => im.acquisition_date >= '2026-01-01');

  return (
    <div className="space-y-4">
      <PageHeader
        title="Temporal Change Analysis"
        subtitle="Compare historical and recent building footprints (primary) with OpenCV image-difference evidence and uncertainty checks."
      />

      {banner && <AlertBanner type={banner.type} message={banner.message} onClose={() => setBanner(null)} />}

      {/* Side-by-side synthetic georef previews when available */}
      {histPreview && recentPreview && (
        <div className="tw-card p-5">
          <h2 className="mb-3 text-sm font-semibold text-white">Paired Georeferenced Imagery Comparison</h2>
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div>
              <div className="mb-1.5 text-xs font-medium text-slate-400">
                Historical Baseline · {histPreview.acquisition_date} ({histPreview.image_code})
              </div>
              <img src={histPreview.preview_url || ''} alt="Historical" className="h-56 w-full rounded-lg border border-slate-700 object-cover" />
            </div>
            <div>
              <div className="mb-1.5 text-xs font-medium text-orange-400">
                Recent Capture · {recentPreview.acquisition_date} ({recentPreview.image_code})
              </div>
              <img src={recentPreview.preview_url || ''} alt="Recent" className="h-56 w-full rounded-lg border border-orange-500/40 object-cover" />
            </div>
          </div>
        </div>
      )}

      {/* Run comparison controls */}
      {canEdit && (
        <div className="tw-card flex flex-wrap items-end gap-3 p-4">
          <div className="min-w-[180px]">
            <label className="mb-1 block text-xs text-slate-400">Parcel Scope</label>
            <select className="tw-select w-full" value={parcelId} onChange={(e) => setParcelId(e.target.value)}>
              <option value="">All Monitored Parcels</option>
              {parcels.map((p) => (
                <option key={p.id} value={p.id}>{p.parcel_code}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Historical Date</label>
            <input type="date" className="tw-input" value={histDate} onChange={(e) => setHistDate(e.target.value)} />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Recent Date</label>
            <input type="date" className="tw-input" value={recentDate} onChange={(e) => setRecentDate(e.target.value)} />
          </div>
          <button onClick={runComparison} disabled={running} className="tw-btn-primary">
            <Play className="h-4 w-4" />
            {running ? 'Comparing...' : 'Run Change Analysis'}
          </button>
        </div>
      )}

      {comparisons.length === 0 ? (
        <EmptyState title="No temporal comparisons yet" description="Run a comparison above to quantify newly appearing, modified, and removed structures." />
      ) : (
        <div className="space-y-3">
          {comparisons.map((c) => (
            <div key={c.id} className="tw-card p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <GitCompare className="h-5 w-5 text-emerald-400" />
                  <span className="font-mono text-sm font-bold text-white">{c.comparison_code}</span>
                  <span className="text-xs text-slate-400">
                    {c.historical_date} → {c.recent_date}
                  </span>
                </div>
                {c.uncertainty_flag && (
                  <span className="inline-flex items-center gap-1 rounded-full border border-amber-500/40 bg-amber-500/10 px-2.5 py-0.5 text-xs text-amber-300">
                    <AlertTriangle className="h-3.5 w-3.5" /> Uncertainty Flagged
                  </span>
                )}
              </div>

              <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-5 text-center">
                <div className="rounded-lg bg-navy-900 p-3">
                  <div className="text-xl font-bold text-orange-400">+{c.new_buildings_count}</div>
                  <div className="text-[11px] text-slate-400">New</div>
                </div>
                <div className="rounded-lg bg-navy-900 p-3">
                  <div className="text-xl font-bold text-amber-300">{c.modified_buildings_count}</div>
                  <div className="text-[11px] text-slate-400">Modified</div>
                </div>
                <div className="rounded-lg bg-navy-900 p-3">
                  <div className="text-xl font-bold text-slate-300">-{c.removed_buildings_count}</div>
                  <div className="text-[11px] text-slate-400">Removed</div>
                </div>
                <div className="rounded-lg bg-navy-900 p-3">
                  <div className="text-xl font-bold text-emerald-400">{Math.round(c.net_area_change_sqm)} m²</div>
                  <div className="text-[11px] text-slate-400">Net Area Δ</div>
                </div>
                <div className="rounded-lg bg-navy-900 p-3">
                  <div className="text-xl font-bold text-blue-400">
                    {c.pixel_diff_pct !== null && c.pixel_diff_pct !== undefined ? `${c.pixel_diff_pct}%` : '—'}
                  </div>
                  <div className="text-[11px] text-slate-400">Pixel Diff</div>
                </div>
              </div>

              {c.uncertainty_reasons && c.uncertainty_reasons.length > 0 && (
                <ul className="mt-3 list-disc space-y-1 pl-5 text-xs text-amber-200/80">
                  {c.uncertainty_reasons.map((r, idx) => (
                    <li key={idx}>{r}</li>
                  ))}
                </ul>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
