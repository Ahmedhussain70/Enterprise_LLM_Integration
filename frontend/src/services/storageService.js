const AUTH_TOKEN_KEY = 'accounting_ai_auth_token';
const CONVERSATION_KEY = 'accounting_ai_conversation_id';
const LANG_KEY = 'accounting_ai_language';

export const storageService = {
  getToken() {
    try {
      return (sessionStorage.getItem(AUTH_TOKEN_KEY) || '').trim();
    } catch {
      return '';
    }
  },
  setToken(token) {
    try {
      if (token) {
        sessionStorage.setItem(AUTH_TOKEN_KEY, token);
      } else {
        sessionStorage.removeItem(AUTH_TOKEN_KEY);
      }
    } catch {
      // Ignore storage errors
    }
  },
  clearToken() {
    try {
      sessionStorage.removeItem(AUTH_TOKEN_KEY);
    } catch {
      // Ignore storage errors
    }
  },
  getConversationId() {
    try {
      return sessionStorage.getItem(CONVERSATION_KEY) || null;
    } catch {
      return null;
    }
  },
  setConversationId(id) {
    try {
      if (id) {
        sessionStorage.setItem(CONVERSATION_KEY, id);
      } else {
        sessionStorage.removeItem(CONVERSATION_KEY);
      }
    } catch {
      // Ignore storage errors
    }
  },
  getLanguage() {
    try {
      return sessionStorage.getItem(LANG_KEY) === 'ar' ? 'ar' : 'en';
    } catch {
      return 'en';
    }
  },
  setLanguage(lang) {
    try {
      if (lang === 'ar' || lang === 'en') {
        sessionStorage.setItem(LANG_KEY, lang);
      }
    } catch {
      // Ignore storage errors
    }
  },
};
