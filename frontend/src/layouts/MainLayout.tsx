import React, { useEffect, useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Bell,
  ClipboardList,
  Cpu,
  FileText,
  GitCompare,
  Layers,
  LayoutDashboard,
  LogOut,
  Map as MapIcon,
  Menu,
  Satellite,
  Settings,
  Shield,
  Users,
  X,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { api } from '../services/api';
import { NotificationItem } from '../types';

const NAV_ITEMS = [
  { to: '/', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: '/gis-map', label: 'GIS Monitoring', icon: MapIcon },
  { to: '/parcels', label: 'Land Parcels', icon: Layers },
  { to: '/imagery', label: 'Satellite Imagery', icon: Satellite },
  { to: '/detection', label: 'AI Detection', icon: Cpu },
  { to: '/change-analysis', label: 'Change Analysis', icon: GitCompare },
  { to: '/cases', label: 'Encroachment Cases', icon: ClipboardList },
  { to: '/analytics', label: 'Risk Analytics', icon: BarChart3 },
  { to: '/reports', label: 'Reports', icon: FileText },
  { to: '/users', label: 'User Management', icon: Users, roles: ['ADMIN', 'LAND_OFFICER'] },
  { to: '/audit-logs', label: 'Audit Logs', icon: Activity, roles: ['ADMIN', 'LAND_OFFICER'] },
  { to: '/settings', label: 'Settings', icon: Settings },
];

export const MainLayout: React.FC = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unread, setUnread] = useState(0);

  const loadNotifications = async () => {
    try {
      const resp = await api.get('/notifications?limit=12');
      setNotifications(resp.data.items || []);
      setUnread(resp.data.unread_count || 0);
    } catch {
      // silent
    }
  };

  useEffect(() => {
    loadNotifications();
    const timer = setInterval(loadNotifications, 60000);
    return () => clearInterval(timer);
  }, []);

  const markRead = async (id: string) => {
    await api.put(`/notifications/${id}/read`);
    loadNotifications();
  };

  const markAllRead = async () => {
    await api.put('/notifications/read-all');
    loadNotifications();
  };

  const visibleNav = NAV_ITEMS.filter(
    (item) => !item.roles || (user && item.roles.includes(user.role))
  );

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  return (
    <div className="flex h-screen overflow-hidden bg-navy-950 text-slate-100">
      {/* Mobile overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-black/60 lg:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col border-r border-slate-800/90 bg-navy-900 transition-transform lg:static lg:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-800/90 px-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-600/20 text-emerald-400 ring-1 ring-emerald-500/40">
              <Shield className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-wider text-white">TERRAWATCH</div>
              <div className="text-[10px] font-medium uppercase tracking-wider text-emerald-400/90">
                Land Monitoring GIS
              </div>
            </div>
          </div>
          <button
            className="text-slate-400 hover:text-white lg:hidden"
            onClick={() => setSidebarOpen(false)}
            aria-label="Close sidebar"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="flex-1 space-y-0.5 overflow-y-auto px-2.5 py-3">
          {visibleNav.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
                    isActive
                      ? 'bg-emerald-600/15 text-emerald-400 ring-1 ring-emerald-500/30'
                      : 'text-slate-400 hover:bg-navy-800 hover:text-slate-100'
                  }`
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-slate-800/90 p-3">
          <div className="mb-2.5 rounded-lg border border-orange-500/25 bg-orange-500/10 px-2.5 py-1.5 text-[11px] font-medium text-orange-300">
            DEMO MODE Dataset Active
          </div>
          <div className="flex items-center justify-between gap-2">
            <div className="min-w-0">
              <div className="truncate text-xs font-semibold text-slate-200">{user?.full_name}</div>
              <div className="text-[11px] text-slate-400">{user?.role}</div>
            </div>
            <button
              onClick={handleLogout}
              title="Sign out"
              className="rounded-lg border border-slate-700 p-1.5 text-slate-400 transition hover:border-red-500/40 hover:bg-red-500/10 hover:text-red-400"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header className="flex h-16 shrink-0 items-center justify-between border-b border-slate-800/90 bg-navy-900/95 px-4 lg:px-6">
          <div className="flex items-center gap-3">
            <button
              className="rounded-lg p-1.5 text-slate-400 hover:bg-navy-800 hover:text-white lg:hidden"
              onClick={() => setSidebarOpen(true)}
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="hidden text-xs font-medium text-slate-400 sm:inline">
              Government Land Encroachment Detection &amp; Verification Platform
            </span>
          </div>

          <div className="flex items-center gap-3">
            <span className="hidden rounded-full border border-orange-500/30 bg-orange-500/10 px-2.5 py-0.5 text-[11px] font-medium text-orange-300 md:inline-flex">
              Indicator Only · Human Verification Required
            </span>

            {/* Notification Bell */}
            <div className="relative">
              <button
                onClick={() => setNotifOpen((o) => !o)}
                className="relative rounded-lg border border-slate-700/80 bg-navy-800 p-2 text-slate-300 transition hover:border-slate-600 hover:text-white"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                {unread > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-orange-500 px-1 text-[10px] font-bold text-white">
                    {unread > 9 ? '9+' : unread}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="absolute right-0 mt-2 w-80 rounded-xl border border-slate-700 bg-navy-850 shadow-2xl z-50">
                  <div className="flex items-center justify-between border-b border-slate-800 px-4 py-2.5">
                    <span className="text-xs font-semibold uppercase tracking-wider text-slate-300">
                      Notifications ({unread})
                    </span>
                    {unread > 0 && (
                      <button
                        onClick={markAllRead}
                        className="text-xs text-emerald-400 hover:underline"
                      >
                        Mark all read
                      </button>
                    )}
                  </div>
                  <div className="max-h-72 divide-y divide-slate-800/80 overflow-y-auto">
                    {notifications.length === 0 ? (
                      <div className="p-4 text-center text-xs text-slate-400">No notifications yet.</div>
                    ) : (
                      notifications.map((n) => (
                        <div
                          key={n.id}
                          onClick={() => {
                            if (!n.is_read) markRead(n.id);
                            if (n.entity_type === 'CASE' && n.entity_id) {
                              setNotifOpen(false);
                              navigate(`/cases/${n.entity_id}`);
                            }
                          }}
                          className={`cursor-pointer px-4 py-3 text-xs transition hover:bg-navy-800 ${
                            n.is_read ? 'opacity-65' : 'bg-navy-800/40'
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-slate-100">{n.title}</span>
                            {!n.is_read && <span className="h-2 w-2 rounded-full bg-orange-400" />}
                          </div>
                          <p className="mt-1 text-slate-400">{n.message}</p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto p-4 lg:p-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
