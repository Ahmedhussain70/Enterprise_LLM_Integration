import React, { useCallback, useEffect, useState } from 'react';
import { adminApi } from '../../api/adminApi';
import { Alert } from '../common/Alert';
import { Button } from '../common/Button';
import { extractErrorMessage } from '../../utils/errors';

export function AuditLogsViewer() {
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadAudit = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await adminApi.listAuditLogs();
      setLogs(data.items || []);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load audit logs.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAudit();
  }, [loadAudit]);

  return (
    <section className="admin-section">
      <div className="section-header">
        <h2>Audit &amp; Execution Logs</h2>
        <Button variant="outline" onClick={loadAudit}>
          Refresh
        </Button>
      </div>
      <Alert type="error">{error}</Alert>

      {loading ? (
        <div className="empty-state">Loading audit logs...</div>
      ) : logs.length === 0 ? (
        <div className="empty-state">No audit logs recorded yet.</div>
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Actor</th>
                <th>Action</th>
                <th>Resource</th>
                <th>ID</th>
              </tr>
            </thead>
            <tbody>
              {logs.map((log, idx) => (
                <tr key={log.id ?? idx}>
                  <td>{log.created_at}</td>
                  <td>
                    {log.actor_id} ({log.actor_role})
                  </td>
                  <td>
                    <code>{log.action}</code>
                  </td>
                  <td>{log.resource_type}</td>
                  <td>{log.resource_id}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
