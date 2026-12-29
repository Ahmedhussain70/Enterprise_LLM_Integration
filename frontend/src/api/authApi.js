import axiosInstance from './axiosInstance';

export const authApi = {
  async login(email, password) {
    const { data } = await axiosInstance.post('/api/v1/auth/login', {
      email: email.trim(),
      password,
    });
    return data;
  },

  async logout() {
    const { data } = await axiosInstance.post('/api/v1/auth/logout');
    return data;
  },

  async refresh() {
    const { data } = await axiosInstance.post('/api/v1/auth/refresh');
    return data;
  },

  async getMe() {
    const { data } = await axiosInstance.get('/api/v1/auth/me');
    return data;
  },
};
