import React, { useEffect, useRef } from 'react';
import { detectLanguage, translate } from '../../utils/language';

const MAX_TEXTAREA_HEIGHT = 180;

export function ChatComposer({ value, onChange, onSubmit, isBusy, lang }) {
  const textareaRef = useRef(null);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    const nextHeight = Math.min(el.scrollHeight, MAX_TEXTAREA_HEIGHT);
    el.style.height = `${nextHeight}px`;
    el.style.overflowY = el.scrollHeight > MAX_TEXTAREA_HEIGHT ? 'auto' : 'hidden';
  }, [value]);

  useEffect(() => {
    if (!isBusy && textareaRef.current) {
      textareaRef.current.focus();
    }
  }, [isBusy]);

  const trimmed = value.trim();
  const canSend = trimmed.length > 0 && !isBusy;
  const labelText = isBusy ? translate(lang, 'thinking') : translate(lang, 'send');
  const inputDir = (detectLanguage(value) || lang) === 'ar' ? 'rtl' : 'ltr';

  const handleKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      if (canSend) {
        onSubmit();
      }
    }
  };

  return (
    <form
      className="composer"
      onSubmit={(e) => {
        e.preventDefault();
        if (canSend) onSubmit();
      }}
    >
      <textarea
        ref={textareaRef}
        rows={1}
        dir={inputDir}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="Ask an accounting question (e.g., Calculate revenue, expenses, and net profit from May 2026 to December 2026)..."
        aria-label="Message input"
      />
      <button
        type="submit"
        className={`btn btn-primary send-btn ${isBusy ? 'is-loading' : ''}`}
        disabled={!canSend}
        aria-busy={isBusy}
        aria-label={labelText}
      >
        {isBusy ? (
          <span className="spinner-inline" aria-hidden="true" />
        ) : (
          <svg
            className="send-icon"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <path d="M12 19V5" />
            <path d="m5 12 7-7 7 7" />
          </svg>
        )}
        <span className="send-label">{labelText}</span>
      </button>
    </form>
  );
}
