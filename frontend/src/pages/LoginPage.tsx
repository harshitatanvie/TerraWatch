import React, { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { useNavigate } from 'react-router-dom';
import { Lock, Mail, Shield, Loader2 } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { extractApiError } from '../services/api';
import { AlertBanner } from '../components/UI';

const loginSchema = z.object({
  email: z.string().email('Enter a valid email address'),
  password: z.string().min(4, 'Password is required'),
});

type LoginForm = z.infer<typeof loginSchema>;

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<LoginForm>({
    resolver: zodResolver(loginSchema),
  });

  const onSubmit = async (values: LoginForm) => {
    setError(null);
    try {
      await login(values.email, values.password);
      navigate('/');
    } catch (err) {
      setError(extractApiError(err, 'Invalid credentials. Please try again.'));
    }
  };

  const fillDemo = (email: string, password: string) => {
    setValue('email', email);
    setValue('password', password);
    setError(null);
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-navy-950 px-4 py-10">
      <div className="grid w-full max-w-4xl overflow-hidden rounded-2xl border border-slate-800 bg-navy-900 shadow-2xl md:grid-cols-5">
        {/* Left Branding Panel */}
        <div className="flex flex-col justify-between bg-gradient-to-br from-navy-850 via-navy-900 to-emerald-950/60 p-8 md:col-span-2">
          <div>
            <div className="flex items-center gap-3">
              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-emerald-600/20 text-emerald-400 ring-1 ring-emerald-500/40">
                <Shield className="h-6 w-6" />
              </div>
              <div>
                <h1 className="text-xl font-bold tracking-wider text-white">TERRAWATCH</h1>
                <p className="text-xs font-medium text-emerald-400">Geospatial Land Monitoring</p>
              </div>
            </div>
            <p className="mt-6 text-sm leading-relaxed text-slate-300">
              AI-assisted satellite monitoring, projected-CRS spatial overlap analysis, explainable
              risk scoring, and human-verified case management for government land parcels.
            </p>
          </div>

          <div className="mt-8 rounded-lg border border-orange-500/30 bg-orange-500/10 p-3 text-xs leading-relaxed text-orange-200">
            <strong>Legal Notice:</strong> Automated detections and spatial overlaps are indicators
            only — never legal proof of unauthorized occupation. All cases require human field
            verification.
          </div>
        </div>

        {/* Right Form Panel */}
        <div className="p-8 md:col-span-3">
          <h2 className="text-2xl font-bold text-white">Sign in to Console</h2>
          <p className="mt-1 text-sm text-slate-400">
            Authorized personnel only. All actions are recorded in the audit trail.
          </p>

          {error && (
            <div className="mt-4">
              <AlertBanner type="error" message={error} onClose={() => setError(null)} />
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="mt-6 space-y-4" noValidate>
            <div>
              <label htmlFor="email" className="mb-1.5 block text-xs font-medium text-slate-300">
                Official Email Address
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                <input
                  id="email"
                  type="email"
                  autoComplete="email"
                  placeholder="admin@terrawatch.demo"
                  className="tw-input pl-9"
                  {...register('email')}
                />
              </div>
              {errors.email && (
                <p className="mt-1 text-xs text-red-400">{errors.email.message}</p>
              )}
            </div>

            <div>
              <label htmlFor="password" className="mb-1.5 block text-xs font-medium text-slate-300">
                Password
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
                <input
                  id="password"
                  type="password"
                  autoComplete="current-password"
                  placeholder="••••••••"
                  className="tw-input pl-9"
                  {...register('password')}
                />
              </div>
              {errors.password && (
                <p className="mt-1 text-xs text-red-400">{errors.password.message}</p>
              )}
            </div>

            <button type="submit" disabled={isSubmitting} className="tw-btn-primary w-full py-2.5">
              {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" />}
              Sign In
            </button>
          </form>

          {/* Demo Accounts Quick Fill */}
          <div className="mt-6 border-t border-slate-800 pt-5">
            <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Fictional Demo Accounts (Quick Fill)
            </div>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
              <button
                type="button"
                onClick={() => fillDemo('admin@terrawatch.demo', 'Admin@12345')}
                className="rounded-lg border border-slate-700/80 bg-navy-850 px-3 py-2 text-left text-xs transition hover:border-emerald-500/50"
              >
                <div className="font-semibold text-emerald-400">Admin</div>
                <div className="truncate text-slate-400">Full access</div>
              </button>
              <button
                type="button"
                onClick={() => fillDemo('officer@terrawatch.demo', 'Officer@12345')}
                className="rounded-lg border border-slate-700/80 bg-navy-850 px-3 py-2 text-left text-xs transition hover:border-orange-500/50"
              >
                <div className="font-semibold text-orange-400">Land Officer</div>
                <div className="truncate text-slate-400">Upload &amp; review</div>
              </button>
              <button
                type="button"
                onClick={() => fillDemo('viewer@terrawatch.demo', 'Viewer@12345')}
                className="rounded-lg border border-slate-700/80 bg-navy-850 px-3 py-2 text-left text-xs transition hover:border-blue-500/50"
              >
                <div className="font-semibold text-blue-400">Viewer</div>
                <div className="truncate text-slate-400">Read-only</div>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
