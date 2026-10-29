import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Building2, Plus, Pencil, Trash2, RotateCcw, X } from 'lucide-react';
import toast from 'react-hot-toast';
import { format } from 'date-fns';
import { useT } from '../i18n';
import { organizationsApi, getErrorMessage } from '../services/api';

interface Organization {
  id: string;
  name: string;
  description: string;
  plan: string;
  monthlyQuota: number;
  monthlyUsed: number;
  quotaResetDay: number;
  isActive: boolean;
  createdAt: string;
  is_test?: boolean;  // FIX-04 / ADR-022
}

interface OrgFormData {
  name: string;
  description: string;
  plan: string;
  monthlyQuota: number;
  quotaResetDay: number;
}

const PLANS = [
  { value: 'FREE', label: 'Free', quota: 100 },
  { value: 'BASIC', label: 'Basic', quota: 1000 },
  { value: 'PROFESSIONAL', label: 'Professional', quota: 10000 },
  { value: 'ENTERPRISE', label: 'Enterprise', quota: 100000 },
];

const defaultForm: OrgFormData = {
  name: '',
  description: '',
  plan: 'FREE',
  monthlyQuota: 100,
  quotaResetDay: 1,
};

export default function OrganizationsPage() {
  const t = useT();
  const queryClient = useQueryClient();

  const [showCreateModal, setShowCreateModal] = useState(false);
  const [editingOrg, setEditingOrg] = useState<Organization | null>(null);
  const [deletingOrg, setDeletingOrg] = useState<Organization | null>(null);
  const [resetUsageOrg, setResetUsageOrg] = useState<Organization | null>(null);
  const [form, setForm] = useState<OrgFormData>({ ...defaultForm });
  // FIX-04 / ADR-022: test organizations are hidden by default; toggle to include them
  const [showTest, setShowTest] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ['organizations', showTest],
    queryFn: () => organizationsApi.listAll(showTest),
  });
  const { data: allData } = useQuery({
    queryKey: ['organizations', true],
    queryFn: () => organizationsApi.listAll(true),
    enabled: !showTest,
  });
  const hiddenTestCount = showTest ? 0 : Math.max(0, ((allData?.data as Organization[] | undefined)?.length ?? 0) - ((data?.data as Organization[] | undefined)?.length ?? 0));

  const createMutation = useMutation({
    mutationFn: (data: OrgFormData) =>
      organizationsApi.create({ name: data.name, description: data.description || undefined, plan: data.plan }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['organizations'] });
      toast.success(t('admin.org.createSuccess'));
      setShowCreateModal(false);
      setForm({ ...defaultForm });
    },
    onError: (err) => toast.error(getErrorMessage(err, t('admin.org.createFailed'))),
  });

  const updateMutation = useMutation({
    mutationFn: ({ orgId, data }: { orgId: string; data: Partial<Organization> }) =>
      organizationsApi.update(orgId, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['organizations'] });
      toast.success(t('admin.org.updateSuccess'));
      setEditingOrg(null);
    },
    onError: (err) => toast.error(getErrorMessage(err, t('admin.org.updateFailed'))),
  });

  const planMutation = useMutation({
    mutationFn: ({ id, plan, monthlyQuota }: { id: string; plan: string; monthlyQuota: number }) =>
      organizationsApi.updatePlan(id, plan, monthlyQuota),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['organizations'] });
      toast.success(t('admin.org.planUpdated'));
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (orgId: string) => organizationsApi.delete(orgId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['organizations'] });
      toast.success(t('admin.org.deleteSuccess'));
      setDeletingOrg(null);
    },
    onError: (err) => toast.error(getErrorMessage(err, t('admin.org.deleteFailed'))),
  });

  const resetUsageMutation = useMutation({
    mutationFn: (orgId: string) => organizationsApi.resetUsage(orgId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['organizations'] });
      toast.success(t('admin.org.resetUsageSuccess'));
      setResetUsageOrg(null);
    },
    onError: (err) => toast.error(getErrorMessage(err, t('admin.org.resetUsageFailed'))),
  });

  const orgs: Organization[] = data?.data || [];

  const openEdit = (org: Organization) => {
    setForm({
      name: org.name,
      description: org.description || '',
      plan: org.plan,
      monthlyQuota: org.monthlyQuota,
      quotaResetDay: org.quotaResetDay || 1,
    });
    setEditingOrg(org);
  };

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    createMutation.mutate(form);
  };

  const handleUpdate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingOrg) return;
    updateMutation.mutate({
      orgId: editingOrg.id,
      data: {
        name: form.name,
        description: form.description,
        plan: form.plan,
        monthlyQuota: form.monthlyQuota,
        quotaResetDay: form.quotaResetDay,
        isActive: editingOrg.isActive,
      },
    });
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Building2 className="w-6 h-6 text-primary-600" />
          <h2 className="text-2xl font-bold text-gray-900">{t('admin.org.title')}</h2>
        </div>
        <div className="flex items-center gap-4">
          <label className="flex items-center gap-2 text-sm text-gray-600 select-none">
            <input type="checkbox" checked={showTest} onChange={(e) => setShowTest(e.target.checked)} className="rounded" />
            {t('admin.org.showTest')}
            {hiddenTestCount > 0 && (
              <span className="text-xs text-gray-400">({t('admin.org.hiddenNote', { n: hiddenTestCount })})</span>
            )}
          </label>
          <button
            onClick={() => { setForm({ ...defaultForm }); setShowCreateModal(true); }}
            className="flex items-center gap-2 px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 transition-colors"
          >
            <Plus className="w-4 h-4" />
            {t('admin.org.addOrg')}
          </button>
        </div>
      </div>

      {/* Organizations Table */}
      <div className="bg-white rounded-xl shadow-sm overflow-hidden">
        <table className="w-full">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">{t('admin.org.name')}</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">{t('admin.org.plan')}</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">{t('admin.org.quota')}</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">{t('admin.org.used')}</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">{t('admin.org.status')}</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">{t('admin.org.createdAt')}</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">{t('admin.org.actions')}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {isLoading ? (
              <tr>
                <td colSpan={7} className="px-6 py-8 text-center text-gray-400">{t('common.loading')}</td>
              </tr>
            ) : orgs.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-6 py-8 text-center text-gray-400">{t('admin.org.noOrgs')}</td>
              </tr>
            ) : (
              orgs.map((org) => (
                <tr key={org.id} className="hover:bg-gray-50">
                  <td className="px-6 py-4">
                    <p className="text-sm font-medium text-gray-900">
                      {org.name}
                      {org.is_test && (
                        <span className="ml-2 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-amber-100 text-amber-800 align-middle">{t('admin.org.testBadge')}</span>
                      )}
                    </p>
                    {org.description && (
                      <p className="text-xs text-gray-400 mt-0.5">{org.description}</p>
                    )}
                  </td>
                  <td className="px-6 py-4">
                    <select
                      value={org.plan}
                      onChange={(e) => {
                        const plan = PLANS.find((p) => p.value === e.target.value);
                        if (plan) {
                          planMutation.mutate({ id: org.id, plan: plan.value, monthlyQuota: plan.quota });
                        }
                      }}
                      className="text-sm border rounded px-2 py-1"
                    >
                      {PLANS.map((p) => (
                        <option key={p.value} value={p.value}>{p.label}</option>
                      ))}
                    </select>
                  </td>
                  <td className="px-6 py-4 text-sm">{org.monthlyQuota.toLocaleString()}</td>
                  <td className="px-6 py-4">
                    <div className="flex items-center gap-2">
                      <div className="flex-1 bg-gray-200 rounded-full h-2 w-24">
                        <div
                          className={`h-2 rounded-full ${
                            org.monthlyUsed / org.monthlyQuota > 0.9
                              ? 'bg-red-500'
                              : org.monthlyUsed / org.monthlyQuota > 0.7
                                ? 'bg-yellow-500'
                                : 'bg-green-500'
                          }`}
                          style={{
                            width: `${Math.min(100, (org.monthlyUsed / org.monthlyQuota) * 100)}%`,
                          }}
                        />
                      </div>
                      <span className="text-xs text-gray-500">
                        {org.monthlyUsed.toLocaleString()}
                      </span>
                    </div>
                  </td>
                  <td className="px-6 py-4">
                    <span
                      className={`text-xs px-2 py-1 rounded-full ${
                        org.isActive
                          ? 'bg-green-100 text-green-700'
                          : 'bg-red-100 text-red-700'
                      }`}
                    >
                      {org.isActive ? t('admin.org.active') : t('admin.org.inactive')}
                    </span>
                  </td>
                  <td className="px-6 py-4 text-sm text-gray-500">
                    {org.createdAt ? format(new Date(org.createdAt), 'yyyy-MM-dd') : '-'}
                  </td>
                  <td className="px-6 py-4">
                    <div className="flex items-center gap-1">
                      <button
                        onClick={() => openEdit(org)}
                        className="p-1.5 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded transition-colors"
                        title={t('admin.org.editOrg')}
                      >
                        <Pencil className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => setResetUsageOrg(org)}
                        className="p-1.5 text-gray-400 hover:text-amber-600 hover:bg-amber-50 rounded transition-colors"
                        title={t('admin.org.resetUsage')}
                      >
                        <RotateCcw className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => setDeletingOrg(org)}
                        className="p-1.5 text-gray-400 hover:text-red-600 hover:bg-red-50 rounded transition-colors"
                        title={t('admin.org.deleteOrg')}
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Create Organization Modal */}
      {showCreateModal && (
        <Modal title={t('admin.org.addOrg')} onClose={() => setShowCreateModal(false)}>
          <form onSubmit={handleCreate} className="space-y-4">
            <FormField label={t('admin.org.name')}>
              <input
                type="text"
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 focus:ring-2 focus:ring-primary-500 outline-none"
              />
            </FormField>
            <FormField label={t('admin.org.description')}>
              <input
                type="text"
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 focus:ring-2 focus:ring-primary-500 outline-none"
              />
            </FormField>
            <FormField label={t('admin.org.plan')}>
              <select
                value={form.plan}
                onChange={(e) => {
                  const plan = PLANS.find((p) => p.value === e.target.value);
                  setForm({ ...form, plan: e.target.value, monthlyQuota: plan?.quota || form.monthlyQuota });
                }}
                className="w-full border rounded-lg px-3 py-2 focus:ring-2 focus:ring-primary-500 outline-none"
              >
                {PLANS.map((p) => (
                  <option key={p.value} value={p.value}>{p.label} ({p.quota.toLocaleString()})</option>
                ))}
              </select>
            </FormField>
            <div className="flex justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setShowCreateModal(false)}
                className="px-4 py-2 border rounded-lg text-gray-600 hover:bg-gray-50"
              >
                {t('common.cancel')}
              </button>
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50"
              >
                {createMutation.isPending ? t('common.loading') : t('common.save')}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Edit Organization Modal */}
      {editingOrg && (
        <Modal title={t('admin.org.editOrg')} onClose={() => setEditingOrg(null)}>
          <form onSubmit={handleUpdate} className="space-y-4">
            <FormField label={t('admin.org.name')}>
              <input
                type="text"
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 focus:ring-2 focus:ring-primary-500 outline-none"
              />
            </FormField>
            <FormField label={t('admin.org.description')}>
              <input
                type="text"
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                className="w-full border rounded-lg px-3 py-2 focus:ring-2 focus:ring-primary-500 outline-none"
              />
            </FormField>
            <FormField label={t('admin.org.plan')}>
              <select
                value={form.plan}
                onChange={(e) => {
                  const plan = PLANS.find((p) => p.value === e.target.value);
                  setForm({ ...form, plan: e.target.value, monthlyQuota: plan?.quota || form.monthlyQuota });
                }}
                className="w-full border rounded-lg px-3 py-2 focus:ring-2 focus:ring-primary-500 outline-none"
              >
                {PLANS.map((p) => (
                  <option key={p.value} value={p.value}>{p.label} ({p.quota.toLocaleString()})</option>
                ))}
              </select>
            </FormField>
            <FormField label={t('admin.org.quota')}>
              <input
                type="number"
                min={1}
                value={form.monthlyQuota}
                onChange={(e) => setForm({ ...form, monthlyQuota: parseInt(e.target.value) || 0 })}
                className="w-full border rounded-lg px-3 py-2 focus:ring-2 focus:ring-primary-500 outline-none"
              />
            </FormField>
            <FormField label={t('admin.org.quotaResetDay')}>
              <input
                type="number"
                min={1}
                max={28}
                value={form.quotaResetDay}
                onChange={(e) => setForm({ ...form, quotaResetDay: parseInt(e.target.value) || 1 })}
                className="w-full border rounded-lg px-3 py-2 focus:ring-2 focus:ring-primary-500 outline-none"
              />
            </FormField>
            <FormField label={t('admin.org.status')}>
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={editingOrg.isActive}
                  onChange={(e) => setEditingOrg({ ...editingOrg, isActive: e.target.checked })}
                  className="w-4 h-4 rounded text-primary-600 focus:ring-primary-500"
                />
                <span className="text-sm text-gray-700">
                  {editingOrg.isActive ? t('admin.org.active') : t('admin.org.inactive')}
                </span>
              </label>
            </FormField>
            <div className="flex justify-end gap-3 pt-2">
              <button
                type="button"
                onClick={() => setEditingOrg(null)}
                className="px-4 py-2 border rounded-lg text-gray-600 hover:bg-gray-50"
              >
                {t('common.cancel')}
              </button>
              <button
                type="submit"
                disabled={updateMutation.isPending}
                className="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50"
              >
                {updateMutation.isPending ? t('common.loading') : t('common.save')}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {/* Delete Confirmation Modal */}
      {deletingOrg && (
        <Modal title={t('admin.org.deleteOrg')} onClose={() => setDeletingOrg(null)}>
          <div className="space-y-4">
            <p className="text-gray-600">{t('admin.org.confirmDelete')}</p>
            <div className="bg-red-50 border border-red-200 rounded-lg p-3">
              <p className="text-sm font-medium text-red-800">{deletingOrg.name}</p>
              {deletingOrg.description && (
                <p className="text-sm text-red-600">{deletingOrg.description}</p>
              )}
              <p className="text-xs text-red-500 mt-1">
                {t('admin.org.plan')}: {deletingOrg.plan} / {t('admin.org.quota')}: {deletingOrg.monthlyQuota.toLocaleString()}
              </p>
            </div>
            <div className="flex justify-end gap-3 pt-2">
              <button
                onClick={() => setDeletingOrg(null)}
                className="px-4 py-2 border rounded-lg text-gray-600 hover:bg-gray-50"
              >
                {t('common.cancel')}
              </button>
              <button
                onClick={() => deleteMutation.mutate(deletingOrg.id)}
                disabled={deleteMutation.isPending}
                className="px-4 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 disabled:opacity-50"
              >
                {deleteMutation.isPending ? t('common.loading') : t('common.delete')}
              </button>
            </div>
          </div>
        </Modal>
      )}

      {/* Reset Usage Confirmation Modal */}
      {resetUsageOrg && (
        <Modal title={t('admin.org.resetUsage')} onClose={() => setResetUsageOrg(null)}>
          <div className="space-y-4">
            <p className="text-gray-600">{t('admin.org.resetUsageConfirm')}</p>
            <div className="bg-amber-50 border border-amber-200 rounded-lg p-3">
              <p className="text-sm font-medium text-amber-800">{resetUsageOrg.name}</p>
              <p className="text-sm text-amber-600">
                {t('admin.org.used')}: {resetUsageOrg.monthlyUsed.toLocaleString()} / {resetUsageOrg.monthlyQuota.toLocaleString()}
              </p>
            </div>
            <div className="flex justify-end gap-3 pt-2">
              <button
                onClick={() => setResetUsageOrg(null)}
                className="px-4 py-2 border rounded-lg text-gray-600 hover:bg-gray-50"
              >
                {t('common.cancel')}
              </button>
              <button
                onClick={() => resetUsageMutation.mutate(resetUsageOrg.id)}
                disabled={resetUsageMutation.isPending}
                className="px-4 py-2 bg-amber-600 text-white rounded-lg hover:bg-amber-700 disabled:opacity-50"
              >
                {resetUsageMutation.isPending ? t('common.loading') : t('common.confirm')}
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}

function Modal({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center">
      <div className="absolute inset-0 bg-black/40" onClick={onClose} />
      <div className="relative bg-white rounded-xl shadow-xl w-full max-w-md mx-4 p-6">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold text-gray-900">{title}</h3>
          <button onClick={onClose} className="p-1 hover:bg-gray-100 rounded">
            <X className="w-5 h-5 text-gray-400" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

function FormField({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="block text-sm font-medium text-gray-700 mb-1">{label}</label>
      {children}
    </div>
  );
}
