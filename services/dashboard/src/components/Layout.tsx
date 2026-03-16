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
  ChevronRight,
  Key,
  Building2,
  Brain,
  MessageSquare,
  Server,
  Crosshair,
  Cpu,
  FlaskConical,
  Menu,
  X,
  Search,
  Bell,
} from 'lucide-react';
import { useAuthStore } from '../stores/authStore';
import { useI18nStore, useT, LOCALE_LABELS, Locale } from '../i18n';
import clsx from 'clsx';
import { useState, useEffect, useRef, useMemo } from 'react';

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
  { path: '/agent-settings', labelKey: 'nav.agentSettings', icon: Brain },
  { path: '/autogen-debate', labelKey: 'nav.autogenDebate', icon: MessageSquare },
  { path: '/llm-settings', labelKey: 'nav.llmSettings', icon: Server },
  { path: '/adag-redteam', labelKey: 'nav.adagRedTeam', icon: Crosshair },
  { path: '/mc-simulation', labelKey: 'nav.mcFusionSim', icon: FlaskConical },
];

const bottomItems = [
  { path: '/settings', labelKey: 'nav.settings', icon: Settings },
  { path: '/api-docs', labelKey: 'nav.apiDocs', icon: FileText },
];

// Map route paths to page title keys for the header breadcrumb
const PAGE_TITLE_MAP: Record<string, string> = {
  '/': 'nav.analyze',
  '/history': 'nav.history',
  '/bi': 'nav.bi',
  '/admin': 'nav.admin',
  '/admin/organizations': 'admin.org.title',
  '/admin/api-keys': 'admin.apiKey.title',
  '/settings': 'nav.settings',
  '/api-docs': 'nav.apiDocs',
  '/agent-settings': 'nav.agentSettings',
  '/autogen-debate': 'nav.autogenDebate',
  '/llm-settings': 'nav.llmSettings',
  '/adag-redteam': 'nav.adagRedTeam',
  '/mc-simulation': 'nav.mcFusionSim',
};

function getPageTitleKey(pathname: string): string {
  if (PAGE_TITLE_MAP[pathname]) return PAGE_TITLE_MAP[pathname];
  if (pathname.startsWith('/results/')) return 'results.title';
  // Try prefix match for nested routes
  const sorted = Object.keys(PAGE_TITLE_MAP).sort((a, b) => b.length - a.length);
  for (const key of sorted) {
    if (pathname.startsWith(key) && key !== '/') return PAGE_TITLE_MAP[key];
  }
  return 'nav.analyze';
}

function getBreadcrumbSection(pathname: string, t: (k: string) => string): string | null {
  if (pathname.startsWith('/admin')) return t('nav.section.management');
  if (['/agent-settings', '/autogen-debate', '/llm-settings', '/adag-redteam', '/mc-simulation'].some(p => pathname.startsWith(p))) {
    return t('nav.section.agenticAI');
  }
  if (['/', '/history', '/bi'].some(p => pathname === p) || pathname.startsWith('/results/')) {
    return t('nav.section.detection');
  }
  if (['/settings', '/api-docs'].some(p => pathname === p)) return t('nav.section.system');
  return null;
}

