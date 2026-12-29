import axiosInstance from './axiosInstance';

export const adminApi = {
  // Skills
  async listSkills() {
    const { data } = await axiosInstance.get('/api/v1/admin/skills');
    return data;
  },
  async createSkill(payload) {
    const { data } = await axiosInstance.post('/api/v1/admin/skills', payload);
    return data;
  },
  async updateSkill(skillId, payload) {
    const { data } = await axiosInstance.patch(`/api/v1/admin/skills/${skillId}`, payload);
    return data;
  },
  async testSkill(skillId) {
    const { data } = await axiosInstance.post(`/api/v1/admin/skills/${skillId}/test`);
    return data;
  },
  async deleteSkill(skillId) {
    const { data } = await axiosInstance.delete(`/api/v1/admin/skills/${skillId}`);
    return data;
  },

  // Dynamic Tools
  async listTools() {
    const { data } = await axiosInstance.get('/api/v1/admin/tools');
    return data;
  },
  async updateTool(toolId, payload) {
    const { data } = await axiosInstance.patch(`/api/v1/admin/tools/${toolId}`, payload);
    return data;
  },
  async deleteTool(toolId) {
    const { data } = await axiosInstance.delete(`/api/v1/admin/tools/${toolId}`);
    return data;
  },

  // Users & Roles
  async listUsers() {
    const { data } = await axiosInstance.get('/api/v1/admin/users');
    return data;
  },
  async createUser(payload) {
    const { data } = await axiosInstance.post('/api/v1/admin/users', payload);
    return data;
  },
  async updateUser(userId, payload) {
    const { data } = await axiosInstance.patch(`/api/v1/admin/users/${userId}`, payload);
    return data;
  },

  // Executions
  async listExecutions() {
    const { data } = await axiosInstance.get('/api/v1/admin/executions');
    return data;
  },
  async approveExecution(jobId, decision = 'APPROVED', comment = 'Approved via dashboard') {
    const { data } = await axiosInstance.post(`/api/v1/admin/executions/${jobId}/approval`, {
      decision,
      comment,
    });
    return data;
  },
  async rollbackExecution(jobId) {
    const { data } = await axiosInstance.post(`/api/v1/admin/executions/${jobId}/rollback`);
    return data;
  },

  // Runtime Config
  async getConfig() {
    const { data } = await axiosInstance.get('/api/v1/admin/config');
    return data;
  },
  async updateConfig(payload) {
    const { data } = await axiosInstance.patch('/api/v1/admin/config', payload);
    return data;
  },

  // Audit Logs
  async listAuditLogs() {
    const { data } = await axiosInstance.get('/api/v1/admin/audit/logs');
    return data;
  },
};
