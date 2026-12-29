import React, { useCallback, useEffect, useState } from 'react';
import { adminApi } from '../../api/adminApi';
import { Alert } from '../common/Alert';
import { Button } from '../common/Button';
import { extractErrorMessage } from '../../utils/errors';

export function RuntimeConfigManager() {
  const [form, setForm] = useState({
    ai_provider: 'gemini',
    gemini_model: '',
    claude_model: '',
    vector_top_k: 5,
    cache_ttl_seconds: 120,
    answer_cache_ttl_seconds: 120,
  });
  const [secretsStatus, setSecretsStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const loadConfig = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const cfg = await adminApi.getConfig();
      setForm({
        ai_provider: cfg.ai_provider || 'gemini',
        gemini_model: cfg.gemini_model || '',
        claude_model: cfg.claude_model || '',
        vector_top_k: cfg.vector_top_k ?? 5,
        cache_ttl_seconds: cfg.cache_ttl_seconds ?? 120,
        answer_cache_ttl_seconds: cfg.answer_cache_ttl_seconds ?? 120,
      });
      setSecretsStatus(cfg.secrets_status || null);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load runtime config.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadConfig();
  }, [loadConfig]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSaving(true);
    setError('');
    setSuccess('');
    try {
      await adminApi.updateConfig({
        ai_provider: form.ai_provider,
        gemini_model: form.gemini_model,
        claude_model: form.claude_model,
        vector_top_k: Number(form.vector_top_k),
        cache_ttl_seconds: Number(form.cache_ttl_seconds),
        answer_cache_ttl_seconds: Number(form.answer_cache_ttl_seconds),
      });
      setSuccess('Runtime configuration updated.');
      await loadConfig();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to update configuration.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="admin-section">
      <div className="section-header">
        <h2>AI Runtime Configuration (Non-Secret)</h2>
      </div>
      <Alert type="error">{error}</Alert>
      <Alert type="success">{success}</Alert>

      {loading ? (
        <div className="empty-state">Loading configuration...</div>
      ) : (
        <>
          <form className="panel form-grid" onSubmit={handleSubmit}>
            <label className="form-field">
              AI Provider
              <select
                value={form.ai_provider}
                onChange={(e) => setForm({ ...form, ai_provider: e.target.value })}
              >
                <option value="gemini">gemini</option>
                <option value="claude">claude</option>
              </select>
            </label>
            <label className="form-field">
              Gemini Model
              <input
                value={form.gemini_model}
                onChange={(e) => setForm({ ...form, gemini_model: e.target.value })}
              />
            </label>
            <label className="form-field">
              Claude Model
              <input
                value={form.claude_model}
                onChange={(e) => setForm({ ...form, claude_model: e.target.value })}
              />
            </label>
            <label className="form-field">
              Vector Top-K
              <input
                type="number"
                min={1}
                max={50}
                value={form.vector_top_k}
                onChange={(e) => setForm({ ...form, vector_top_k: e.target.value })}
              />
            </label>
            <label className="form-field">
              Cache TTL (s)
              <input
                type="number"
                min={0}
                value={form.cache_ttl_seconds}
                onChange={(e) => setForm({ ...form, cache_ttl_seconds: e.target.value })}
              />
            </label>
            <label className="form-field">
              Answer Cache TTL (s)
              <input
                type="number"
                min={0}
                value={form.answer_cache_ttl_seconds}
                onChange={(e) => setForm({ ...form, answer_cache_ttl_seconds: e.target.value })}
              />
            </label>
            <div className="form-actions">
              <Button type="submit" variant="primary" disabled={saving}>
                {saving ? 'Saving...' : 'Save Non-Secret Config'}
              </Button>
            </div>
          </form>

          {secretsStatus && (
            <div className="panel">
              <h4>Static Environment Secrets Status (Read-Only)</h4>
              <p className="muted">
                Secrets remain strictly in <code>.env</code> and are never editable or exposed here.
              </p>
              <div className="code-box">{JSON.stringify(secretsStatus, null, 2)}</div>
            </div>
          )}
        </>
      )}
    </section>
  );
}
