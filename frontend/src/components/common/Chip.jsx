import React from 'react';

export function Chip({ variant = '', children }) {
  const cls = variant ? `chip chip-${variant}` : 'chip';
  return <span className={cls}>{children}</span>;
}