export default function Layout() {
  const location = useLocation();
  const { user, logout } = useAuthStore();
  const t = useT();
  const { locale, setLocale } = useI18nStore();
  const [langOpen, setLangOpen] = useState(false);
  const [adminOpen, setAdminOpen] = useState(
    location.pathname.startsWith('/admin'),
  );
  const [agentOpen, setAgentOpen] = useState(
    ['/agent-settings', '/autogen-debate', '/llm-settings', '/adag-redteam', '/mc-simulation'].some(p => location.pathname.startsWith(p)),
  );
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const langRef = useRef<HTMLDivElement>(null);

  // Close sidebar on route change (mobile)
  useEffect(() => {
    setSidebarOpen(false);
  }, [location.pathname]);

  // Close language dropdown when clicking outside
  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (langRef.current && !langRef.current.contains(e.target as Node)) {
        setLangOpen(false);
      }
    }
    if (langOpen) document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [langOpen]);

  const isActive = (path: string) => {
    if (path === '/') return location.pathname === '/';
    return location.pathname.startsWith(path);
  };

  const pageTitleKey = useMemo(() => getPageTitleKey(location.pathname), [location.pathname]);
  const breadcrumbSection = useMemo(() => getBreadcrumbSection(location.pathname, t), [location.pathname, t]);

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
          'flex items-center gap-3 px-3 py-2 rounded-lg transition-all duration-150 text-sm group',
          active
            ? 'bg-primary-600 text-white shadow-sm shadow-primary-600/30'
            : 'text-gray-400 hover:bg-gray-800/70 hover:text-gray-200',
        )}
      >
        <Icon className={clsx('w-[18px] h-[18px] flex-shrink-0', active ? 'text-white' : 'text-gray-500 group-hover:text-gray-300')} />
        <span className="truncate">{t(item.labelKey)}</span>
      </Link>
    );
  };

  const renderCollapsibleSection = (
    label: string,
    icon: React.ElementType,
    isOpen: boolean,
    setOpen: (v: boolean) => void,
    children: React.ReactNode,
    isAnyChildActive: boolean,
  ) => {
    const Icon = icon;
    return (
      <>
        <button
          onClick={() => setOpen(!isOpen)}
          className={clsx(
            'w-full flex items-center justify-between px-3 py-2 rounded-lg transition-all duration-150 text-sm group',
            isAnyChildActive
              ? 'bg-gray-800 text-white'
              : 'text-gray-400 hover:bg-gray-800/70 hover:text-gray-200',
          )}
        >
          <span className="flex items-center gap-3">
            <Icon className={clsx('w-[18px] h-[18px]', isAnyChildActive ? 'text-primary-400' : 'text-gray-500 group-hover:text-gray-300')} />
            <span>{label}</span>
          </span>
          <ChevronRight
            className={clsx(
              'w-3.5 h-3.5 transition-transform duration-200 text-gray-500',
              isOpen && 'rotate-90',
            )}
          />
        </button>
        <div className={clsx(
          'overflow-hidden transition-all duration-200',
          isOpen ? 'max-h-96 opacity-100' : 'max-h-0 opacity-0',
        )}>
          <div className="ml-3 space-y-0.5 border-l border-gray-700/50 pl-2 py-1">
            {children}
          </div>
        </div>
      </>
    );
  };

  const sidebarContent = (
    <>
      {/* Logo */}
      <div className="p-4 flex items-center gap-3 border-b border-gray-800/60">
        <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-primary-500 to-primary-700 flex items-center justify-center shadow-lg shadow-primary-600/20">
          <Shield className="w-5 h-5 text-white" />
        </div>
        <div className="min-w-0">
          <h1 className="text-base font-bold tracking-tight">{t('app.name')}</h1>
          <p className="text-[10px] text-gray-500 truncate">{t('app.subtitle')}</p>
        </div>
        {/* Mobile close button */}
        <button
          onClick={() => setSidebarOpen(false)}
          className="ml-auto p-1 text-gray-500 hover:text-white lg:hidden"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      {/* Main Nav */}
      <nav className="flex-1 px-3 py-3 space-y-0.5 overflow-y-auto scrollbar-thin">
        {/* Detection Section */}
        <p className="px-3 pt-2 pb-1.5 text-[10px] font-semibold text-gray-600 uppercase tracking-widest">
          {t('nav.section.detection')}
        </p>
        {navItems.map(renderNavLink)}

        {/* Management Section (Admin/Analyst only) */}
        {(user?.role === 'ADMIN' || user?.role === 'ANALYST') && (
          <div className="pt-3">
            <p className="px-3 pt-2 pb-1.5 text-[10px] font-semibold text-gray-600 uppercase tracking-widest">
              {t('nav.section.management')}
            </p>
            {renderCollapsibleSection(
              t('nav.admin'),
              Settings,
              adminOpen,
              setAdminOpen,
              adminItems
                .filter(item => user?.role === 'ADMIN' || item.path === '/admin/api-keys')
                .map(renderNavLink),
              location.pathname.startsWith('/admin'),
            )}
          </div>
        )}

        {/* Agentic AI Section */}
        <div className="pt-3">
          <p className="px-3 pt-2 pb-1.5 text-[10px] font-semibold text-gray-600 uppercase tracking-widest flex items-center gap-1.5">
            <Cpu className="w-3 h-3" />
            {t('nav.section.agenticAI')}
          </p>
          {renderCollapsibleSection(
            t('nav.section.agenticAI'),
            Brain,
            agentOpen,
            setAgentOpen,
            agentItems.map(renderNavLink),
            ['/agent-settings', '/autogen-debate', '/llm-settings', '/adag-redteam', '/mc-simulation'].some(p => location.pathname.startsWith(p)),
          )}
        </div>

        {/* System Section */}
        <div className="pt-3">
          <p className="px-3 pt-2 pb-1.5 text-[10px] font-semibold text-gray-600 uppercase tracking-widest">
            {t('nav.section.system')}
          </p>
          {bottomItems.map(renderNavLink)}
        </div>
      </nav>

      {/* Language Selector */}
      <div className="px-3 py-2 border-t border-gray-800/60" ref={langRef}>
        <div className="relative">
          <button
            onClick={() => setLangOpen(!langOpen)}
            className="w-full flex items-center gap-2 px-3 py-2 rounded-lg text-sm text-gray-400 hover:bg-gray-800/70 hover:text-gray-200 transition-colors"
          >
            <Globe className="w-4 h-4" />
            <span>{LOCALE_LABELS[locale]}</span>
            <ChevronDown
              className={clsx(
                'w-3 h-3 ml-auto transition-transform duration-200',
                langOpen && 'rotate-180',
              )}
            />
          </button>
          {langOpen && (
            <div className="absolute bottom-full left-0 w-full mb-1 bg-gray-800 rounded-lg shadow-xl border border-gray-700/60 overflow-hidden z-50">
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
      <div className="p-3 border-t border-gray-800/60">
        <div className="flex items-center gap-3 px-2">
          <div className="w-8 h-8 rounded-full bg-gradient-to-br from-primary-500 to-primary-700 flex items-center justify-center text-sm font-bold shadow-sm">
            {user?.name?.charAt(0)?.toUpperCase() || '?'}
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium truncate">{user?.name}</p>
            <p className="text-[10px] text-gray-500">{user?.role}</p>
          </div>
          <button
            onClick={logout}
            title={t('nav.logout')}
            className="p-1.5 text-gray-500 hover:text-red-400 rounded-lg transition-colors"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </>
  );

  return (
    <div className="flex h-screen bg-gray-100">
      {/* Mobile Overlay */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/50 z-40 lg:hidden backdrop-blur-sm"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* Sidebar - Desktop */}
      <aside className="hidden lg:flex w-64 bg-gray-900 text-white flex-col flex-shrink-0">
        {sidebarContent}
      </aside>

      {/* Sidebar - Mobile */}
      <aside
        className={clsx(
          'fixed inset-y-0 left-0 z-50 w-72 bg-gray-900 text-white flex flex-col transform transition-transform duration-300 ease-in-out lg:hidden',
          sidebarOpen ? 'translate-x-0' : '-translate-x-full',
        )}
      >
        {sidebarContent}
      </aside>

      {/* Main content */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        {/* Top Header Bar */}
        <header className="h-14 bg-white border-b border-gray-200 flex items-center justify-between px-4 lg:px-6 flex-shrink-0 shadow-sm">
          <div className="flex items-center gap-3">
            {/* Mobile menu button */}
            <button
              onClick={() => setSidebarOpen(true)}
              className="p-1.5 text-gray-500 hover:text-gray-700 rounded-lg hover:bg-gray-100 lg:hidden"
            >
              <Menu className="w-5 h-5" />
            </button>

            {/* Breadcrumb */}
            <div className="flex items-center gap-1.5 text-sm">
              {breadcrumbSection && (
                <>
                  <span className="text-gray-400 hidden sm:inline">{breadcrumbSection}</span>
                  <ChevronRight className="w-3.5 h-3.5 text-gray-300 hidden sm:inline" />
                </>
              )}
              <span className="font-semibold text-gray-800">{t(pageTitleKey)}</span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {/* Search */}
            <button className="p-2 text-gray-400 hover:text-gray-600 rounded-lg hover:bg-gray-100 transition-colors hidden sm:flex">
              <Search className="w-4.5 h-4.5" />
            </button>

            {/* Notifications */}
            <button className="p-2 text-gray-400 hover:text-gray-600 rounded-lg hover:bg-gray-100 transition-colors relative">
              <Bell className="w-4.5 h-4.5" />
            </button>

            {/* User avatar (mobile) */}
            <div className="w-8 h-8 rounded-full bg-gradient-to-br from-primary-500 to-primary-700 flex items-center justify-center text-sm font-bold text-white lg:hidden shadow-sm">
              {user?.name?.charAt(0)?.toUpperCase() || '?'}
            </div>
          </div>
        </header>

        {/* Page Content */}
        <main className="flex-1 overflow-auto">
          <div className="p-4 sm:p-6 lg:p-8 max-w-screen-2xl mx-auto">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  );
}
