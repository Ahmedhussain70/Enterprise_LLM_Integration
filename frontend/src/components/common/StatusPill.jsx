import React from 'react';

export function StatusPill({ status = 'checking', label }) {
  return (
    <div className={`status-pill status-${status}`} title="Backend connectivity">
      <span className="dot" />
      <span>{label}</span>
    </div>
  );
}
