export function formatArea(sqm: number): string {
  if (!Number.isFinite(sqm)) return '0 m²';
  if (sqm >= 10000) return `${(sqm / 10000).toFixed(2)} ha`;
  return `${Math.round(sqm).toLocaleString()} m²`;
}

export function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return '0 B';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatDate(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString('en-US', { year: 'numeric', month: 'short', day: 'numeric' });
}

export function riskBadgeClass(category: string): string {
  switch (category?.toUpperCase()) {
    case 'CRITICAL':
      return 'bg-red-500/15 text-red-400 border-red-500/30';
    case 'HIGH':
      return 'bg-orange-500/15 text-orange-400 border-orange-500/30';
    case 'MEDIUM':
      return 'bg-amber-500/15 text-amber-300 border-amber-500/30';
    default:
      return 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30';
  }
}

export function statusBadgeClass(status: string): string {
  switch (status?.toUpperCase()) {
    case 'VERIFIED':
      return 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30';
    case 'VERIFICATION_REQUIRED':
      return 'bg-orange-500/15 text-orange-400 border-orange-500/30';
    case 'UNDER_REVIEW':
    case 'PENDING_REVIEW':
      return 'bg-blue-500/15 text-blue-400 border-blue-500/30';
    case 'RESOLVED':
      return 'bg-teal-500/15 text-teal-300 border-teal-500/30';
    case 'DISMISSED':
      return 'bg-slate-500/20 text-slate-300 border-slate-600/40';
    case 'NEW':
      return 'bg-red-500/15 text-red-300 border-red-500/30';
    default:
      return 'bg-slate-500/15 text-slate-300 border-slate-600/40';
  }
}

export function humanizeLabel(val?: string | null): string {
  if (!val) return '—';
  return val
    .replace(/_/g, ' ')
    .toLowerCase()
    .replace(/\b\w/g, (c) => c.toUpperCase());
}
