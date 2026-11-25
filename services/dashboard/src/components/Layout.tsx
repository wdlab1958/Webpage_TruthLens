import { Outlet, Link, useLocation } from 'react-router-dom';
import { useReleaseScope, matchesPage, ScopeBadge, FeatureUnavailable, UsageNoticeBar, MODEL_NOT_INSTALLED_PAGES } from './ReleaseScope';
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
  // Rev 3.0 Phase icons
  Scan,
  AudioLines,
  Eye,
  Fingerprint,
  ShieldAlert,
  Radio,
  AlertTriangle,
  Waves,
  HeartPulse,
  Microscope,
  Volume2,
  Mic2,
  ScanFace,
  Palette,
  Scale,
  Sparkles,
  Zap,
  Network,
  MonitorPlay,
  BookOpen,
  LayoutGrid,
  Layers,
  GitBranch,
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
  { path: '/multi-agent', labelKey: 'nav.multiAgent', icon: Layers },
  { path: '/agent-settings', labelKey: 'nav.agentSettings', icon: Brain },
  { path: '/autogen-debate', labelKey: 'nav.autogenDebate', icon: MessageSquare },
  { path: '/llm-settings', labelKey: 'nav.llmSettings', icon: Server },
  { path: '/adag-redteam', labelKey: 'nav.adagRedTeam', icon: Crosshair },
  { path: '/mc-simulation', labelKey: 'nav.mcFusionSim', icon: FlaskConical },
  { path: '/ontology-pipeline', labelKey: 'nav.ontologyPipeline', icon: GitBranch },
];

// Rev 3.0 — 공간·주파수 도메인 탐지
const spatialItems = [
  { path: '/dm-detection', labelKey: 'nav.dmDetection', icon: Scan },
  { path: '/vit-analysis', labelKey: 'nav.vitAnalysis', icon: Eye },
  { path: '/blending-analysis', labelKey: 'nav.blendingAnalysis', icon: Palette },
  { path: '/frequency-analysis', labelKey: 'nav.frequencyAnalysis', icon: Waves },
  { path: '/foundation-models', labelKey: 'nav.foundationModels', icon: Sparkles },
];

// Rev 3.0 — 시간·생체 도메인
const temporalBioItems = [
  { path: '/temporal-analysis', labelKey: 'nav.temporalAnalysis', icon: MonitorPlay },
  { path: '/lip-forensics', labelKey: 'nav.lipForensics', icon: ScanFace },
  { path: '/micro-expression', labelKey: 'nav.microExpression', icon: Microscope },
  { path: '/gaze-analysis', labelKey: 'nav.gazeAnalysis', icon: Eye },
  { path: '/head-pose', labelKey: 'nav.headPose', icon: HeartPulse },
];

// Rev 3.0 — 오디오 포렌식
const audioForensicItems = [
  { path: '/audio-forensics', labelKey: 'nav.audioForensics', icon: AudioLines },
  { path: '/audio-ssl', labelKey: 'nav.audioSSL', icon: Volume2 },
  { path: '/vocoder-id', labelKey: 'nav.vocoderId', icon: Mic2 },
];

// Rev 3.0 — 포렌식 도구
const forensicToolItems = [
  { path: '/forensic-report', labelKey: 'nav.forensicReport', icon: BookOpen },
  { path: '/fingerprint-db', labelKey: 'nav.fingerprintDB', icon: Fingerprint },
  { path: '/threat-intel', labelKey: 'nav.threatIntel', icon: AlertTriangle },
  { path: '/xai-deep-dive', labelKey: 'nav.xaiDeepDive', icon: Scale },
  { path: '/model-fingerprinter', labelKey: 'nav.modelFingerprinter', icon: Sparkles },
  { path: '/tgd-attribution', labelKey: 'nav.tgdAttribution', icon: Fingerprint },
];

// Rev 3.0 — 방어 & 분류
const defenseItems = [
  { path: '/three-class', labelKey: 'nav.threeClass', icon: ShieldAlert },
  { path: '/proactive-defense', labelKey: 'nav.proactiveDefense', icon: Zap },
];

