const ARABIC_RE = /[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]/g;
const LATIN_RE = /[A-Za-z]/g;

export const UI_TEXT = {
  en: {
    send: 'Send',
    thinking: 'Thinking...',
    you: 'You',
    assistant: 'Assistant',
    accountingAssistant: 'Accounting Assistant',
    clarification: 'Clarification Needed',
    system: 'System',
    error: 'Error',
    networkError: 'Network Error',
    processing: 'Processing your request...',
    fallbackClarification: 'Could you clarify your request?',
    noAnswer: 'No answer returned.',
    newChat: 'Started a new conversation. Ask any accounting question.',
    cacheCleared: (ver) => `Cache cleared (cache version: ${ver ?? 'updated'}).`,
    cacheFailed: 'Failed to clear cache.',
    requestFailed: (status) => `Request failed with HTTP ${status}`,
    unreachable: (msg) => `Could not reach Python API: ${msg}`,
    metrics: 'Metrics',
    period: 'Period',
    to: 'to',
    intent: 'Intent',
    source: 'Source',
    connected: (name) => `Connected (${name || '.NET API'})`,
    pythonOnly: 'Python OK (.NET unavailable)',
    offline: 'API Offline',
  },
  ar: {
    send: 'إرسال',
    thinking: 'جاري التفكير...',
    you: 'أنت',
    assistant: 'المساعد',
    accountingAssistant: 'المساعد المحاسبي',
    clarification: 'مطلوب توضيح',
    system: 'النظام',
    error: 'خطأ',
    networkError: 'خطأ في الشبكة',
    processing: 'جاري معالجة طلبك المحاسبي...',
    fallbackClarification: 'هل يمكنك توضيح طلبك؟',
    noAnswer: 'لم يتم إرجاع إجابة.',
    newChat: 'تم بدء محادثة جديدة. يمكنك طرح أي سؤال محاسبي.',
    cacheCleared: (ver) => `تم مسح الذاكرة المؤقتة (إصدار cache: ${ver ?? 'محدّث'}).`,
    cacheFailed: 'فشل مسح الذاكرة المؤقتة.',
    requestFailed: (status) => `فشل الطلب برمز HTTP ${status}`,
    unreachable: (msg) => `تعذر الاتصال بخدمة Python API: ${msg}`,
    metrics: 'المقاييس',
    period: 'الفترة',
    to: 'إلى',
    intent: 'النية',
    source: 'المصدر',
    connected: (name) => `متصل (${name || '.NET API'})`,
    pythonOnly: 'خدمة الذكاء الاصطناعي غير متصله بالنظام',
    offline: 'الخدمة غير متصلة',
  },
};

export function detectLanguage(text) {
  const value = String(text || '');
  const arabicMatches = value.match(ARABIC_RE);
  const latinMatches = value.match(LATIN_RE);
  const arabicCount = arabicMatches ? arabicMatches.length : 0;
  const latinCount = latinMatches ? latinMatches.length : 0;

  if (arabicCount === 0 && latinCount === 0) return null;
  if (arabicCount > 0 && latinCount === 0) return 'ar';
  if (latinCount > 0 && arabicCount === 0) return 'en';
  return arabicCount >= latinCount ? 'ar' : 'en';
}

export function detectDirection(text, fallbackLang = 'en') {
  const lang = detectLanguage(text) || fallbackLang;
  return lang === 'ar' ? 'rtl' : 'ltr';
}

export function translate(lang, key, ...args) {
  const dict = UI_TEXT[lang] || UI_TEXT.en;
  const entry = dict[key];
  return typeof entry === 'function' ? entry(...args) : entry;
}
