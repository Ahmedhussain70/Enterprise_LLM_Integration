import React from 'react';

const SAMPLE_PROMPTS = [
  {
    label: 'Revenue, expenses & net profit (May–Dec 2026)',
    question:
      'Calculate the total revenue, total expenses, and net profit from May 2026 to December 2026.',
  },
  {
    label: 'Test clarification flow (missing period)',
    question: 'Calculate total revenue, total expenses, and net profit.',
  },
  {
    label: 'Balance sheet as of Dec 31, 2026',
    question: 'Show our balance sheet as of December 31, 2026.',
  },
  {
    label: 'Inventory valuation & low stock',
    question: 'What is our current inventory valuation and low stock status?',
  },
];

export function ChatWelcome({ onSelectPrompt }) {
  return (
    <div className="welcome-card">
      <h2>Ask an accounting, inventory, or orders question</h2>
      <p>
        Try a complete question or answer follow-up clarifications naturally — your metrics and date
        ranges are preserved across turns.
      </p>
      <div className="sample-prompts">
        {SAMPLE_PROMPTS.map((item) => (
          <button
            key={item.label}
            type="button"
            className="sample-btn"
            onClick={() => onSelectPrompt(item.question)}
          >
            {item.label}
          </button>
        ))}
      </div>
    </div>
  );
}
