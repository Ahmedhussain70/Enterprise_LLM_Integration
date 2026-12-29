import React, { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Alert } from '../../components/common/Alert';
import { Button } from '../../components/common/Button';
import { useAuth } from '../../hooks/useAuth';
import { extractErrorMessage } from '../../utils/errors';
import './Login.css';

export function LoginPage() {
  const { login, user, loading, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const redirectByRole = (role) => {
    const nextUrl = searchParams.get('next');
    if (role === 'admin') {
      navigate(nextUrl === '/' ? '/' : nextUrl || '/admin', { replace: true });
      return;
    }
    navigate(nextUrl && !nextUrl.startsWith('/admin') ? nextUrl : '/', { replace: true });
  };

  useEffect(() => {
    if (!loading && isAuthenticated && user?.role) {
      redirectByRole(user.role);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loading, isAuthenticated, user]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const loggedInUser = await login(email, password);
      redirectByRole(loggedInUser?.role || 'user');
    } catch (err) {
      setError(extractErrorMessage(err, 'Sign in failed.'));
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return <div className="loading-screen">Checking session...</div>;
  }

  return (
    <main className="login-shell">
      <section className="login-card">
        <div className="login-header">
          <div className="brand-badge">AI</div>
          <div>
            <h1>AI Platform Sign In</h1>
            <p>Authenticate with your platform account</p>
          </div>
        </div>

        <Alert type="error">{error}</Alert>

        <form className="login-form" onSubmit={handleSubmit}>
          <label className="login-field">
            Email
            <input
              type="email"
              autoComplete="email"
              placeholder="name@company.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </label>

          <label className="login-field">
            Password
            <input
              type="password"
              autoComplete="current-password"
              placeholder="••••••••"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </label>

          <Button type="submit" variant="primary" disabled={submitting}>
            {submitting ? 'Signing in...' : 'Sign In'}
          </Button>
        </form>
      </section>
    </main>
  );
}
