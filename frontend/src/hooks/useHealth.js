import { useCallback, useEffect, useState } from 'react';
import { chatApi } from '../api/chatApi';
import { translate } from '../utils/language';

export function useHealth(lang = 'en', enabled = true) {
  const [status, setStatus] = useState('checking'); // 'checking' | 'ok' | 'warn' | 'error'
  const [company, setCompany] = useState('');

  const checkHealth = useCallback(async () => {
    if (!enabled) return;
    setStatus('checking');
    try {
      await chatApi.checkPythonHealth();
      try {
        const data = await chatApi.checkDataHealth();
        setCompany(data?.company || '');
        setStatus('ok');
      } catch {
        setStatus('warn');
      }
    } catch {
      setStatus('error');
    }
  }, [enabled]);

  useEffect(() => {
    checkHealth();
  }, [checkHealth]);

  let label = 'Checking API...';
  if (status === 'ok') label = translate(lang, 'connected', company);
  else if (status === 'warn') label = translate(lang, 'pythonOnly');
  else if (status === 'error') label = translate(lang, 'offline');

  return { status, label, company, checkHealth };
}
