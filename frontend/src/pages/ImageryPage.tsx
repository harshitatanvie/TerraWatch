import React, { useEffect, useState } from 'react';
import { Trash2, Upload, X } from 'lucide-react';
import { api, extractApiError } from '../services/api';
import { useAuth } from '../contexts/AuthContext';
import { Parcel, SatelliteImage } from '../types';
import { AlertBanner, EmptyState, LoadingSpinner, PageHeader } from '../components/UI';
import { formatBytes } from '../utils/format';

export const ImageryPage: React.FC = () => {
  const { canEdit } = useAuth();
  const [images, setImages] = useState<SatelliteImage[]>([]);
  const [parcels, setParcels] = useState<Parcel[]>([]);
  const [loading, setLoading] = useState(true);
  const [banner, setBanner] = useState<{ type: 'success' | 'error'; message: string } | null>(null);
  const [showUpload, setShowUpload] = useState(false);

  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState('');
  const [acqDate, setAcqDate] = useState('2026-12-01');
  const [parcelId, setParcelId] = useState('');
  const [provider, setProvider] = useState('Uploaded Imagery');
  const [uploading, setUploading] = useState(false);

  const load = async () => {
    setLoading(true);
    try {
      const [imgRes, pRes] = await Promise.all([
        api.get('/imagery?page_size=100'),
        api.get('/parcels?page_size=100'),
      ]);
      setImages(imgRes.data.items || []);
      setParcels(pRes.data.items || []);
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setBanner(null);
    try {
      const form = new FormData();
      form.append('file', file);
      form.append('title', title || file.name);
      form.append('acquisition_date', acqDate);
      if (parcelId) form.append('parcel_id', parcelId);
      form.append('source_provider', provider);
      await api.post('/imagery/upload', form);
      setBanner({ type: 'success', message: 'Satellite image uploaded and inspected.' });
      setShowUpload(false);
      setFile(null);
      setTitle('');
      load();
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (img: SatelliteImage) => {
    if (!window.confirm(`Delete image ${img.image_code}?`)) return;
    try {
      await api.delete(`/imagery/${img.id}`);
      setBanner({ type: 'success', message: `Deleted ${img.image_code}.` });
      load();
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Satellite Imagery"
        subtitle="Upload GeoTIFF, TIFF, PNG, or JPEG imagery. Non-georeferenced images are explicitly flagged as preview-only."
        actions={
          canEdit && (
            <button onClick={() => setShowUpload(true)} className="tw-btn-primary">
              <Upload className="h-4 w-4" /> Upload Imagery
            </button>
          )
        }
      />

      {banner && <AlertBanner type={banner.type} message={banner.message} onClose={() => setBanner(null)} />}

      {loading ? (
        <LoadingSpinner label="Loading imagery catalog..." />
      ) : images.length === 0 ? (
        <EmptyState title="No satellite imagery uploaded" description="Upload a GeoTIFF or PNG/JPEG image to inspect metadata and previews." />
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {images.map((img) => (
            <div key={img.id} className="tw-card overflow-hidden flex flex-col">
              <div className="relative h-44 bg-navy-900">
                {img.preview_url ? (
                  <img
                    src={img.preview_url}
                    alt={img.title}
                    className="h-full w-full object-cover"
                  />
                ) : (
                  <div className="flex h-full items-center justify-center text-xs text-slate-500">
                    No preview available
                  </div>
                )}
                <span
                  className={`absolute right-2 top-2 rounded-full px-2.5 py-0.5 text-[10px] font-semibold ${
                    img.is_georeferenced
                      ? 'bg-emerald-600/90 text-white'
                      : 'bg-amber-600/90 text-white'
                  }`}
                >
                  {img.is_georeferenced ? 'Georeferenced' : 'Preview-Only'}
                </span>
              </div>
              <div className="flex flex-1 flex-col p-4">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="font-mono text-xs text-emerald-400">{img.image_code}</div>
                    <h3 className="text-sm font-semibold text-white">{img.title}</h3>
                  </div>
                  {canEdit && (
                    <button
                      onClick={() => handleDelete(img)}
                      className="text-slate-500 hover:text-red-400"
                      title="Delete image"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  )}
                </div>
                <div className="mt-3 grid grid-cols-2 gap-2 text-[11px] text-slate-400">
                  <div>Date: <span className="text-slate-200">{img.acquisition_date}</span></div>
                  <div>Format: <span className="text-slate-200">{img.file_format}</span></div>
                  <div>CRS: <span className="font-mono text-slate-200">{img.crs || 'None'}</span></div>
                  <div>Size: <span className="text-slate-200">{formatBytes(img.file_size_bytes)}</span></div>
                  <div>Dimensions: <span className="text-slate-200">{img.width_px}×{img.height_px}</span></div>
                  <div>Res: <span className="text-slate-200">{img.resolution_m ? `${img.resolution_m} m/px` : '—'}</span></div>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {showUpload && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <form onSubmit={handleUpload} className="tw-card w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-white">Upload Satellite Image</h2>
              <button type="button" onClick={() => setShowUpload(false)} className="text-slate-400 hover:text-white">
                <X className="h-5 w-5" />
              </button>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-300">Image File (GeoTIFF/TIFF/PNG/JPEG) *</label>
              <input type="file" accept=".tif,.tiff,.geotiff,.png,.jpg,.jpeg" required className="tw-input" onChange={(e) => setFile(e.target.files?.[0] || null)} />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-300">Title *</label>
              <input className="tw-input" required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Sector 4 Capture Dec 2026" />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs text-slate-300">Acquisition Date *</label>
                <input type="date" className="tw-input" required value={acqDate} onChange={(e) => setAcqDate(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Associate Parcel</label>
                <select className="tw-select w-full" value={parcelId} onChange={(e) => setParcelId(e.target.value)}>
                  <option value="">None</option>
                  {parcels.map((p) => (
                    <option key={p.id} value={p.id}>{p.parcel_code}</option>
                  ))}
                </select>
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-300">Source Provider</label>
              <input className="tw-input" value={provider} onChange={(e) => setProvider(e.target.value)} />
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setShowUpload(false)} className="tw-btn-secondary">Cancel</button>
              <button type="submit" disabled={uploading} className="tw-btn-primary">
                {uploading ? 'Processing...' : 'Upload & Extract Metadata'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
