import React, { useEffect, useState } from 'react';
import { Save } from 'lucide-react';
import { api, extractApiError } from '../services/api';
import { useAuth } from '../contexts/AuthContext';
import { AlertBanner, LoadingSpinner, PageHeader } from '../components/UI';

export const SettingsPage: React.FC = () => {
  const { user, isAdmin, refreshProfile } = useAuth();
  const [loading, setLoading] = useState(true);
  const [banner, setBanner] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  // Profile
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [department, setDepartment] = useState(user?.department || '');
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');

  // System settings
  const [weights, setWeights] = useState({
    overlap: 0.35,
    confidence: 0.2,
    temporal: 0.2,
    restriction: 0.15,
    quality: 0.1,
  });
  const [tolerance, setTolerance] = useState(1.0);
  const [smtpConfigured, setSmtpConfigured] = useState(false);
  const [yoloConfigured, setYoloConfigured] = useState(false);

  useEffect(() => {
    api
      .get('/settings')
      .then((resp) => {
        if (resp.data.risk_weights) setWeights(resp.data.risk_weights);
        if (resp.data.boundary_tolerance_m !== undefined) setTolerance(resp.data.boundary_tolerance_m);
        setSmtpConfigured(Boolean(resp.data.smtp_configured));
        setYoloConfigured(Boolean(resp.data.yolo_model_configured));
      })
      .finally(() => setLoading(false));
  }, []);

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.put('/auth/me', { full_name: fullName, department });
      await refreshProfile();
      setBanner({ type: 'success', message: 'Profile updated successfully.' });
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    }
  };

  const changePwd = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/auth/change-password', {
        current_password: currentPassword,
        new_password: newPassword,
      });
      setCurrentPassword('');
      setNewPassword('');
      setBanner({ type: 'success', message: 'Password updated successfully.' });
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    }
  };

  const saveSystemSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.put('/settings', {
        risk_weights: weights,
        boundary_tolerance_m: tolerance,
      });
      setBanner({ type: 'success', message: 'Risk weights and spatial tolerance updated.' });
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    }
  };

  if (loading) return <LoadingSpinner label="Loading settings..." />;

  return (
    <div className="space-y-4">
      <PageHeader title="Settings & Profile" subtitle="Manage your account, password, and configurable spatial/risk scoring parameters." />
      {banner && <AlertBanner type={banner.type} message={banner.message} onClose={() => setBanner(null)} />}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <form onSubmit={saveProfile} className="tw-card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">User Profile</h2>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Email</label>
            <input className="tw-input opacity-60" value={user?.email || ''} disabled />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Full Name</label>
            <input className="tw-input" value={fullName} onChange={(e) => setFullName(e.target.value)} />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Department</label>
            <input className="tw-input" value={department} onChange={(e) => setDepartment(e.target.value)} />
          </div>
          <button type="submit" className="tw-btn-primary"><Save className="h-4 w-4" /> Save Profile</button>
        </form>

        <form onSubmit={changePwd} className="tw-card p-5 space-y-3">
          <h2 className="text-sm font-semibold text-white">Change Password</h2>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Current Password</label>
            <input type="password" className="tw-input" required value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">New Password (min 8 chars)</label>
            <input type="password" minLength={8} className="tw-input" required value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
          </div>
          <button type="submit" className="tw-btn-secondary">Update Password</button>
        </form>

        <form onSubmit={saveSystemSettings} className="tw-card p-5 space-y-3 lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-semibold text-white">Risk Scoring Weights &amp; Spatial Tolerance</h2>
            <div className="flex gap-2 text-[11px]">
              <span className={`rounded px-2 py-0.5 ${yoloConfigured ? 'bg-emerald-500/15 text-emerald-400' : 'bg-orange-500/15 text-orange-300'}`}>
                YOLO Model: {yoloConfigured ? 'Configured' : 'DEMO Mode'}
              </span>
              <span className={`rounded px-2 py-0.5 ${smtpConfigured ? 'bg-emerald-500/15 text-emerald-400' : 'bg-slate-700 text-slate-300'}`}>
                SMTP Alerts: {smtpConfigured ? 'Configured' : 'Disabled'}
              </span>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
            {Object.entries(weights).map(([k, v]) => (
              <div key={k}>
                <label className="mb-1 block text-xs capitalize text-slate-400">{k}</label>
                <input
                  type="number"
                  step="0.05"
                  min="0"
                  max="1"
                  disabled={!isAdmin}
                  className="tw-input font-mono"
                  value={v}
                  onChange={(e) => setWeights((prev) => ({ ...prev, [k]: Number(e.target.value) }))}
                />
              </div>
            ))}
            <div>
              <label className="mb-1 block text-xs text-slate-400">Tolerance (m)</label>
              <input
                type="number"
                step="0.5"
                min="0"
                max="20"
                disabled={!isAdmin}
                className="tw-input font-mono"
                value={tolerance}
                onChange={(e) => setTolerance(Number(e.target.value))}
              />
            </div>
          </div>
          {isAdmin ? (
            <button type="submit" className="tw-btn-primary">
              <Save className="h-4 w-4" /> Save System Parameters
            </button>
          ) : (
            <p className="text-xs text-slate-500">Only ADMIN accounts can modify global risk scoring weights.</p>
          )}
        </form>
      </div>
    </div>
  );
};
