import { useState } from 'react';
import { Globe, Mail, User, Lock } from 'lucide-react';
import toast from 'react-hot-toast';
import { useAuthStore } from '../stores/authStore';
import { useI18nStore, useT, LOCALE_LABELS, Locale } from '../i18n';
import api, { getErrorMessage } from '../services/api';

export default function SettingsPage() {
  const t = useT();
  const { user } = useAuthStore();
  const { locale, setLocale } = useI18nStore();

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <h2 className="text-2xl font-bold text-gray-900">{t('settings.title')}</h2>

      {/* Language Settings */}
      <div className="bg-white rounded-xl shadow-sm p-6">
        <div className="flex items-center gap-2 mb-4">
          <Globe className="w-5 h-5 text-gray-500" />
          <h3 className="text-lg font-semibold">{t('settings.language')}</h3>
        </div>
        <div className="grid grid-cols-4 gap-2">
          {(Object.keys(LOCALE_LABELS) as Locale[]).map((loc) => (
            <button
              key={loc}
              onClick={() => setLocale(loc)}
              className={`px-4 py-3 rounded-lg text-sm font-medium transition-colors ${
                locale === loc
                  ? 'bg-primary-600 text-white'
                  : 'bg-gray-50 text-gray-600 hover:bg-gray-100 border'
              }`}
            >
              {LOCALE_LABELS[loc]}
            </button>
          ))}
        </div>
      </div>

      {/* Profile Info */}
      <div className="bg-white rounded-xl shadow-sm p-6">
        <div className="flex items-center gap-2 mb-4">
          <User className="w-5 h-5 text-gray-500" />
          <h3 className="text-lg font-semibold">{t('settings.profile')}</h3>
        </div>
        <div className="space-y-3">
          <div className="flex justify-between py-2 border-b">
            <span className="text-sm text-gray-500">{t('settings.name')}</span>
            <span className="text-sm font-medium">{user?.name}</span>
          </div>
          <div className="flex justify-between py-2 border-b">
            <span className="text-sm text-gray-500">{t('settings.email')}</span>
            <span className="text-sm font-medium">{user?.email}</span>
          </div>
          <div className="flex justify-between py-2 border-b">
            <span className="text-sm text-gray-500">{t('settings.role')}</span>
            <span className="text-sm font-medium">{user?.role}</span>
          </div>
        </div>
      </div>

      {/* Email Verification */}
      <EmailVerificationSection />

      {/* Password Change */}
      <div className="bg-white rounded-xl shadow-sm p-6">
        <div className="flex items-center gap-2 mb-4">
          <Lock className="w-5 h-5 text-gray-500" />
          <h3 className="text-lg font-semibold">{t('settings.changePassword')}</h3>
        </div>
        <PasswordChangeForm />
      </div>
    </div>
  );
}

function EmailVerificationSection() {
  const t = useT();
  const { user } = useAuthStore();
  const [code, setCode] = useState('');
  const [codeSent, setCodeSent] = useState(false);
  const [loading, setLoading] = useState(false);

  const requestCode = async () => {
    setLoading(true);
    try {
      await api.post('/auth/request-code', { email: user?.email });
      setCodeSent(true);
      toast.success(t('settings.codeSent'));
    } catch {
      toast.error(t('settings.codeSendFailed'));
    } finally {
      setLoading(false);
    }
  };

  const verifyCode = async () => {
    setLoading(true);
    try {
      await api.post('/auth/verify-code', { email: user?.email, code });
      toast.success(t('settings.verifySuccess'));
      setCodeSent(false);
      setCode('');
    } catch (err: any) {
      toast.error(getErrorMessage(err, t('settings.verifyFailed')));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-white rounded-xl shadow-sm p-6">
      <div className="flex items-center gap-2 mb-4">
        <Mail className="w-5 h-5 text-gray-500" />
        <h3 className="text-lg font-semibold">{t('settings.emailVerification')}</h3>
      </div>

      {!codeSent ? (
        <div className="flex items-center justify-between">
          <p className="text-sm text-gray-600">{user?.email}</p>
          <button
            onClick={requestCode}
            disabled={loading}
            className="px-4 py-2 bg-primary-600 text-white rounded-lg text-sm hover:bg-primary-700 disabled:opacity-50"
          >
            {loading ? '...' : t('settings.requestCode')}
          </button>
        </div>
      ) : (
        <div className="flex gap-3">
          <input
            type="text"
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, ''))}
            placeholder="000000"
            className="flex-1 px-4 py-2 border rounded-lg text-center text-lg tracking-widest font-mono focus:ring-2 focus:ring-primary-500 outline-none"
          />
          <button
            onClick={verifyCode}
            disabled={loading || code.length !== 6}
            className="px-6 py-2 bg-primary-600 text-white rounded-lg text-sm hover:bg-primary-700 disabled:opacity-50"
          >
            {t('settings.verifyCode')}
          </button>
        </div>
      )}
    </div>
  );
}

function PasswordChangeForm() {
  const t = useT();
  const [currentPw, setCurrentPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [confirmPw, setConfirmPw] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (newPw !== confirmPw) {
      toast.error(t('settings.pwMismatch'));
      return;
    }
    if (newPw.length < 8) {
      toast.error(t('settings.pwTooShort'));
      return;
    }
    setLoading(true);
    try {
      await api.put('/users/me/password', {
        currentPassword: currentPw,
        newPassword: newPw,
      });
      toast.success(t('settings.pwChanged'));
      setCurrentPw('');
      setNewPw('');
      setConfirmPw('');
    } catch {
      toast.error(t('settings.pwChangeFailed'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-3">
      <input
        type="password"
        placeholder={t('settings.currentPasswordPh')}
        value={currentPw}
        onChange={(e) => setCurrentPw(e.target.value)}
        className="w-full px-4 py-2 border rounded-lg text-sm focus:ring-2 focus:ring-primary-500 outline-none"
        required
      />
      <input
        type="password"
        placeholder={t('settings.newPasswordPh')}
        value={newPw}
        onChange={(e) => setNewPw(e.target.value)}
        className="w-full px-4 py-2 border rounded-lg text-sm focus:ring-2 focus:ring-primary-500 outline-none"
        required
        minLength={8}
      />
      <input
        type="password"
        placeholder={t('settings.confirmPasswordPh')}
        value={confirmPw}
        onChange={(e) => setConfirmPw(e.target.value)}
        className="w-full px-4 py-2 border rounded-lg text-sm focus:ring-2 focus:ring-primary-500 outline-none"
        required
      />
      <button
        type="submit"
        disabled={loading}
        className="px-6 py-2 bg-primary-600 text-white rounded-lg text-sm hover:bg-primary-700 disabled:opacity-50"
      >
        {loading ? t('settings.changing') : t('settings.changePassword')}
      </button>
    </form>
  );
}