// Rev 3.0 — 실시간 & 인프라
const infraItems = [
  { path: '/realtime-monitor', labelKey: 'nav.realtimeMonitor', icon: Radio },
  { path: '/model-distillation', labelKey: 'nav.modelDistillation', icon: Network },
];

const bottomItems = [
  { path: '/settings', labelKey: 'nav.settings', icon: Settings },
  { path: '/api-docs', labelKey: 'nav.apiDocs', icon: FileText },
];

// All Rev 3.0 paths for section detection
const rev3SpatialPaths = spatialItems.map(i => i.path);
const rev3TemporalBioPaths = temporalBioItems.map(i => i.path);
const rev3AudioPaths = audioForensicItems.map(i => i.path);
const rev3ForensicPaths = forensicToolItems.map(i => i.path);
const rev3DefensePaths = defenseItems.map(i => i.path);
const rev3InfraPaths = infraItems.map(i => i.path);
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
  // Rev 3.0
  '/dm-detection': 'nav.dmDetection',
  '/vit-analysis': 'nav.vitAnalysis',
  '/blending-analysis': 'nav.blendingAnalysis',
  '/frequency-analysis': 'nav.frequencyAnalysis',
  '/foundation-models': 'nav.foundationModels',
  '/temporal-analysis': 'nav.temporalAnalysis',
  '/lip-forensics': 'nav.lipForensics',
  '/micro-expression': 'nav.microExpression',
  '/gaze-analysis': 'nav.gazeAnalysis',
  '/head-pose': 'nav.headPose',
  '/audio-forensics': 'nav.audioForensics',
  '/audio-ssl': 'nav.audioSSL',
  '/vocoder-id': 'nav.vocoderId',
  '/xai-deep-dive': 'nav.xaiDeepDive',
  '/forensic-report': 'nav.forensicReport',
  '/three-class': 'nav.threeClass',
  '/proactive-defense': 'nav.proactiveDefense',
  '/realtime-monitor': 'nav.realtimeMonitor',
  '/threat-intel': 'nav.threatIntel',
  '/fingerprint-db': 'nav.fingerprintDB',
  '/model-distillation': 'nav.modelDistillation',
  '/multi-agent': 'nav.multiAgent',
  '/tgd-attribution': 'nav.tgdAttribution',
  '/ontology-pipeline': 'nav.ontologyPipeline',
};

function getPageTitleKey(pathname: string): string {
  if (PAGE_TITLE_MAP[pathname]) return PAGE_TITLE_MAP[pathname];
  if (pathname.startsWith('/results/')) return 'results.title';
  const sorted = Object.keys(PAGE_TITLE_MAP).sort((a, b) => b.length - a.length);
  for (const key of sorted) {
    if (pathname.startsWith(key) && key !== '/') return PAGE_TITLE_MAP[key];
  }
  return 'nav.analyze';
}

function getBreadcrumbSection(pathname: string, t: (k: string) => string): string | null {
  if (pathname.startsWith('/admin')) return t('nav.section.management');
  if (['/multi-agent', '/agent-settings', '/autogen-debate', '/llm-settings', '/adag-redteam', '/mc-simulation', '/ontology-pipeline'].some(p => pathname.startsWith(p))) {
    return t('nav.section.agenticAI');
  }
  if (['/', '/history', '/bi'].some(p => pathname === p) || pathname.startsWith('/results/')) {
    return t('nav.section.detection');
  }
  if (['/settings', '/api-docs'].some(p => pathname === p)) return t('nav.section.system');
  if (rev3SpatialPaths.some(p => pathname.startsWith(p))) return t('nav.section.spatialFreq');
  if (rev3TemporalBioPaths.some(p => pathname.startsWith(p))) return t('nav.section.temporalBio');
  if (rev3AudioPaths.some(p => pathname.startsWith(p))) return t('nav.section.audioForensics');
  if (rev3ForensicPaths.some(p => pathname.startsWith(p))) return t('nav.section.forensicTools');
  if (rev3DefensePaths.some(p => pathname.startsWith(p))) return t('nav.section.defense');
  if (rev3InfraPaths.some(p => pathname.startsWith(p))) return t('nav.section.infraRealtime');
  return null;
}

