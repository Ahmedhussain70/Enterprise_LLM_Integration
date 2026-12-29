import React, { useCallback, useEffect, useState } from 'react';
import { adminApi } from '../../api/adminApi';
import { Alert } from '../common/Alert';
import { Button } from '../common/Button';
import { Chip } from '../common/Chip';
import { extractErrorMessage } from '../../utils/errors';
import { parseEndpointParameters } from './EndpointParametersEditor';

export function ToolsManager() {
  const [tools, setTools] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadTools = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await adminApi.listTools();
      setTools(data.items || []);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load dynamic tools.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadTools();
  }, [loadTools]);

  const handleToggle = async (tl) => {
    setError('');
    try {
      await adminApi.updateTool(tl.id, { is_enabled: !tl.is_enabled });
      await loadTools();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to update tool.'));
    }
  };

  const handleDelete = async (tl) => {
    if (!window.confirm(`Delete tool '${tl.tool_name}'?`)) return;
    setError('');
    try {
      await adminApi.deleteTool(tl.id);
      await loadTools();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to delete tool.'));
    }
  };

  return (
    <section className="admin-section">
      <div className="section-header">
        <h2>Dynamic Tool Registry</h2>
      </div>
      <Alert type="error">{error}</Alert>

      {loading ? (
        <div className="empty-state">Loading tools...</div>
      ) : tools.length === 0 ? (
        <div className="empty-state">No dynamic tools registered.</div>
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Tool Name</th>
                <th>System</th>
                <th>Endpoint</th>
                <th>Parameters</th>
                <th>Roles</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {tools.map((tl) => {
                const toolParams = parseEndpointParameters(tl.input_schema);
                return (
                  <tr key={tl.id}>
                    <td>
                      <code>{tl.tool_name}</code>
                    </td>
                    <td>{tl.system_key}</td>
                    <td>
                      <code>{tl.endpoint_path || '-'}</code>
                    </td>
                    <td>
                      {toolParams.length === 0 ? (
                        <span className="muted">None</span>
                      ) : (
                        <div className="param-chips">
                          {toolParams.map((p) => (
                            <Chip key={p.name}>
                              {p.name}: {p.type}
                              {p.required ? '*' : ''}
                            </Chip>
                          ))}
                        </div>
                      )}
                    </td>
                    <td>{(tl.allowed_roles || []).join(', ')}</td>
                  <td>
                    <Chip variant={tl.is_enabled ? 'ok' : 'danger'}>
                      {tl.is_enabled ? 'Enabled' : 'Disabled'}
                    </Chip>
                  </td>
                  <td>
                    <div className="row-actions">
                      <Button variant="outline" size="sm" onClick={() => handleToggle(tl)}>
                        {tl.is_enabled ? 'Disable' : 'Enable'}
                      </Button>
                      <Button variant="danger" size="sm" onClick={() => handleDelete(tl)}>
                        Delete
                      </Button>
                    </div>
                  </td>
                </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
