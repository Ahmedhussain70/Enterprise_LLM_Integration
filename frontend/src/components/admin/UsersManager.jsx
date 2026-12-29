import React, { useCallback, useEffect, useState } from 'react';
import { adminApi } from '../../api/adminApi';
import { Alert } from '../common/Alert';
import { Button } from '../common/Button';
import { Chip } from '../common/Chip';
import { extractErrorMessage } from '../../utils/errors';

const INITIAL_FORM = {
  name: '',
  email: '',
  password: '',
  role: 'user',
};

export function UsersManager() {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(INITIAL_FORM);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  const loadUsers = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await adminApi.listUsers();
      setUsers(data.items || []);
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to load users.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadUsers();
  }, [loadUsers]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');
    try {
      await adminApi.createUser(form);
      setForm(INITIAL_FORM);
      setShowForm(false);
      setSuccess('User created successfully.');
      await loadUsers();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to create user.'));
    }
  };

  const handleToggleActive = async (u) => {
    setError('');
    try {
      await adminApi.updateUser(u.id, { is_active: !u.is_active });
      await loadUsers();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to update user status.'));
    }
  };

  const handleToggleRole = async (u) => {
    setError('');
    try {
      await adminApi.updateUser(u.id, { role: u.role === 'admin' ? 'user' : 'admin' });
      await loadUsers();
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to update user role.'));
    }
  };

  return (
    <section className="admin-section">
      <div className="section-header">
        <h2>Users &amp; Roles Management</h2>
        <Button variant="primary" onClick={() => setShowForm((v) => !v)}>
          {showForm ? 'Cancel' : '+ Create User'}
        </Button>
      </div>

      <Alert type="error">{error}</Alert>
      <Alert type="success">{success}</Alert>

      {showForm && (
        <form className="panel form-grid" onSubmit={handleSubmit}>
          <input
            placeholder="Full Name"
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            required
          />
          <input
            type="email"
            placeholder="user@company.com"
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
            required
          />
          <input
            type="password"
            placeholder="Password (min 6 chars)"
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
            required
          />
          <select
            value={form.role}
            onChange={(e) => setForm({ ...form, role: e.target.value })}
          >
            <option value="user">user</option>
            <option value="admin">admin</option>
          </select>
          <div className="form-actions">
            <Button type="submit" variant="primary">
              Create User
            </Button>
          </div>
        </form>
      )}

      {loading ? (
        <div className="empty-state">Loading users...</div>
      ) : users.length === 0 ? (
        <div className="empty-state">No users found.</div>
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Name</th>
                <th>Email</th>
                <th>Role</th>
                <th>Status</th>
                <th>Last Login</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td>{u.id}</td>
                  <td>{u.name}</td>
                  <td>
                    <code>{u.email}</code>
                  </td>
                  <td>
                    <strong>{u.role}</strong>
                  </td>
                  <td>
                    <Chip variant={u.is_active ? 'ok' : 'danger'}>
                      {u.is_active ? 'Active' : 'Inactive'}
                    </Chip>
                  </td>
                  <td>{u.last_login_at || '-'}</td>
                  <td>
                    <div className="row-actions">
                      <Button variant="outline" size="sm" onClick={() => handleToggleActive(u)}>
                        {u.is_active ? 'Deactivate' : 'Activate'}
                      </Button>
                      <Button variant="outline" size="sm" onClick={() => handleToggleRole(u)}>
                        Make {u.role === 'admin' ? 'user' : 'admin'}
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
