import axios from 'axios';
import { storageService } from '../services/storageService';

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || '').trim();

const unauthorizedHandlers = new Set();

export function onUnauthorized(handler) {
  unauthorizedHandlers.add(handler);
  return () => unauthorizedHandlers.delete(handler);
}

const axiosInstance = axios.create({
  baseURL: API_BASE_URL,
  withCredentials: true,
  headers: {
    'Content-Type': 'application/json',
  },
});

axiosInstance.interceptors.request.use(
  (config) => {
    const token = storageService.getToken();
    if (token) {
      config.headers = config.headers || {};
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

axiosInstance.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      const requestUrl = String(error.config?.url || '');
      const isAuthCheck = requestUrl.includes('/api/v1/auth/login');
      if (!isAuthCheck) {
        storageService.clearToken();
        unauthorizedHandlers.forEach((handler) => handler(error));
      }
    }
    return Promise.reject(error);
  }
);

export default axiosInstance;
