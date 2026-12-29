import React, { useCallback, useEffect, useState } from 'react';
import { adminApi } from '../../api/adminApi';
import { Alert } from '../common/Alert';
import { Button } from '../common/Button';
import { Chip } from '../common/Chip';
import { extractErrorMessage } from '../../utils/errors';

const INITIAL_FORM = {
  skill_key: '',
  name: '',
  description: '',
  instructions: '',
  required_tools: '',
};

export function SkillsManager() {
  const [skills, setSkills] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(INITIAL_FORM);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const loadSkills = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await adminApi.listSkills();
      setSkills(data.items || []);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load skills.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadSkills();
  }, [loadSkills]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    try {
      await adminApi.createSkill({
        skill_key: form.skill_key,
        name: form.name,
        description: form.description || '',
        instructions: form.instructions || '',
        required_tools: form.required_tools
          .split(',')
          .map((s) => s.trim())
          .filter(Boolean),
      });
      setForm(INITIAL_FORM);
      setShowForm(false);
      setSuccess('Skill created successfully.');
      await loadSkills();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to create skill.'));
    }
  };

  const handleTest = async (sk) => {
    setError('');
    setSuccess('');
    try {
      const res = await adminApi.testSkill(sk.id);
      if (res.valid) {
        setSuccess(`Skill '${sk.skill_key}' passed validation.`);
      } else {
        setError(`Issues in '${sk.skill_key}': ${(res.issues || []).join('; ')}`);
      }
    } catch (err) {
      setError(extractErrorMessage(err, 'Skill validation failed.'));
    }
  };

  const handleToggle = async (sk) => {
    setError('');
    try {
      await adminApi.updateSkill(sk.id, { is_enabled: !sk.is_enabled });
      await loadSkills();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to update skill.'));
    }
  };

  const handleDelete = async (sk) => {
    if (!window.confirm(`Delete skill '${sk.skill_key}'?`)) return;
    setError('');
    try {
      await adminApi.deleteSkill(sk.id);
      await loadSkills();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to delete skill.'));
    }
  };

  return (
    <section className="admin-section">
      <div className="section-header">
        <h2>AI Skills Management</h2>
        <Button variant="primary" onClick={() => setShowForm((v) => !v)}>
          {showForm ? 'Cancel' : '+ Create Skill'}
        </Button>
      </div>

      <Alert type="error">{error}</Alert>
      <Alert type="success">{success}</Alert>

      {showForm && (
        <form className="panel form-grid" onSubmit={handleSubmit}>
          <input
            placeholder="skill_key (e.g. financial-audit)"
            value={form.skill_key}
            onChange={(e) => setForm({ ...form, skill_key: e.target.value })}
            required
          />
          <input
            placeholder="Skill Name"
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            required
          />
          <input
            placeholder="Description"
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />
          <input
            placeholder="Required tools (comma-separated)"
            value={form.required_tools}
            onChange={(e) => setForm({ ...form, required_tools: e.target.value })}
          />
          <textarea
            className="form-full"
            rows={3}
            placeholder="Skill instructions..."
            value={form.instructions}
            onChange={(e) => setForm({ ...form, instructions: e.target.value })}
          />
          <div className="form-actions">
            <Button type="submit" variant="primary">
              Save Skill
            </Button>
          </div>
        </form>
      )}

      {loading ? (
        <div className="empty-state">Loading skills...</div>
      ) : skills.length === 0 ? (
        <div className="empty-state">No skills configured.</div>
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Key</th>
                <th>Name</th>
                <th>Status</th>
                <th>Version</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {skills.map((sk) => (
                <tr key={sk.id}>
                  <td>
                    <code>{sk.skill_key}</code>
                  </td>
                  <td>{sk.name}</td>
                  <td>
                    <Chip variant={sk.is_enabled ? 'ok' : 'danger'}>
                      {sk.is_enabled ? 'Enabled' : 'Disabled'}
                    </Chip>
                  </td>
                  <td>v{sk.version}</td>
                  <td>
                    <div className="row-actions">
                      <Button variant="outline" size="sm" onClick={() => handleTest(sk)}>
                        Test
                      </Button>
                      <Button variant="outline" size="sm" onClick={() => handleToggle(sk)}>
                        {sk.is_enabled ? 'Disable' : 'Enable'}
                      </Button>
                      <Button variant="danger" size="sm" onClick={() => handleDelete(sk)}>
                        Delete
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
