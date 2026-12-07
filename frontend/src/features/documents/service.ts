import { apiClient } from '../../shared/api/client';
import type { DocumentOperation, DocumentRecord } from './model';

export const documentService = {
  list: (token: string) =>
    apiClient.request<{ documents: DocumentRecord[] }>(
      '/api/documents',
      {},
      token,
    ),
  upload: (token: string, file: File) => {
    const body = new FormData();
    body.append('file', file);
    return apiClient.request<DocumentOperation>(
      '/api/documents',
      { method: 'POST', body },
      token,
    );
  },
  index: (token: string, id: string) =>
    apiClient.request<DocumentOperation>(
      `/api/documents/${encodeURIComponent(id)}/index`,
      { method: 'POST' },
      token,
    ),
  delete: (token: string, id: string) =>
    apiClient.request<void>(
      `/api/documents/${encodeURIComponent(id)}`,
      { method: 'DELETE' },
      token,
    ),
};
