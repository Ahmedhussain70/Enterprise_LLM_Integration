import React, { useState } from 'react';
import { Button } from '../common/Button';
import { Alert } from '../common/Alert';
import { useAuth } from '../../hooks/useAuth';
import { extractErrorMessage } from '../../utils/errors';

export function AuthGate({ message }) {
  const { loginWithToken } = useAuth();
  const [token, setToken] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    const trimmed = token.trim();
    if (!trimmed) return;
    setError('');
    setSubmitting(true);
    try {
      await loginWithToken(trimmed);
      setToken('');
    } catch (err) {
      setError(extractErrorMessage(err, 'Invalid bearer token.'));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="panel">
      <h2>Administrator Authentication Required</h2>
      <p className="muted">
        {message || 'Provide a valid Admin Bearer token to access the management console.'}
      </p>
      <Alert type="error">{error}</Alert>
      <form className="inline-form" onSubmit={handleSubmit}>
        <input
          type="password"
          placeholder="Paste Admin Bearer JWT..."
          value={token}
          onChange={(e) => setToken(e.target.value)}
          required
        />
        <Button type="submit" variant="primary" disabled={submitting}>
          {submitting ? 'Authenticating...' : 'Authenticate'}
        </Button>
      </form>
    </div>
  );
}
