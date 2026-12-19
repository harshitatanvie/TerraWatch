import React, { useEffect, useState } from 'react';
import { UserPlus, X } from 'lucide-react';
import { api, extractApiError } from '../services/api';
import { useAuth } from '../contexts/AuthContext';
import { User } from '../types';
import { AlertBanner, LoadingSpinner, PageHeader } from '../components/UI';
import { formatDate } from '../utils/format';

export const UsersPage: React.FC = () => {
  const { isAdmin } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [showCreate, setShowCreate] = useState(false);
  const [banner, setBanner] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState('LAND_OFFICER');
  const [department, setDepartment] = useState('Field Survey Unit');

  const load = async () => {
    setLoading(true);
    try {
      const resp = await api.get('/users');
      setUsers(resp.data.items || []);
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/auth/register', { email, full_name: fullName, password, role, department });
      setBanner({ type: 'success', message: `Created account for ${email}.` });
      setShowCreate(false);
      setEmail('');
      setFullName('');
      setPassword('');
      load();
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    }
  };

  const toggleActive = async (u: User) => {
    try {
      await api.put(`/users/${u.id}`, { is_active: !u.is_active });
      setBanner({ type: 'success', message: `${u.email} ${u.is_active ? 'deactivated' : 'activated'}.` });
      load();
    } catch (err) {
      setBanner({ type: 'error', message: extractApiError(err) });
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="User Management"
        subtitle="Admin-controlled registration and role-based access management (ADMIN, LAND_OFFICER, VIEWER)."
        actions={
          isAdmin && (
            <button onClick={() => setShowCreate(true)} className="tw-btn-primary">
              <UserPlus className="h-4 w-4" /> Register User
            </button>
          )
        }
      />

      {banner && <AlertBanner type={banner.type} message={banner.message} onClose={() => setBanner(null)} />}

      {loading ? (
        <LoadingSpinner label="Loading user directory..." />
      ) : (
        <div className="tw-card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-navy-900/70 text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Email</th>
                <th className="px-4 py-3">Role</th>
                <th className="px-4 py-3">Department</th>
                <th className="px-4 py-3">Last Login</th>
                <th className="px-4 py-3">Status</th>
                {isAdmin && <th className="px-4 py-3">Action</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {users.map((u) => (
                <tr key={u.id} className="hover:bg-navy-800/40">
                  <td className="px-4 py-3 text-xs font-medium text-white">{u.full_name}</td>
                  <td className="px-4 py-3 font-mono text-xs text-slate-300">{u.email}</td>
                  <td className="px-4 py-3"><span className="rounded bg-emerald-500/15 px-2 py-0.5 text-[11px] font-semibold text-emerald-400">{u.role}</span></td>
                  <td className="px-4 py-3 text-xs text-slate-400">{u.department}</td>
                  <td className="px-4 py-3 text-xs text-slate-400">{formatDate(u.last_login_at)}</td>
                  <td className="px-4 py-3 text-xs">
                    <span className={u.is_active ? 'text-emerald-400' : 'text-red-400'}>
                      {u.is_active ? 'Active' : 'Disabled'}
                    </span>
                  </td>
                  {isAdmin && (
                    <td className="px-4 py-3">
                      <button onClick={() => toggleActive(u)} className="text-xs text-orange-400 hover:underline">
                        {u.is_active ? 'Deactivate' : 'Activate'}
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <form onSubmit={handleCreate} className="tw-card w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-white">Register Authorized User</h2>
              <button type="button" onClick={() => setShowCreate(false)} className="text-slate-400 hover:text-white"><X className="h-5 w-5" /></button>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-300">Full Name *</label>
              <input className="tw-input" required value={fullName} onChange={(e) => setFullName(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-300">Email *</label>
              <input type="email" className="tw-input" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-300">Temporary Password (min 8 chars) *</label>
              <input type="password" minLength={8} className="tw-input" required value={password} onChange={(e) => setPassword(e.target.value)} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs text-slate-300">Role</label>
                <select className="tw-select w-full" value={role} onChange={(e) => setRole(e.target.value)}>
                  <option value="ADMIN">ADMIN</option>
                  <option value="LAND_OFFICER">LAND_OFFICER</option>
                  <option value="VIEWER">VIEWER</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-slate-300">Department</label>
                <input className="tw-input" value={department} onChange={(e) => setDepartment(e.target.value)} />
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setShowCreate(false)} className="tw-btn-secondary">Cancel</button>
              <button type="submit" className="tw-btn-primary">Create User</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
