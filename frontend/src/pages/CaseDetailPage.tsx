import React, { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { GeoJSON, MapContainer, TileLayer } from 'react-leaflet';
import { ArrowLeft, Download, FileDown, Upload } from 'lucide-react';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, extractApiError } from '../services/api';
import { useAuth } from '../contexts/AuthContext';
import { EncroachmentCase, User } from '../types';
import {
  AlertBanner,
  LegalDisclaimerBanner,
  LoadingSpinner,
  PageHeader,
  RiskBadge,
  StatusBadge,
} from '../components/UI';
import { formatBytes, formatDate, humanizeLabel } from '../utils/format';

export const CaseDetailPage: React.FC = () => {
  const { caseId } = useParams<{ caseId: string }>();
  const { canEdit } = useAuth();
  const [data, setData] = useState<EncroachmentCase | null>(null);
  const [officers, setOfficers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [banner, setBanner] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  const [nextStatus, setNextStatus] = useState('UNDER_REVIEW');
  const [remarks, setRemarks] = useState('');
  const [reason, setReason] = useState('');
  const [verifRef, setVerifRef] = useState('');
  const [assignId, setAssignId] = useState('');
  const [saving, setSaving] = useState(false);

  const load = async () => {
    if (!caseId) return;
    setLoading(true);
    try {
      const resp = await api.get(`/encroachment/cases/${caseId}`);
      setData(resp.data);
      setNextStatus(resp.data.status);
      setRemarks(resp.data.officer_remarks || '');
      setReason(resp.data.decision_reason || '');
      setVerifRef(resp.data.verification_reference || '');
      setAssignId(resp.data.assigned_officer_id || '');
      if (canEdit) {
        const uResp = await api.get('/users').catch(() => ({ data: { items: [] } }));
        setOfficers((uResp.data.items || []).filter((u: User) => u.role !== 'VIEWER'));
      }
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err, 'Unable to load case details.') });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [caseId]);

  const handleStatusSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!data) return;
    if ((nextStatus === 'DISMISSED' || nextStatus === 'RESOLVED') && !reason.trim()) {
      setBanner({ type: 'error', message: `A reason is required when setting status to ${nextStatus}.` });
      return;
    }
    setSaving(true);
    setBanner(null);
    try {
      const resp = await api.put(`/encroachment/cases/${data.id}/status`, {
        status: nextStatus,
        officer_remarks: remarks,
        decision_reason: reason,
        verification_reference: verifRef,
      });
      setData(resp.data);
      setBanner({ type: 'success', message: `Case updated to ${nextStatus} and logged in audit trail.` });
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    } finally {
      setSaving(false);
    }
  };

  const handleAssign = async () => {
    if (!data || !assignId) return;
    try {
      const resp = await api.post(`/encroachment/cases/${data.id}/assign`, { officer_id: assignId });
      setData(resp.data);
      setBanner({ type: 'success', message: 'Officer assigned and notified.' });
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    }
  };

  const handleEvidenceUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !data) return;
    try {
      const form = new FormData();
      form.append('file', file);
      form.append('evidence_type', 'FIELD_PHOTO');
      form.append('caption', `Uploaded via Case Detail (${file.name})`);
      await api.post(`/encroachment/cases/${data.id}/evidence`, form);
      setBanner({ type: 'success', message: `Uploaded evidence file '${file.name}'.` });
      load();
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    } finally {
      e.target.value = '';
    }
  };

  const exportCasePdf = async () => {
    if (!data) return;
    try {
      const resp = await api.post('/reports/generate', {
        report_type: 'CASE',
        export_format: 'PDF',
        case_id: data.id,
        title: `Case Report — ${data.case_code}`,
      });
      const dl = await api.get(resp.data.download_url.replace('/api', ''), { responseType: 'blob' });
      const url = URL.createObjectURL(dl.data);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${data.case_code}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    }
  };

  if (loading) return <LoadingSpinner label="Loading case evidence & spatial geometries..." />;
  if (!data) return <AlertBanner type="error" message="Case not found." />;

  const factorChartData = data.risk_assessment
    ? Object.entries(data.risk_assessment.factors).map(([key, val]) => ({
        name: humanizeLabel(key),
        contribution: val.contribution,
        raw: val.raw_score,
      }))
    : [];

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2 text-xs text-slate-400">
        <Link to="/cases" className="inline-flex items-center gap-1 hover:text-emerald-400">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Cases
        </Link>
      </div>

      <PageHeader
        title={`Case ${data.case_code}`}
        subtitle={`Parcel ${data.parcel_code} (${data.parcel_name}) · Building ${data.building_code}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <RiskBadge category={data.risk_category} score={data.risk_score} />
            <StatusBadge status={data.status} />
            {canEdit && (
              <button onClick={exportCasePdf} className="tw-btn-secondary">
                <FileDown className="h-4 w-4" /> Export PDF
              </button>
            )}
          </div>
        }
      />

      <LegalDisclaimerBanner compact />
      {banner && <AlertBanner type={banner.type} message={banner.message} onClose={() => setBanner(null)} />}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-3">
        {/* Mini Map + Metrics */}
        <div className="space-y-4 xl:col-span-2">
          <div className="tw-card overflow-hidden h-80">
            <MapContainer
              center={[data.centroid_lat, data.centroid_lon]}
              zoom={18}
              className="h-full w-full"
            >
              <TileLayer
                attribution="&copy; OpenStreetMap contributors"
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              />
              {data.parcel_geom_geojson && (
                <GeoJSON
                  data={{ type: 'Feature', geometry: data.parcel_geom_geojson, properties: {} } as GeoJSON.Feature}
                  style={{ color: '#10b981', weight: 2.5, fillColor: '#10b981', fillOpacity: 0.14 }}
                />
              )}
              {data.building_geom_geojson && (
                <GeoJSON
                  data={{ type: 'Feature', geometry: data.building_geom_geojson, properties: {} } as GeoJSON.Feature}
                  style={{ color: '#f97316', weight: 2, fillColor: '#f97316', fillOpacity: 0.35 }}
                />
              )}
              {data.overlap_geom_geojson && (
                <GeoJSON
                  data={{ type: 'Feature', geometry: data.overlap_geom_geojson, properties: {} } as GeoJSON.Feature}
                  style={{ color: '#ef4444', weight: 3, fillColor: '#ef4444', fillOpacity: 0.65 }}
                />
              )}
            </MapContainer>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 text-xs">
            <div className="tw-card p-3.5">
              <div className="text-slate-400">Overlap Area</div>
              <div className="mt-1 text-lg font-bold text-red-400">{data.overlap_area_sqm.toFixed(1)} m²</div>
            </div>
            <div className="tw-card p-3.5">
              <div className="text-slate-400">Overlap %</div>
              <div className="mt-1 text-lg font-bold text-orange-400">{data.overlap_percentage.toFixed(1)}%</div>
            </div>
            <div className="tw-card p-3.5">
              <div className="text-slate-400">Building Area</div>
              <div className="mt-1 text-lg font-bold text-white">{data.building_area_sqm.toFixed(1)} m²</div>
            </div>
            <div className="tw-card p-3.5">
              <div className="text-slate-400">Confidence</div>
              <div className="mt-1 text-lg font-bold text-emerald-400">{Math.round(data.detection_confidence * 100)}%</div>
            </div>
          </div>

          {/* Explainable Risk Breakdown */}
          {data.risk_assessment && (
            <div className="tw-card p-5 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-white">Explainable Risk Assessment</h2>
                <span className="text-xs text-slate-400">
                  Quality: <strong className="text-slate-200">{data.risk_assessment.data_quality_label}</strong>
                  {data.risk_assessment.is_provisional && ' · PROVISIONAL'}
                </span>
              </div>
              <p className="text-xs leading-relaxed text-slate-300">{data.risk_assessment.explanation}</p>
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={factorChartData} layout="vertical" margin={{ left: 40, right: 16 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis type="number" tick={{ fill: '#94a3b8', fontSize: 11 }} />
                    <YAxis type="category" dataKey="name" width={120} tick={{ fill: '#cbd5e1', fontSize: 11 }} />
                    <Tooltip
                      contentStyle={{ backgroundColor: '#0f172a', border: '1px solid #334155', borderRadius: 8, color: '#f1f5f9' }}
                    />
                    <Bar dataKey="contribution" name="Weighted Points" fill="#10b981" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <div className="space-y-1.5 text-xs text-slate-400">
                {Object.entries(data.risk_assessment.factors).map(([k, f]) => (
                  <div key={k} className="flex justify-between gap-2 border-b border-slate-800/60 pb-1">
                    <span className="font-medium text-slate-200">{humanizeLabel(k)} ({Math.round(f.weight * 100)}%)</span>
                    <span className="text-right">{f.detail} → <strong className="text-emerald-400">+{f.contribution}</strong></span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Right Workflow Column */}
        <div className="space-y-4">
          {canEdit && (
            <form onSubmit={handleStatusSave} className="tw-card p-5 space-y-3">
              <h2 className="text-sm font-semibold text-white">Verification &amp; Status Workflow</h2>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Case Status</label>
                <select className="tw-select w-full" value={nextStatus} onChange={(e) => setNextStatus(e.target.value)}>
                  <option value="NEW">New</option>
                  <option value="UNDER_REVIEW">Under Review</option>
                  <option value="VERIFICATION_REQUIRED">Verification Required</option>
                  <option value="VERIFIED">Verified</option>
                  <option value="DISMISSED">Dismissed</option>
                  <option value="RESOLVED">Resolved</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Official Verification Ref</label>
                <input className="tw-input" placeholder="e.g. REV-2026-042" value={verifRef} onChange={(e) => setVerifRef(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-400">Officer Remarks</label>
                <textarea rows={2} className="tw-input" value={remarks} onChange={(e) => setRemarks(e.target.value)} />
              </div>
              {(nextStatus === 'DISMISSED' || nextStatus === 'RESOLVED') && (
                <div>
                  <label className="mb-1 block text-xs text-orange-300">Mandatory Reason *</label>
                  <textarea rows={2} className="tw-input border-orange-500/40" required value={reason} onChange={(e) => setReason(e.target.value)} />
                </div>
              )}
              <button type="submit" disabled={saving} className="tw-btn-primary w-full">
                {saving ? 'Saving...' : 'Update Case Status'}
              </button>

              {officers.length > 0 && (
                <div className="border-t border-slate-800 pt-3">
                  <label className="mb-1 block text-xs text-slate-400">Assign Land Officer</label>
                  <div className="flex gap-2">
                    <select className="tw-select flex-1" value={assignId} onChange={(e) => setAssignId(e.target.value)}>
                      <option value="">Select officer...</option>
                      {officers.map((o) => (
                        <option key={o.id} value={o.id}>{o.full_name}</option>
                      ))}
                    </select>
                    <button type="button" onClick={handleAssign} className="tw-btn-secondary">Assign</button>
                  </div>
                </div>
              )}
            </form>
          )}

          {/* Evidence */}
          <div className="tw-card p-5 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">Evidence Files</h2>
              {canEdit && (
                <label className="cursor-pointer text-xs font-medium text-emerald-400 hover:underline inline-flex items-center gap-1">
                  <Upload className="h-3.5 w-3.5" /> Upload
                  <input type="file" className="hidden" onChange={handleEvidenceUpload} />
                </label>
              )}
            </div>
            {(data.evidence || []).length === 0 ? (
              <p className="text-xs text-slate-500">No field photos or verification documents uploaded.</p>
            ) : (
              <div className="space-y-2">
                {data.evidence?.map((ev) => (
                  <div key={ev.id} className="flex items-center justify-between rounded-lg bg-navy-900 p-2.5 text-xs">
                    <div className="min-w-0">
                      <div className="truncate font-medium text-slate-200">{ev.filename}</div>
                      <div className="text-[10px] text-slate-500">{ev.evidence_type} · {formatBytes(ev.file_size_bytes)}</div>
                    </div>
                    <a href={ev.download_url} className="text-emerald-400 hover:text-emerald-300" title="Download">
                      <Download className="h-4 w-4" />
                    </a>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Audit History */}
          <div className="tw-card p-5 space-y-3">
            <h2 className="text-sm font-semibold text-white">Verification History</h2>
            <div className="max-h-72 space-y-2 overflow-y-auto">
              {(data.history || []).map((h) => (
                <div key={h.id} className="rounded-lg border border-slate-800 bg-navy-900/70 p-2.5 text-xs">
                  <div className="flex items-center justify-between text-slate-400">
                    <span className="font-semibold text-emerald-400">{humanizeLabel(h.action)}</span>
                    <span className="text-[10px]">{formatDate(h.created_at)}</span>
                  </div>
                  <div className="mt-1 text-slate-200">{h.remarks}</div>
                  <div className="mt-0.5 text-[10px] text-slate-500">By {h.actor_name}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
