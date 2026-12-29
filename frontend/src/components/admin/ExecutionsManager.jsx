import React, { useCallback, useEffect, useState } from 'react';
import { adminApi } from '../../api/adminApi';
import { Alert } from '../common/Alert';
import { Button } from '../common/Button';
import { extractErrorMessage } from '../../utils/errors';

export function ExecutionsManager() {
  const [jobs, setJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [diffText, setDiffText] = useState(null);

  const loadExecutions = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await adminApi.listExecutions();
      setJobs(data.items || []);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load executions.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadExecutions();
  }, [loadExecutions]);

  const handleApprove = async (jobId) => {
    setError('');
    try {
      await adminApi.approveExecution(jobId);
      await loadExecutions();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to approve execution.'));
    }
  };

  const handleRollback = async (jobId) => {
    setError('');
    try {
      await adminApi.rollbackExecution(jobId);
      await loadExecutions();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to rollback execution.'));
    }
  };

  return (
    <section className="admin-section">
      <div className="section-header">
        <h2>Execution Center &amp; Codegen</h2>
        <Button variant="outline" onClick={loadExecutions}>
          Refresh
        </Button>
      </div>
      <Alert type="error">{error}</Alert>

      {loading ? (
        <div className="empty-state">Loading executions...</div>
      ) : jobs.length === 0 ? (
        <div className="empty-state">No execution jobs found.</div>
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Command</th>
                <th>System</th>
                <th>By</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((job) => (
                <tr key={job.id}>
                  <td>#{job.id}</td>
                  <td>
                    <code>{job.command_type}</code>
                  </td>
                  <td>{job.target_system || '-'}</td>
                  <td>{job.initiated_by}</td>
                  <td>
                    <strong>{job.status}</strong>
                  </td>
                  <td>
                    <div className="row-actions">
                      {job.git_diff && (
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => setDiffText(job.git_diff)}
                        >
                          Diff
                        </Button>
                      )}
                      {job.status === 'AWAITING_APPROVAL' && (
                        <Button
                          variant="primary"
                          size="sm"
                          onClick={() => handleApprove(job.id)}
                        >
                          Approve
                        </Button>
                      )}
                      {job.status === 'COMPLETED' && (
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => handleRollback(job.id)}
                        >
                          Rollback
                        </Button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {diffText && <div className="code-box">{diffText}</div>}
    </section>
  );
}
