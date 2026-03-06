import { create } from 'zustand';
import { persist } from 'zustand/middleware';

import ko from './locales/ko.json';
import en from './locales/en.json';
import ja from './locales/ja.json';
import zh from './locales/zh.json';

export type Locale = 'ko' | 'en' | 'ja' | 'zh';

const messages: Record<Locale, Record<string, any>> = { ko, en, ja, zh };

export const LOCALE_LABELS: Record<Locale, string> = {
  ko: '한국어',
  en: 'English',
  ja: '日本語',
  zh: '中文',
};

function getNestedValue(obj: any, path: string): string | undefined {
  return path.split('.').reduce((acc, key) => acc?.[key], obj);
}

export function t(key: string, locale: Locale, params?: Record<string, string | number>): string {
  let value = getNestedValue(messages[locale], key);
  if (value === undefined) {
    value = getNestedValue(messages['en'], key);
  }
  if (value === undefined) return key;

  if (params) {
    for (const [k, v] of Object.entries(params)) {
      value = value.replace(new RegExp(`\\{${k}\\}`, 'g'), String(v));
    }
  }
  return value;
}

interface I18nState {
  locale: Locale;
  setLocale: (locale: Locale) => void;
}

export const useI18nStore = create<I18nState>()(
  persist(
    (set) => ({
      locale: 'ko',
      setLocale: (locale) => set({ locale }),
    }),
    { name: 'truthlens-locale' },
  ),
);

export function useT() {
  const locale = useI18nStore((s) => s.locale);
  return (key: string, params?: Record<string, string | number>) => t(key, locale, params);
}
