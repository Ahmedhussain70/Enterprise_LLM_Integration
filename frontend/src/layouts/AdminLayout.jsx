import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { BrandLogo } from '../components/layout/BrandLogo';
import { Button } from '../components/common/Button';
import { useAuth } from '../hooks/useAuth';
import '../pages/Admin/Admin.css';

const ADMIN_SECTIONS = [
  { key: 'systems', label: 'Systems & Endpoints' },
  { key: 'skills', label: 'AI Skills' },
  { key: 'tools', label: 'Dynamic Tools' },
  { key: 'users', label: 'Users & Roles' },
  { key: 'executions', label: 'Execution Center' },
  { key: 'config', label: 'Runtime Config' },
  { key: 'audit', label: 'Audit & Logs' },
];

export function AdminLayout({ activeSection, onSelectSection, children }) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  return (
    <div className="admin-shell">
      <aside className="admin-sidebar">
        <BrandLogo title="Admin Platform" subtitle="Centralized Management" />

        <nav className="admin-nav" aria-label="Admin sections">
          {ADMIN_SECTIONS.map((sec) => (
            <button
              key={sec.key}
              type="button"
              className={`nav-btn ${activeSection === sec.key ? 'active' : ''}`}
              onClick={() => onSelectSection(sec.key)}
            >
              {sec.label}
            </button>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="admin-user-badge">
            {user ? `${user.username || user.email} (${user.role})` : 'Not signed in'}
          </div>
          <Link to="/" className="btn btn-secondary">
            AI Chat
          </Link>
          <Link to="/profile" className="btn btn-secondary">
            Profile
          </Link>
          <Button variant="secondary" onClick={handleLogout}>
            Logout
          </Button>
        </div>
      </aside>

      <main className="admin-main">{children}</main>
    </div>
  );
}
