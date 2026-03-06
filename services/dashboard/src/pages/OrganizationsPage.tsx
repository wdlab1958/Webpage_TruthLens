import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Building2, Plus } from 'lucide-react';
import toast from 'react-hot-toast';
import { useT } from '../i18n';
import api from '../services/api';

interface Organization {
  id: string;
  name: string;
  description: string;
  plan: string;
  monthlyQuota: number;
  monthlyUsed: number;
  isActive: boolean;
  createdAt: string;
}

const PLANS = [
  { value: 'FREE', label: 'Free', quota: 100 },
  { value: 'BASIC', label: 'Basic', quota: 1000 },
  { value: 'PROFESSIONAL', label: 'Professional', quota: 10000 },
  { value: 'ENTERPRISE', label: 'Enterprise', quota: 100000 },
];

export default function OrganizationsPage() {
  const t = useT();
  const queryClient = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [newName, setNewName] = useState('');
  const [newDesc, setNewDesc] = useState('');

  const { data, isLoading } = useQuery({
    queryKey: ['organizations'],
    queryFn: () => api.get('/organizations'),
  });

  const createMutation = useMutation({
    mutationFn: (body: { name: string; description?: string }) =>
      api.post('/organizations', body),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['organizations'] });
      toast.success('Organization created');
      setShowCreate(false);
      setNewName('');
      setNewDesc('');
    },
    onError: () => toast.error('Failed to create organization'),
  });

  const planMutation = useMutation({
    mutationFn: ({
      id,
      plan,
      monthlyQuota,
    }: {
      id: string;
      plan: string;
      monthlyQuota: number;
    }) => api.put(`/organizations/${id}/plan`, { plan, monthlyQuota }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['organizations'] });
      toast.success('Plan updated');
    },
  });

  const orgs: Organization[] = data?.data || [];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Building2 className="w-6 h-6 text-primary-600" />
          <h2 className="text-2xl font-bold text-gray-900">
            {t('admin.org.title')}
          </h2>
        </div>
        <button
          onClick={() => setShowCreate(!showCreate)}
          className="flex items-center gap-2 px-4 py-2 bg-primary-600 text-white rounded-lg text-sm hover:bg-primary-700"
        >
          <Plus className="w-4 h-4" />
          New Organization
        </button>
      </div>

      {showCreate && (
        <div className="bg-white rounded-xl shadow-sm p-6">
          <h3 className="text-lg font-semibold mb-4">Create Organization</h3>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              createMutation.mutate({
                name: newName,
                description: newDesc || undefined,
              });
            }}
            className="flex gap-3"
          >
            <input
              type="text"
              placeholder="Organization name"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              className="flex-1 px-4 py-2 border rounded-lg text-sm focus:ring-2 focus:ring-primary-500 outline-none"
              required
            />
            <input
              type="text"
              placeholder="Description (optional)"
              value={newDesc}
              onChange={(e) => setNewDesc(e.target.value)}
              className="flex-1 px-4 py-2 border rounded-lg text-sm focus:ring-2 focus:ring-primary-500 outline-none"
            />
            <button
              type="submit"
              disabled={createMutation.isPending}
              className="px-6 py-2 bg-primary-600 text-white rounded-lg text-sm hover:bg-primary-700 disabled:opacity-50"
            >
              Create
            </button>
          </form>
        </div>
      )}

      <div className="bg-white rounded-xl shadow-sm overflow-hidden">
        <table className="w-full">
          <thead className="bg-gray-50">
            <tr>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">
                Name
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">
                {t('admin.org.plan')}
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">
                {t('admin.org.quota')}
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">
                {t('admin.org.used')}
              </th>
              <th className="px-6 py-3 text-left text-xs font-medium text-gray-500 uppercase">
                Status
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {isLoading ? (
              <tr>
                <td colSpan={5} className="px-6 py-8 text-center text-gray-400">
                  {t('common.loading')}
                </td>
              </tr>
            ) : orgs.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-6 py-8 text-center text-gray-400">
                  No organizations found
                </td>
              </tr>
            ) : (
              orgs.map((org) => (
                <tr key={org.id} className="hover:bg-gray-50">
                  <td className="px-6 py-4">
                    <p className="text-sm font-medium text-gray-900">
                      {org.name}
                    </p>
                    {org.description && (
                      <p className="text-xs text-gray-400">{org.description}</p>
                    )}
                  </td>
                  <td className="px-6 py-4">
                    <select
                      value={org.plan}
                      onChange={(e) => {
                        const plan = PLANS.find(
                          (p) => p.value === e.target.value,
                        );
                        if (plan) {
                          planMutation.mutate({
                            id: org.id,
                            plan: plan.value,
                            monthlyQuota: plan.quota,
                          });
                        }
                      }}
                      className="text-sm border rounded px-2 py-1"
                    >
                      {PLANS.map((p) => (
                        <option key={p.value} value={p.value}>
                          {p.label}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="px-6 py-4 text-sm">
                    {org.monthlyQuota.toLocaleString()}
                  </td>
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
                      {org.isActive ? 'Active' : 'Inactive'}
                    </span>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
