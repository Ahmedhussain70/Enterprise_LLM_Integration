import React from 'react';
import { Chip } from '../common/Chip';
import { detectDirection } from '../../utils/language';

function FormattedText({ text }) {
  const lines = String(text || '').split(/\r?\n/);
  return lines.map((line, lineIdx) => {
    const cleaned = line.replace(/^#{1,6}\s*/, '');
    const parts = cleaned.split(/(\*\*[^*]+\*\*)/g);
    return (
      <p key={lineIdx} dir="auto">
        {parts.map((part, partIdx) => {
          if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
            return <strong key={partIdx}>{part.slice(2, -2)}</strong>;
          }
          return <React.Fragment key={partIdx}>{part}</React.Fragment>;
        })}
      </p>
    );
  });
}

export function ChatMessage({ message }) {
  const { kind, roleLabel, text, metaChips = [], lang = 'en' } = message;
  const dir = detectDirection(text, lang);

  return (
    <div className={`message message-${kind}`} data-lang={lang} dir={dir}>
      <div className="message-role">{roleLabel}</div>
      <div className="message-body" dir={dir}>
        <FormattedText text={text} />
      </div>
      {metaChips.length > 0 && (
        <div className="message-meta">
          {metaChips.map((chip, idx) => (
            <Chip key={idx} variant={chip.variant || ''}>
              {chip.label}
            </Chip>
          ))}
        </div>
      )}
    </div>
  );
}
