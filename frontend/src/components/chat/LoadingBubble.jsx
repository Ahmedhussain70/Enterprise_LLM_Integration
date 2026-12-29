import React from 'react';
import { translate } from '../../utils/language';

export function LoadingBubble({ lang = 'en' }) {
  const thinking = translate(lang, 'thinking');
  return (
    <div
      className="message message-assistant message-loading"
      data-lang={lang}
      dir={lang === 'ar' ? 'rtl' : 'ltr'}
      role="status"
      aria-live="polite"
      aria-label={thinking}
    >
      <div className="loading-dots" aria-hidden="true">
        <span className="loading-dot" />
        <span className="loading-dot" />
        <span className="loading-dot" />
      </div>
      <span className="sr-only">{thinking}</span>
    </div>
  );
}
