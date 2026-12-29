import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { BrandLogo } from '../../components/layout/BrandLogo';
import { Button } from '../../components/common/Button';
import { Chip } from '../../components/common/Chip';
import { useAuth } from '../../hooks/useAuth';
import '../Admin/Admin.css';

export function ProfilePage() {
  const { user, isAdmin, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  return (
    <div className="admin-shell">
      <aside className="admin-sidebar">
        <BrandLogo title="AI Platform" subtitle="Account & Session" />
        <div className="sidebar-footer">
          <Link to="/" className="btn btn-secondary">
            AI Chat
          </Link>
          {isAdmin && (
            <Link to="/admin" className="btn btn-secondary">
              Admin Dashboard
            </Link>
          )}
          <Button variant="secondary" onClick={handleLogout}>
            Logout
          </Button>
        </div>
      </aside>

      <main className="admin-main">
        <div className="section-header">
          <h2>User Profile</h2>
        </div>

        <div className="panel" style={{ maxWidth: 560 }}>
          <div style={{ display: 'grid', gap: 14 }}>
            <div>
              <div className="muted">Username / Name</div>
              <strong>{user?.name || user?.username || '-'}</strong>
            </div>
            <div>
              <div className="muted">Email</div>
              <code>{user?.email || '-'}</code>
            </div>
            <div>
              <div className="muted">Role</div>
              <Chip variant={isAdmin ? 'ok' : ''}>{user?.role || 'user'}</Chip>
            </div>
            <div>
              <div className="muted">User ID</div>
              <code>{user?.user_id || user?.id || '-'}</code>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