export default function Layout() {
  const location = useLocation();
  const { user, logout } = useAuthStore();
  const t = useT();
  const { locale, setLocale } = useI18nStore();
  // Release scope: pages outside the sellable release are hidden from the menu and never rendered.
  const scope = useReleaseScope();
  const isHidden = (path: string) => matchesPage(scope.hiddenPages, path);
  const pageUnavailable = isHidden(location.pathname) || matchesPage(MODEL_NOT_INSTALLED_PAGES, location.pathname);
  const [langOpen, setLangOpen] = useState(false);
  const [adminOpen, setAdminOpen] = useState(
    location.pathname.startsWith('/admin'),
  );
  const [agentOpen, setAgentOpen] = useState(
    ['/multi-agent', '/agent-settings', '/autogen-debate', '/llm-settings', '/adag-redteam', '/mc-simulation', '/ontology-pipeline'].some(p => location.pathname.startsWith(p)),
  );
  const [spatialOpen, setSpatialOpen] = useState(
    rev3SpatialPaths.some(p => location.pathname.startsWith(p)),
  );
  const [temporalBioOpen, setTemporalBioOpen] = useState(
    rev3TemporalBioPaths.some(p => location.pathname.startsWith(p)),
  );
  const [audioOpen, setAudioOpen] = useState(
    rev3AudioPaths.some(p => location.pathname.startsWith(p)),
  );
  const [forensicOpen, setForensicOpen] = useState(
    rev3ForensicPaths.some(p => location.pathname.startsWith(p)),
  );
  const [defenseOpen, setDefenseOpen] = useState(
    rev3DefensePaths.some(p => location.pathname.startsWith(p)),
  );
  const [infraOpen, setInfraOpen] = useState(
    rev3InfraPaths.some(p => location.pathname.startsWith(p)),
  );
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const langRef = useRef<HTMLDivElement>(null);

  useEffect(() => { setSidebarOpen(false); }, [location.pathname]);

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
    if (isHidden(item.path)) return null;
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
    // a section whose every entry is outside the release disappears entirely (no empty accordions)
    const kids = Array.isArray(children) ? children.flat().filter(Boolean) : children;
    if (Array.isArray(kids) && kids.length === 0) return null;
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
          isOpen ? 'max-h-[600px] opacity-100' : 'max-h-0 opacity-0',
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

        {/* Rev 3.0 — 공간·주파수 도메인 */}
        <div className="pt-3">
          <p className="px-3 pt-2 pb-1.5 text-[10px] font-semibold text-gray-600 uppercase tracking-widest flex items-center gap-1.5">
            <LayoutGrid className="w-3 h-3" />
            {t('nav.section.spatialFreq')}
          </p>
          {renderCollapsibleSection(
            t('nav.section.spatialFreq'),
            Scan,
            spatialOpen,
            setSpatialOpen,
            spatialItems.map(renderNavLink),
            rev3SpatialPaths.some(p => location.pathname.startsWith(p)),
          )}
        </div>

        {/* Rev 3.0 — 시간·생체 도메인 */}
        <div className="pt-1">
          {renderCollapsibleSection(
            t('nav.section.temporalBio'),
            HeartPulse,
            temporalBioOpen,
            setTemporalBioOpen,
            temporalBioItems.map(renderNavLink),
            rev3TemporalBioPaths.some(p => location.pathname.startsWith(p)),
          )}
        </div>

        {/* Rev 3.0 — 오디오 포렌식 */}
        <div className="pt-1">
          {renderCollapsibleSection(
            t('nav.section.audioForensics'),
            AudioLines,
            audioOpen,
            setAudioOpen,
            audioForensicItems.map(renderNavLink),
            rev3AudioPaths.some(p => location.pathname.startsWith(p)),
          )}
        </div>

        {/* Rev 3.0 — 포렌식 도구 */}
        <div className="pt-1">
          {renderCollapsibleSection(
            t('nav.section.forensicTools'),
            Fingerprint,
            forensicOpen,
            setForensicOpen,
            forensicToolItems.map(renderNavLink),
            rev3ForensicPaths.some(p => location.pathname.startsWith(p)),
          )}
        </div>

        {/* Rev 3.0 — 방어 & 분류 */}
        <div className="pt-1">
          {renderCollapsibleSection(
            t('nav.section.defense'),
            ShieldAlert,
            defenseOpen,
            setDefenseOpen,
            defenseItems.map(renderNavLink),
            rev3DefensePaths.some(p => location.pathname.startsWith(p)),
          )}
        </div>

        {/* Rev 3.0 — 실시간 & 인프라 */}
        <div className="pt-1">
          {renderCollapsibleSection(
            t('nav.section.infraRealtime'),
            Radio,
            infraOpen,
            setInfraOpen,
            infraItems.map(renderNavLink),
            rev3InfraPaths.some(p => location.pathname.startsWith(p)),
          )}
        </div>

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
            ['/multi-agent', '/agent-settings', '/autogen-debate', '/llm-settings', '/adag-redteam', '/mc-simulation', '/ontology-pipeline'].some(p => location.pathname.startsWith(p)),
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
      {sidebarOpen && (
        <div
          className="fixed inset-0 bg-black/50 z-40 lg:hidden backdrop-blur-sm"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <aside className="hidden lg:flex w-64 bg-gray-900 text-white flex-col flex-shrink-0">
        {sidebarContent}
      </aside>

      <aside
        className={clsx(
          'fixed inset-y-0 left-0 z-50 w-72 bg-gray-900 text-white flex flex-col transform transition-transform duration-300 ease-in-out lg:hidden',
          sidebarOpen ? 'translate-x-0' : '-translate-x-full',
        )}
      >
        {sidebarContent}
      </aside>

      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <header className="h-14 bg-white border-b border-gray-200 flex items-center justify-between px-4 lg:px-6 flex-shrink-0 shadow-sm">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen(true)}
              className="p-1.5 text-gray-500 hover:text-gray-700 rounded-lg hover:bg-gray-100 lg:hidden"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="flex items-center gap-1.5 text-sm">
              {breadcrumbSection && (
                <>
                  <span className="text-gray-400 hidden sm:inline">{breadcrumbSection}</span>
                  <ChevronRight className="w-3.5 h-3.5 text-gray-300 hidden sm:inline" />
                </>
              )}
              <span className="font-semibold text-gray-800">{t(pageTitleKey)}</span>
              <ScopeBadge pathname={location.pathname} />
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button className="p-2 text-gray-400 hover:text-gray-600 rounded-lg hover:bg-gray-100 transition-colors hidden sm:flex">
              <Search className="w-4.5 h-4.5" />
            </button>
            <button className="p-2 text-gray-400 hover:text-gray-600 rounded-lg hover:bg-gray-100 transition-colors relative">
              <Bell className="w-4.5 h-4.5" />
            </button>
            <div className="w-8 h-8 rounded-full bg-gradient-to-br from-primary-500 to-primary-700 flex items-center justify-center text-sm font-bold text-white lg:hidden shadow-sm">
              {user?.name?.charAt(0)?.toUpperCase() || '?'}
            </div>
          </div>
        </header>

        <UsageNoticeBar />
        <main className="flex-1 overflow-auto">
          <div className="p-4 sm:p-6 lg:p-8 max-w-screen-2xl mx-auto">
            {pageUnavailable ? <FeatureUnavailable pathname={location.pathname} /> : <Outlet />}
          </div>
        </main>
      </div>
    </div>
  );
}
