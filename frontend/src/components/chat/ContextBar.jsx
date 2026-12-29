import React from 'react';
import { Chip } from '../common/Chip';

export function ContextBar({ conversationId, chips = [], lang = 'en' }) {
  return (
    <section className="context-bar" aria-label="Conversation state">
      <div className="context-item">
        <span className="context-label">Conversation:</span>
        <code title={conversationId || ''}>
          {conversationId ? conversationId.slice(0, 12) : 'new'}
        </code>
      </div>
      <div className="collected-chips" dir={lang === 'ar' ? 'rtl' : 'ltr'}>
        {chips.map((chip, idx) => (
          <Chip key={idx} variant={chip.variant || ''}>
            {chip.label}
          </Chip>
        ))}
      </div>
    </section>
  );
}
