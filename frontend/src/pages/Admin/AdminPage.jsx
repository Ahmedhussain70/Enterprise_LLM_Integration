import React, { useState } from 'react';
import { AdminLayout } from '../../layouts/AdminLayout';
import { AuthGate } from '../../components/admin/AuthGate';
import { SystemsManager } from '../../components/admin/SystemsManager';
import { SkillsManager } from '../../components/admin/SkillsManager';
import { ToolsManager } from '../../components/admin/ToolsManager';
import { UsersManager } from '../../components/admin/UsersManager';
import { ExecutionsManager } from '../../components/admin/ExecutionsManager';
import { RuntimeConfigManager } from '../../components/admin/RuntimeConfigManager';
import { AuditLogsViewer } from '../../components/admin/AuditLogsViewer';
import { useAuth } from '../../hooks/useAuth';

export function AdminPage({ initialSection = 'systems' }) {
  const { user, isAdmin } = useAuth();
  const [activeSection, setActiveSection] = useState(initialSection);

  const renderSection = () => {
    switch (activeSection) {
      case 'systems':
        return <SystemsManager />;
      case 'skills':
        return <SkillsManager />;
      case 'tools':
        return <ToolsManager />;
      case 'users':
        return <UsersManager />;
      case 'executions':
        return <ExecutionsManager />;
      case 'config':
        return <RuntimeConfigManager />;
      case 'audit':
        return <AuditLogsViewer />;
      default:
        return <SystemsManager />;
    }
  };

  return (
    <AdminLayout activeSection={activeSection} onSelectSection={setActiveSection}>
      {!isAdmin ? (
        <AuthGate
          message={
            user
              ? `Access denied for role '${user.role}'. Admin role required.`
              : 'Provide a valid Admin Bearer token to access the management console.'
          }
        />
      ) : (
        renderSection()
      )}
    </AdminLayout>
  );
}
