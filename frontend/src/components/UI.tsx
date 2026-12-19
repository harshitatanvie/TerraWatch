import React from 'react';
import { AlertTriangle, CheckCircle2, Info, Loader2, ShieldAlert } from 'lucide-react';
import { humanizeLabel, riskBadgeClass, statusBadgeClass } from '../utils/format';

export const Badge: React.FC<{ label: string; className?: string }> = ({ label, className = '' }) => (
  <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${className}`}>
    {humanizeLabel(label)}
  </span>
);

export const RiskBadge: React.FC<{ category: string; score?: number }> = ({ category, score }) => (
  <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-semibold ${riskBadgeClass(category)}`}>
    {score !== undefined ? `${score.toFixed(1)} · ` : ''}
    {category}
  </span>
);

export const StatusBadge: React.FC<{ status: string }> = ({ status }) => (
  <Badge label={status} className={statusBadgeClass(status)} />
);

export const LegalDisclaimerBanner: React.FC<{ compact?: boolean }> = ({ compact = false }) => (
  <div
    className={`flex items-start gap-2.5 rounded-lg border border-orange-500/30 bg-orange-500/10 text-orange-200 ${
      compact ? 'px-3 py-2 text-xs' : 'px-4 py-3 text-sm'
    }`}
  >
    <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-orange-400" />
    <p>
      <strong className="font-semibold text-orange-300">Indicator Only:</strong>{' '}
      AI detections and spatial overlaps are indicators of potential encroachment requiring human
      field verification and official ownership review — never legal proof of unauthorized occupation.
    </p>
  </div>
);

export const AlertBanner: React.FC<{
  type: 'error' | 'success' | 'warning' | 'info';
  message: string;
  onClose?: () => void;
}> = ({ type, message, onClose }) => {
  const styles = {
    error: 'border-red-500/40 bg-red-500/10 text-red-200',
    success: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-200',
    warning: 'border-orange-500/40 bg-orange-500/10 text-orange-200',
    info: 'border-blue-500/40 bg-blue-500/10 text-blue-200',
  }[type];
  const Icon = type === 'success' ? CheckCircle2 : type === 'info' ? Info : AlertTriangle;
  return (
    <div className={`flex items-center justify-between gap-3 rounded-lg border px-4 py-2.5 text-sm ${styles}`}>
      <div className="flex items-center gap-2">
        <Icon className="h-4 w-4 shrink-0" />
        <span>{message}</span>
      </div>
      {onClose && (
        <button onClick={onClose} className="text-xs opacity-80 hover:opacity-100">
          Dismiss
        </button>
      )}
    </div>
  );
};

export const LoadingSpinner: React.FC<{ label?: string }> = ({ label = 'Loading data...' }) => (
  <div className="flex items-center justify-center gap-2 py-12 text-sm text-slate-400">
    <Loader2 className="h-5 w-5 animate-spin text-emerald-500" />
    <span>{label}</span>
  </div>
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ title, description, action }) => (
  <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-700 bg-navy-900/40 px-6 py-12 text-center">
    <h3 className="text-base font-semibold text-slate-200">{title}</h3>
    <p className="mt-1 max-w-md text-sm text-slate-400">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);

export const PageHeader: React.FC<{
  title: string;
  subtitle: string;
  actions?: React.ReactNode;
}> = ({ title, subtitle, actions }) => (
  <div className="mb-5 flex flex-wrap items-end justify-between gap-3">
    <div>
      <h1 className="text-2xl font-bold tracking-tight text-white">{title}</h1>
      <p className="mt-0.5 text-sm text-slate-400">{subtitle}</p>
    </div>
    {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
  </div>
);
