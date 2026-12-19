import React, { useEffect, useState } from 'react';
import { Cpu, Play, ScanSearch, Upload } from 'lucide-react';
import { api, extractApiError } from '../services/api';
import { useAuth } from '../contexts/AuthContext';
import { DetectedBuilding, DetectionRun } from '../types';
import { AlertBanner, LoadingSpinner, PageHeader } from '../components/UI';

export const DetectionPage: React.FC = () => {
  const { canEdit } = useAuth();
  const [modelStatus, setModelStatus] = useState<{
    configured_model_path: string | null;
    checkpoint_available: boolean;
    mode: string;
    warning?: string | null;
  } | null>(null);
  const [runs, setRuns] = useState<DetectionRun[]>([]);
  const [buildings, setBuildings] = useState<DetectedBuilding[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<{ type: 'success' | 'error' | 'info'; message: string } | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const [ms, r, b] = await Promise.all([
        api.get('/detection/model-status'),
        api.get('/detection/runs?page_size=25'),
        api.get('/detection/buildings?page_size=50'),
      ]);
      setModelStatus(ms.data);
      setRuns(r.data.items || []);
      setBuildings(b.data.items || []);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const runDetection = async () => {
    setBusy(true);
    setBanner(null);
    try {
      const resp = await api.post('/detection/run', { confidence_threshold: 0.35 });
      setBanner({
        type: 'info',
        message: `Run ${resp.data.run_code} completed in ${resp.data.mode} (${resp.data.buildings_detected} footprints).`,
      });
      load();
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    } finally {
      setBusy(false);
    }
  };

  const runSpatialAnalysis = async () => {
    setBusy(true);
    setBanner(null);
    try {
      const resp = await api.post('/encroachment/analyze', {
        boundary_tolerance_m: 1.0,
        proximity_threshold_m: 10.0,
        include_proximity_alerts: true,
      });
      setBanner({
        type: 'success',
        message: `Spatial analysis complete: ${resp.data.intersections_found} intersections, ${resp.data.cases_created} new cases, ${resp.data.cases_updated} updated.`,
      });
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    } finally {
      setBusy(false);
    }
  };

  const handleFootprintUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setBanner(null);
    try {
      const form = new FormData();
      form.append('file', file);
      form.append('change_status', 'NEW');
      const resp = await api.post('/detection/upload-footprints', form);
      setBanner({
        type: 'success',
        message: `Uploaded ${resp.data.buildings_created} building footprint(s). Click "Run Spatial Analysis" to check intersections.`,
      });
      load();
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    } finally {
      setBusy(false);
      e.target.value = '';
    }
  };

  if (loading) return <LoadingSpinner label="Loading AI detection adapter..." />;

  return (
    <div className="space-y-4">
      <PageHeader
        title="AI Building Detection"
        subtitle="Tiled YOLO building-footprint inference adapter with overlap NMS and explicit DEMO MODE separation."
        actions={
          canEdit && (
            <>
              <label className="tw-btn-secondary cursor-pointer">
                <Upload className="h-4 w-4" /> Upload Footprints
                <input type="file" accept=".geojson,.json,.kml,.zip" className="hidden" onChange={handleFootprintUpload} />
              </label>
              <button onClick={runDetection} disabled={busy} className="tw-btn-secondary">
                <Cpu className="h-4 w-4" /> Run Detection
              </button>
              <button onClick={runSpatialAnalysis} disabled={busy} className="tw-btn-primary">
                <Play className="h-4 w-4" /> Run Spatial Analysis
              </button>
            </>
          )
        }
      />

      {banner && <AlertBanner type={banner.type} message={banner.message} onClose={() => setBanner(null)} />}

      {/* Model Adapter Status */}
      {modelStatus && (
        <div className={`tw-card border-l-4 p-4 ${modelStatus.checkpoint_available ? 'border-l-emerald-500' : 'border-l-orange-500'}`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <ScanSearch className={`h-5 w-5 ${modelStatus.checkpoint_available ? 'text-emerald-400' : 'text-orange-400'}`} />
              <div>
                <div className="text-sm font-semibold text-white">
                  Adapter Mode: <span className={modelStatus.checkpoint_available ? 'text-emerald-400' : 'text-orange-400'}>{modelStatus.mode}</span>
                </div>
                <div className="text-xs text-slate-400">
                  Checkpoint: {modelStatus.configured_model_path || 'Not configured (YOLO_MODEL_PATH env var empty)'}
                </div>
              </div>
            </div>
          </div>
          {modelStatus.warning && (
            <p className="mt-2 text-xs leading-relaxed text-orange-200/90">{modelStatus.warning}</p>
          )}
        </div>
      )}

      {/* Runs History */}
      <div className="tw-card overflow-x-auto">
        <div className="border-b border-slate-800 px-5 py-3 text-sm font-semibold text-white">
          Detection Runs ({runs.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead className="bg-navy-900/70 uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Run Code</th>
              <th className="px-4 py-3">Mode</th>
              <th className="px-4 py-3">Model / Source</th>
              <th className="px-4 py-3">Tiles</th>
              <th className="px-4 py-3">Footprints</th>
              <th className="px-4 py-3">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {runs.map((r) => (
              <tr key={r.id} className="hover:bg-navy-800/40">
                <td className="px-4 py-2.5 font-mono text-emerald-400">{r.run_code}</td>
                <td className="px-4 py-2.5">
                  <span className={`rounded px-2 py-0.5 text-[10px] font-semibold ${r.mode === 'MODEL_INFERENCE' ? 'bg-emerald-500/15 text-emerald-300' : 'bg-orange-500/15 text-orange-300'}`}>
                    {r.mode}
                  </span>
                </td>
                <td className="px-4 py-2.5 text-slate-300">{r.model_name}</td>
                <td className="px-4 py-2.5 text-slate-400">{r.tiles_processed}</td>
                <td className="px-4 py-2.5 font-semibold text-white">{r.buildings_detected}</td>
                <td className="px-4 py-2.5 text-emerald-400">{r.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Detected Buildings */}
      <div className="tw-card overflow-x-auto">
        <div className="border-b border-slate-800 px-5 py-3 text-sm font-semibold text-white">
          Persisted Building Footprints ({buildings.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead className="bg-navy-900/70 uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Code</th>
              <th className="px-4 py-3">Label</th>
              <th className="px-4 py-3">Area</th>
              <th className="px-4 py-3">Confidence</th>
              <th className="px-4 py-3">Change Status</th>
              <th className="px-4 py-3">Source</th>
              <th className="px-4 py-3">Date</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/70">
            {buildings.map((b) => (
              <tr key={b.id} className="hover:bg-navy-800/40">
                <td className="px-4 py-2.5 font-mono text-white">{b.building_code}</td>
                <td className="px-4 py-2.5 text-slate-300">{b.label}</td>
                <td className="px-4 py-2.5 text-slate-200">{Math.round(b.area_sqm)} m²</td>
                <td className="px-4 py-2.5 text-slate-200">{Math.round(b.confidence * 100)}%</td>
                <td className="px-4 py-2.5">
                  <span className={`rounded px-2 py-0.5 text-[10px] font-semibold ${b.change_status === 'NEW' ? 'bg-orange-500/20 text-orange-300' : 'bg-slate-700 text-slate-300'}`}>
                    {b.change_status}
                  </span>
                </td>
                <td className="px-4 py-2.5 text-slate-400">{b.source}</td>
                <td className="px-4 py-2.5 text-slate-400">{b.detected_date}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
