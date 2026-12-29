import axiosInstance from './axiosInstance';

export const systemsApi = {
  async listSystems() {
    const { data } = await axiosInstance.get('/api/v1/admin/systems');
    return data;
  },

  async getSystemDetails(systemId) {
    const { data } = await axiosInstance.get(`/api/v1/admin/systems/${systemId}`);
    return data;
  },

  async createSystem(payload) {
    const { data } = await axiosInstance.post('/api/v1/admin/systems', payload);
    return data;
  },

  async updateSystem(systemId, payload) {
    const { data } = await axiosInstance.patch(`/api/v1/admin/systems/${systemId}`, payload);
    return data;
  },

  async getSystemDependencies(systemId) {
    const { data } = await axiosInstance.get(`/api/v1/admin/systems/${systemId}/dependencies`);
    return data;
  },

  async deleteSystem(systemId, confirmCascade = true) {
    const { data } = await axiosInstance.delete(
      `/api/v1/admin/systems/${systemId}?confirm_cascade=${confirmCascade}`
    );
    return data;
  },

  async listSystemEndpoints(systemId) {
    const { data } = await axiosInstance.get(`/api/v1/admin/systems/${systemId}/endpoints`);
    return data;
  },

  async createEndpoint(systemId, payload) {
    const { data } = await axiosInstance.post(
      `/api/v1/admin/systems/${systemId}/endpoints`,
      payload
    );
    return data;
  },

  async updateEndpoint(endpointId, payload) {
    const { data } = await axiosInstance.patch(`/api/v1/admin/endpoints/${endpointId}`, payload);
    return data;
  },

  async getEndpointDependencies(endpointId) {
    const { data } = await axiosInstance.get(`/api/v1/admin/endpoints/${endpointId}/dependencies`);
    return data;
  },

  async deleteEndpoint(endpointId, confirmCascade = true) {
    const { data } = await axiosInstance.delete(
      `/api/v1/admin/endpoints/${endpointId}?confirm_cascade=${confirmCascade}`
    );
    return data;
  },

  async executeEndpoint(endpointId, params = {}, body = undefined) {
    const payload = { endpoint_id: endpointId, params };
    if (body !== undefined) {
      payload.body = body;
    }
    const { data } = await axiosInstance.post('/api/v1/admin/executor/execute', payload);
    return data;
  },
};
