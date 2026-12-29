import React from 'react';
import { useNavigate } from 'react-router-dom';
import { BrandLogo } from '../components/layout/BrandLogo';
import { Button } from '../components/common/Button';
import { StatusPill } from '../components/common/StatusPill';
import { useAuth } from '../hooks/useAuth';

export function ChatLayout({
  healthStatus,
  healthLabel,
  onClearCache,
  isClearingCache,
  onNewChat,
  children,
}) {
  const { isAdmin, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  return (
    <div className="app-shell">
      <header className="topbar">
        <BrandLogo
          title="AI Assistant"
          subtitle="Connected to Python FastAPI & .NET Accounting API"
        />

        <div className="topbar-actions">
          <StatusPill status={healthStatus} label={healthLabel} />
          {isAdmin && (
            <Button variant="secondary" onClick={() => navigate('/admin')}>
              Admin Dashboard
            </Button>
          )}
          <Button variant="secondary" onClick={() => navigate('/profile')}>
            Profile
          </Button>
          <Button variant="secondary" onClick={onClearCache} disabled={isClearingCache}>
            {isClearingCache ? 'Clearing...' : 'Clear Cache'}
          </Button>
          <Button variant="secondary" onClick={onNewChat}>
            New Chat
          </Button>
          <Button variant="secondary" onClick={handleLogout}>
            Logout
          </Button>
        </div>
      </header>

      {children}
    </div>
  );
}
