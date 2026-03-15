import { Outlet, Link, useLocation } from 'react-router-dom';
import {
  Shield,
  Upload,
  History,
  BarChart3,
  Settings,
  LogOut,
  Users,
  FileText,
  Globe,
  ChevronDown,
  Key,
  Building2,
  Brain,
  MessageSquare,
  Server,
  Crosshair,
  Cpu,
  FlaskConical,
} from 'lucide-react';
import { useAuthStore } from '../stores/authStore';
import { useI18nStore, useT, LOCALE_LABELS, Locale } from '../i18n';
import clsx from 'clsx';
import { useState } from 'react';

const navItems = [
  { path: '/', labelKey: 'nav.analyze', icon: Upload },
  { path: '/history', labelKey: 'nav.history', icon: History },
  { path: '/bi', labelKey: 'nav.bi', icon: BarChart3 },
];

const adminItems = [
  { path: '/admin', labelKey: 'nav.admin', icon: Users },
  { path: '/admin/organizations', labelKey: 'admin.org.title', icon: Building2 },
  { path: '/admin/api-keys', labelKey: 'admin.apiKey.title', icon: Key },
];

const agentItems = [
  { path: '/agent-settings', labelKey: 'Agent Settings', icon: Brain },
  { path: '/autogen-debate', labelKey: 'AutoGen Debate', icon: MessageSquare },
  { path: '/llm-settings', labelKey: 'LLM / Ollama', icon: Server },
  { path: '/adag-redteam', labelKey: 'ADAG Red Team', icon: Crosshair },
  { path: '/mc-simulation', labelKey: 'MC Fusion Sim', icon: FlaskConical },
];

const bottomItems = [
  { path: '/settings', labelKey: 'nav.settings', icon: Settings },
  { path: '/api-docs', labelKey: 'nav.apiDocs', icon: FileText },
];

export default function Layout() {
  const location = useLocation();
  const { user, logout } = useAuthStore();
  const t = useT();
  const { locale, setLocale } = useI18nStore();
  const [langOpen, setLangOpen] = useState(false);
  const [adminOpen, setAdminOpen] = useState(
    location.pathname.startsWith('/admin'),
  );

  const isActive = (path: string) => {
    if (path === '/') return location.pathname === '/';
    return location.pathname.startsWith(path);
  };

  const renderNavLink = (item: {
    path: string;
    labelKey: string;
    icon: React.ElementType;
  }) => {
    const Icon = item.icon;
    const active = isActive(item.path);
    return (
      <Link
        key={item.path}
        to={item.path}
        className={clsx(
          'flex items-center gap-3 px-4 py-2.5 rounded-lg transition-colors text-sm',
          active
            ? 'bg-primary-600 text-white'
            : 'text-gray-300 hover:bg-gray-800',
        )}
      >
        <Icon className="w-4 h-4" />
        <span>{t(item.labelKey)}</span>
      </Link>
    );
  };

  return (
    <div className="flex h-screen bg-gray-50">
      {/* Sidebar */}
      <aside className="w-64 bg-gray-900 text-white flex flex-col">
        {/* Logo */}
        <div className="p-5 flex items-center gap-3 border-b border-gray-800">
          <Shield className="w-8 h-8 text-primary-400" />
          <div>
            <h1 className="text-lg font-bold">{t('app.name')}</h1>
            <p className="text-[10px] text-gray-400">{t('app.subtitle')}</p>
          </div>
        </div>

        {/* Main Nav */}
        <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
          <p className="px-4 text-[10px] font-semibold text-gray-500 uppercase tracking-wider mb-2">
            Detection
          </p>
          {navItems.map(renderNavLink)}

          {/* Admin Section */}
          {(user?.role === 'ADMIN' || user?.role === 'ANALYST') && (
            <>
              <div className="pt-4">
                <button
                  onClick={() => setAdminOpen(!adminOpen)}
                  className={clsx(
                    'w-full flex items-center justify-between px-4 py-2.5 rounded-lg transition-colors text-sm',
                    location.pathname.startsWith('/admin')
                      ? 'bg-gray-800 text-white'
                      : 'text-gray-300 hover:bg-gray-800',
                  )}
                >
                  <span className="flex items-center gap-3">
                    <Settings className="w-4 h-4" />
                    <span>Management</span>
                  </span>
                  <ChevronDown
                    className={clsx(
                      'w-3 h-3 transition-transform',
                      adminOpen && 'rotate-180',
                    )}
                  />
                </button>
              </div>
              {adminOpen && (
                <div className="ml-3 space-y-1 border-l border-gray-700 pl-2">
                  {adminItems
                    .filter(
                      (item) =>
                        user?.role === 'ADMIN' ||
                        item.path === '/admin/api-keys',
                    )
                    .map(renderNavLink)}
                </div>
              )}
            </>
          )}

          {/* Agentic AI Section */}
          <div className="pt-4 border-t border-gray-800 mt-4">
            <p className="px-4 text-[10px] font-semibold text-gray-500 uppercase tracking-wider mb-2">
              <Cpu className="w-3 h-3 inline mr-1" />
              Agentic AI
            </p>
            {agentItems.map(renderNavLink)}
          </div>

          {/* System */}
          <div className="pt-4 border-t border-gray-800 mt-4">
            <p className="px-4 text-[10px] font-semibold text-gray-500 uppercase tracking-wider mb-2">
              System
            </p>
            {bottomItems.map(renderNavLink)}
          </div>
        </nav>

        {/* Language Selector */}
        <div className="px-3 py-2 border-t border-gray-800">
          <div className="relative">
            <button
              onClick={() => setLangOpen(!langOpen)}
              className="w-full flex items-center gap-2 px-4 py-2 rounded-lg text-sm text-gray-300 hover:bg-gray-800 transition-colors"
            >
              <Globe className="w-4 h-4" />
              <span>{LOCALE_LABELS[locale]}</span>
              <ChevronDown
                className={clsx(
                  'w-3 h-3 ml-auto transition-transform',
                  langOpen && 'rotate-180',
                )}
              />
            </button>
            {langOpen && (
              <div className="absolute bottom-full left-0 w-full mb-1 bg-gray-800 rounded-lg shadow-lg border border-gray-700 overflow-hidden">
                {(Object.keys(LOCALE_LABELS) as Locale[]).map((loc) => (
                  <button
                    key={loc}
                    onClick={() => {
                      setLocale(loc);
                      setLangOpen(false);
                    }}
                    className={clsx(
                      'w-full text-left px-4 py-2 text-sm transition-colors',
                      locale === loc
                        ? 'bg-primary-600 text-white'
                        : 'text-gray-300 hover:bg-gray-700',
                    )}
                  >
                    {LOCALE_LABELS[loc]}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* User Info */}
        <div className="p-3 border-t border-gray-800">
          <div className="flex items-center gap-3 px-2">
            <div className="w-8 h-8 rounded-full bg-primary-600 flex items-center justify-center text-sm font-bold">
              {user?.name?.charAt(0)?.toUpperCase() || '?'}
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium truncate">{user?.name}</p>
              <p className="text-[10px] text-gray-400">{user?.role}</p>
            </div>
            <button
              onClick={logout}
              title={t('nav.logout')}
              className="p-1.5 text-gray-400 hover:text-white rounded transition-colors"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main content */}
      <main className="flex-1 overflow-auto">
        <div className="p-8">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
