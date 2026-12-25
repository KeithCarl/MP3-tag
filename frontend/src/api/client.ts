import axios from 'axios';

export const BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000';

export const apiClient = axios.create({
  baseURL: `${BASE_URL}/api/v1`,
});

apiClient.interceptors.response.use(
  (r) => r,
  (err) => {
    if (!err.response) {
      return Promise.reject(
        new Error(`Cannot connect to backend at ${BASE_URL}. Is the server running?`),
      );
    }
    const msg = err.response?.data?.detail ?? err.message ?? 'Unknown error';
    return Promise.reject(new Error(String(msg)));
  }
);
