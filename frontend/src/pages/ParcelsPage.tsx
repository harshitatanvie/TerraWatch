import React, { useEffect, useState } from 'react';
import { Eye, Plus, Search, Trash2, Upload, X } from 'lucide-react';
import { api, extractApiError } from '../services/api';
import { useAuth } from '../contexts/AuthContext';
import { Parcel } from '../types';
import {
  AlertBanner,
  EmptyState,
  LoadingSpinner,
  PageHeader,
  StatusBadge,
} from '../components/UI';
import { formatArea, formatDate, humanizeLabel } from '../utils/format';

export const ParcelsPage: React.FC = () => {
  const { canEdit, isAdmin } = useAuth();
  const [parcels, setParcels] = useState<Parcel[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [banner, setBanner] = useState<{ type: 'success' | 'error'; message: string } | null>(null);
  const [showUpload, setShowUpload] = useState(false);
  const [selected, setSelected] = useState<Parcel | null>(null);

  // Upload state
  const [file, setFile] = useState<File | null>(null);
  const [parcelCode, setParcelCode] = useState('');
  const [name, setName] = useState('');
  const [ownershipCategory, setOwnershipCategory] = useState('GOVERNMENT_LAND');
  const [stateName, setStateName] = useState('Karnataka (Demo)');
  const [district, setDistrict] = useState('Bengaluru North (Demo)');
  const [locality, setLocality] = useState('');
  const [sourceCrs, setSourceCrs] = useState('EPSG:4326');
  const [uploading, setUploading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page_size: '100' });
      if (search.trim()) params.set('search', search.trim());
      if (category) params.set('category', category);
      const resp = await api.get(`/parcels?${params.toString()}`);
      setParcels(resp.data.items || []);
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err, 'Failed to load land parcels.') });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [category]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setBanner({ type: 'error', message: 'Please select a GeoJSON, KML, or Shapefile ZIP file.' });
      return;
    }
    setUploading(true);
    setBanner(null);
    try {
      const form = new FormData();
      form.append('file', file);
      if (parcelCode.trim()) form.append('parcel_code', parcelCode.trim());
      if (name.trim()) form.append('name', name.trim());
      form.append('ownership_category', ownershipCategory);
      form.append('state', stateName);
      form.append('district', district);
      form.append('locality', locality);
      form.append('source_crs', sourceCrs);
      const resp = await api.post('/parcels/upload', form);
      setBanner({
        type: 'success',
        message: `Uploaded ${resp.data.created_count} parcel(s). Skipped ${resp.data.skipped_duplicates_count} duplicate(s).`,
      });
      setShowUpload(false);
      setFile(null);
      setParcelCode('');
      setName('');
      load();
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err, 'Boundary upload failed.') });
    } finally {
      setUploading(false);
    }
  };

  const viewDetails = async (id: string) => {
    try {
      const resp = await api.get(`/parcels/${id}`);
      setSelected(resp.data);
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    }
  };

  const handleVerifyStatus = async (parcel: Parcel, nextStatus: string) => {
    try {
      await api.put(`/parcels/${parcel.id}`, { verification_status: nextStatus });
      setBanner({ type: 'success', message: `Updated ${parcel.parcel_code} to ${nextStatus}.` });
      viewDetails(parcel.id);
      load();
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    }
  };

  const handleDelete = async (parcel: Parcel) => {
    if (!window.confirm(`Delete parcel ${parcel.parcel_code}? Associated cases will also be removed.`)) return;
    try {
      await api.delete(`/parcels/${parcel.id}`);
      setBanner({ type: 'success', message: `Deleted ${parcel.parcel_code}.` });
      setSelected(null);
      load();
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Land Parcels"
        subtitle="Manage official land boundaries with CRS normalization, self-intersection checks, and UTM area calculation."
        actions={
          canEdit && (
            <button onClick={() => setShowUpload(true)} className="tw-btn-primary">
              <Plus className="h-4 w-4" /> Upload Boundary
            </button>
          )
        }
      />

      {banner && <AlertBanner type={banner.type} message={banner.message} onClose={() => setBanner(null)} />}

      <div className="tw-card flex flex-wrap items-center gap-3 p-3.5">
        <div className="relative min-w-[220px] flex-1">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
          <input
            type="text"
            className="tw-input pl-9"
            placeholder="Search by code, name, locality, or district..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && load()}
          />
        </div>
        <select className="tw-select" value={category} onChange={(e) => setCategory(e.target.value)}>
          <option value="">All Categories</option>
          <option value="GOVERNMENT_LAND">Government Land</option>
          <option value="PUBLIC_LAND">Public Land</option>
          <option value="FOREST_AREA">Forest Area</option>
          <option value="PROTECTED_ZONE">Protected Zone</option>
        </select>
        <button onClick={load} className="tw-btn-secondary">
          Filter
        </button>
      </div>

      {loading ? (
        <LoadingSpinner label="Loading land parcels..." />
      ) : parcels.length === 0 ? (
        <EmptyState
          title="No land parcels found"
          description="Upload a GeoJSON, KML, or Shapefile ZIP boundary to begin spatial monitoring."
        />
      ) : (
        <div className="tw-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-navy-900/70 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Parcel ID</th>
                <th className="px-4 py-3">Name &amp; Locality</th>
                <th className="px-4 py-3">Category</th>
                <th className="px-4 py-3">District</th>
                <th className="px-4 py-3">Area (UTM)</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {parcels.map((p) => (
                <tr key={p.id} className="hover:bg-navy-800/40">
                  <td className="px-4 py-3 font-mono text-xs font-semibold text-emerald-400">
                    {p.parcel_code}
                    {p.is_demo && <span className="ml-1.5 rounded bg-orange-500/15 px-1.5 py-0.5 text-[10px] text-orange-300">DEMO</span>}
                  </td>
                  <td className="px-4 py-3 text-xs">
                    <div className="font-medium text-white">{p.name}</div>
                    <div className="text-slate-500">{p.locality || p.state}</div>
                  </td>
                  <td className="px-4 py-3 text-xs text-slate-300">{humanizeLabel(p.ownership_category)}</td>
                  <td className="px-4 py-3 text-xs text-slate-300">{p.district}</td>
                  <td className="px-4 py-3 text-xs">
                    <div className="font-medium text-white">{formatArea(p.area_sqm)}</div>
                    <div className="font-mono text-[10px] text-slate-500">{p.projected_crs}</div>
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={p.verification_status} />
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <button
                        onClick={() => viewDetails(p.id)}
                        className="rounded border border-slate-700 p-1.5 text-slate-300 hover:border-emerald-500 hover:text-emerald-400"
                        title="Inspect parcel"
                      >
                        <Eye className="h-3.5 w-3.5" />
                      </button>
                      {isAdmin && (
                        <button
                          onClick={() => handleDelete(p)}
                          className="rounded border border-slate-700 p-1.5 text-slate-400 hover:border-red-500 hover:text-red-400"
                          title="Delete parcel"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Upload Modal */}
      {showUpload && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <form onSubmit={handleUpload} className="tw-card w-full max-w-lg p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-white">Upload Parcel Boundary</h2>
              <button type="button" onClick={() => setShowUpload(false)} className="text-slate-400 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            <p className="text-xs text-slate-400">
              Supports GeoJSON (`.geojson`/`.json`), KML (`.kml`), and Shapefile ZIP archives (`.zip`).
              Geometries are validated, repaired if needed, reprojected to WGS84, and measured in UTM.
            </p>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Boundary File *</label>
              <input
                type="file"
                accept=".geojson,.json,.kml,.zip"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                className="tw-input"
                required
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Parcel Code (optional)</label>
                <input className="tw-input" placeholder="GOV-007" value={parcelCode} onChange={(e) => setParcelCode(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Source CRS</label>
                <input className="tw-input font-mono" value={sourceCrs} onChange={(e) => setSourceCrs(e.target.value)} />
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">Parcel Name</label>
              <input className="tw-input" placeholder="Reserve Plot B" value={name} onChange={(e) => setName(e.target.value)} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Ownership Category</label>
                <select className="tw-select w-full" value={ownershipCategory} onChange={(e) => setOwnershipCategory(e.target.value)}>
                  <option value="GOVERNMENT_LAND">Government Land</option>
                  <option value="PUBLIC_LAND">Public Land</option>
                  <option value="FOREST_AREA">Forest Area</option>
                  <option value="PROTECTED_ZONE">Protected Zone</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">District</label>
                <input className="tw-input" value={district} onChange={(e) => setDistrict(e.target.value)} />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">State</label>
                <input className="tw-input" value={stateName} onChange={(e) => setStateName(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-slate-300">Locality</label>
                <input className="tw-input" value={locality} onChange={(e) => setLocality(e.target.value)} />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setShowUpload(false)} className="tw-btn-secondary">
                Cancel
              </button>
              <button type="submit" disabled={uploading} className="tw-btn-primary">
                <Upload className="h-4 w-4" />
                {uploading ? 'Validating & Saving...' : 'Upload Parcel'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Detail Modal */}
      {selected && (
        <div className="fixed inset-0 z-50 flex items-center justify-end bg-black/60">
          <div className="h-full w-full max-w-lg overflow-y-auto border-l border-slate-800 bg-navy-900 p-6 space-y-5">
            <div className="flex items-start justify-between">
              <div>
                <div className="font-mono text-xs text-emerald-400">{selected.parcel_code}</div>
                <h2 className="text-xl font-bold text-white">{selected.name}</h2>
              </div>
              <button onClick={() => setSelected(null)} className="text-slate-400 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="rounded-lg bg-navy-850 p-3">
                <div className="text-slate-500">Area (Projected)</div>
                <div className="mt-1 font-semibold text-white">{formatArea(selected.area_sqm)}</div>
                <div className="font-mono text-[10px] text-slate-400">{selected.projected_crs}</div>
              </div>
              <div className="rounded-lg bg-navy-850 p-3">
                <div className="text-slate-500">Centroid (WGS84)</div>
                <div className="mt-1 font-mono text-white">
                  {selected.centroid_lat.toFixed(5)}, {selected.centroid_lon.toFixed(5)}
                </div>
              </div>
              <div className="rounded-lg bg-navy-850 p-3">
                <div className="text-slate-500">Category</div>
                <div className="mt-1 font-semibold text-white">{humanizeLabel(selected.ownership_category)}</div>
              </div>
              <div className="rounded-lg bg-navy-850 p-3">
                <div className="text-slate-500">Verification Status</div>
                <div className="mt-1"><StatusBadge status={selected.verification_status} /></div>
              </div>
            </div>

            {selected.description && <p className="text-sm text-slate-300">{selected.description}</p>}

            {canEdit && (
              <div className="flex flex-wrap gap-2">
                {['VERIFIED', 'PENDING_REVIEW', 'UNVERIFIED'].map((st) => (
                  <button
                    key={st}
                    onClick={() => handleVerifyStatus(selected, st)}
                    className="tw-btn-secondary text-xs"
                  >
                    Mark {humanizeLabel(st)}
                  </button>
                ))}
              </div>
            )}

            <div>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                Ownership References
              </h3>
              {(selected.ownership_records || []).map((r) => (
                <div key={r.id} className="rounded-lg border border-slate-800 bg-navy-850 p-3 text-xs">
                  <div className="font-semibold text-white">{r.reference_number}</div>
                  <div className="text-slate-400">{r.owner_authority}</div>
                </div>
              ))}
            </div>

            <div>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                Parcel History
              </h3>
              <div className="space-y-2">
                {(selected.history || []).length === 0 ? (
                  <p className="text-xs text-slate-500">No recorded edits yet.</p>
                ) : (
                  selected.history?.map((h) => (
                    <div key={h.id} className="rounded-lg border border-slate-800 bg-navy-850 p-2.5 text-xs">
                      <div className="flex justify-between text-slate-400">
                        <span className="font-semibold text-emerald-400">{h.action}</span>
                        <span>{formatDate(h.created_at)}</span>
                      </div>
                      <p className="mt-1 text-slate-300">{h.summary}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
