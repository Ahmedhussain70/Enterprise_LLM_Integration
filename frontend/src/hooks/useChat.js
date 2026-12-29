import { useCallback, useState } from 'react';
import { chatApi } from '../api/chatApi';
import { storageService } from '../services/storageService';
import { extractErrorMessage } from '../utils/errors';
import { detectLanguage, translate } from '../utils/language';

let msgSeq = 1;
const nextId = () => `msg-${msgSeq++}`;

export function useChat() {
  const [messages, setMessages] = useState([]);
  const [conversationId, setConversationIdState] = useState(() =>
    storageService.getConversationId()
  );
  const [lang, setLangState] = useState(() => storageService.getLanguage());
  const [contextChips, setContextChips] = useState([]);
  const [isBusy, setIsBusy] = useState(false);
  const [isClearingCache, setIsClearingCache] = useState(false);

  const setLang = useCallback((nextLang) => {
    if (nextLang !== 'ar' && nextLang !== 'en') return;
    setLangState(nextLang);
    storageService.setLanguage(nextLang);
  }, []);

  const setConversationId = useCallback((id) => {
    const value = id || null;
    setConversationIdState(value);
    storageService.setConversationId(value);
  }, []);

  const appendMessage = useCallback((kind, roleLabel, text, metaChips = [], msgLang = 'en') => {
    setMessages((prev) => [
      ...prev,
      { id: nextId(), kind, roleLabel, text, metaChips, lang: msgLang },
    ]);
  }, []);

  const sendQuestion = useCallback(
    async (question) => {
      const trimmed = String(question || '').trim();
      if (!trimmed || isBusy) return;

      const detected = detectLanguage(trimmed);
      const activeLang = detected || lang;
      if (detected) setLang(detected);

      appendMessage('user', translate(activeLang, 'you'), trimmed, [], activeLang);
      setIsBusy(true);

      try {
        const data = await chatApi.ask({ question: trimmed, conversationId });
        if (data?.conversation_id) {
          setConversationId(data.conversation_id);
        }

        if (data?.status === 'needs_clarification') {
          const collected = data.collected_state || {};
          const nextChips = [];
          if (Array.isArray(collected.metrics) && collected.metrics.length) {
            nextChips.push({
              label: `${translate(activeLang, 'metrics')}: ${collected.metrics.join(', ')}`,
            });
          }
          if (collected.period?.start_date || collected.period?.end_date) {
            nextChips.push({
              label: `${translate(activeLang, 'period')}: ${collected.period.start_date || '?'} ${translate(activeLang, 'to')} ${collected.period.end_date || '?'}`,
            });
          }
          if (Array.isArray(data.missing_fields) && data.missing_fields.length) {
            nextChips.push({
              label: `Needs: ${data.missing_fields.join(', ')}`,
              variant: 'warn',
            });
          }
          setContextChips(nextChips);

          appendMessage(
            'clarification',
            translate(activeLang, 'clarification'),
            data.clarification_question || translate(activeLang, 'fallbackClarification'),
            [],
            activeLang
          );
        } else if (data?.status === 'ok') {
          const chips = [];
          if (data.intent) {
            chips.push({ label: `${translate(activeLang, 'intent')}: ${data.intent}` });
          }
          if (data.period && (data.period.start_date || data.period.end_date)) {
            chips.push({
              label: `${translate(activeLang, 'period')}: ${data.period.start_date || '?'} ${translate(activeLang, 'to')} ${data.period.end_date || '?'}`,
            });
          }
          if (data.source) {
            chips.push({
              label: `${translate(activeLang, 'source')}: ${data.source}`,
              variant: 'source',
            });
          }
          setContextChips(chips);

          appendMessage(
            'assistant',
            translate(activeLang, 'accountingAssistant'),
            data.answer || translate(activeLang, 'noAnswer'),
            chips,
            activeLang
          );
        } else {
          appendMessage(
            'assistant',
            translate(activeLang, 'assistant'),
            JSON.stringify(data, null, 2),
            [],
            activeLang
          );
        }
      } catch (err) {
        if (err.response) {
          const msg = extractErrorMessage(
            err,
            translate(activeLang, 'requestFailed', err.response.status)
          );
          appendMessage('error', translate(activeLang, 'error'), msg, [], activeLang);
        } else {
          appendMessage(
            'error',
            translate(activeLang, 'networkError'),
            translate(activeLang, 'unreachable', err.message),
            [],
            activeLang
          );
        }
      } finally {
        setIsBusy(false);
      }
    },
    [appendMessage, conversationId, isBusy, lang, setConversationId, setLang]
  );

  const startNewChat = useCallback(() => {
    setConversationId(null);
    setContextChips([]);
    setMessages([
      {
        id: nextId(),
        kind: 'assistant',
        roleLabel: translate(lang, 'system'),
        text: translate(lang, 'newChat'),
        metaChips: [],
        lang,
      },
    ]);
  }, [lang, setConversationId]);

  const clearCache = useCallback(async () => {
    setIsClearingCache(true);
    try {
      const data = await chatApi.invalidateCache();
      appendMessage(
        'assistant',
        translate(lang, 'system'),
        translate(lang, 'cacheCleared', data?.cache_version),
        [],
        lang
      );
    } catch (err) {
      const msg = err.response
        ? extractErrorMessage(err, translate(lang, 'cacheFailed'))
        : err.message;
      appendMessage(
        'error',
        err.response ? translate(lang, 'error') : translate(lang, 'networkError'),
        msg,
        [],
        lang
      );
    } finally {
      setIsClearingCache(false);
    }
  }, [appendMessage, lang]);

  return {
    messages,
    conversationId,
    contextChips,
    lang,
    isBusy,
    isClearingCache,
    sendQuestion,
    startNewChat,
    clearCache,
  };
}
