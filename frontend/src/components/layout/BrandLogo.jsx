import React from 'react';

export function BrandLogo({ title = 'AI Assistant', subtitle = '' }) {
  return (
    <div className="brand">
      <div className="brand-badge">AI</div>
      <div>
        <h1>{title}</h1>
        {subtitle && <p className="subtitle">{subtitle}</p>}
      </div>
    </div>
  );
}
