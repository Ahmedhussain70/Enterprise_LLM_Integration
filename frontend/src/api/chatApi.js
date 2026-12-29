import axiosInstance from './axiosInstance';

export const chatApi = {
  async ask({ question, conversationId }) {
    const payload = { question };
    if (conversationId) {
      payload.conversation_id = conversationId;
    }
    const { data } = await axiosInstance.post('/ask', payload);
    return data;
  },

  async invalidateCache() {
    const { data } = await axiosInstance.post('/cache/invalidate');
    return data;
  },

  async checkPythonHealth() {
    const { data } = await axiosInstance.get('/health');
    return data;
  },

  async checkDataHealth() {
    const { data } = await axiosInstance.get('/api/data/health');
    return data;
  },
};
