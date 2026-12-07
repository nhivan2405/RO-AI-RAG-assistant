import { apiClient } from '../../shared/api/client';
import type { ChatInput, ChatResponse, Conversation, ConversationHistory } from './model';

export const conversationService = {
  create: (token: string, title: string) =>
    apiClient.request<Conversation>(
      '/api/conversations',
      { method: 'POST', body: JSON.stringify({ title }) },
      token,
    ),
  list: (token: string) => apiClient.request<Conversation[]>('/api/conversations', {}, token),
  history: (token: string, id: string) =>
    apiClient.request<ConversationHistory>(
      `/api/conversations/${encodeURIComponent(id)}`,
      {},
      token,
    ),
  rename: (token: string, id: string, title: string) =>
    apiClient.request<Conversation>(
      `/api/conversations/${encodeURIComponent(id)}`,
      { method: 'PATCH', body: JSON.stringify({ title }) },
      token,
    ),
  send: (token: string, input: ChatInput, signal?: AbortSignal) =>
    apiClient.request<ChatResponse>(
      '/api/conversations/chat',
      {
        method: 'POST',
        body: JSON.stringify(input),
        ...(signal ? { signal } : {}),
      },
      token,
    ),
  delete: (token: string, id: string) =>
    apiClient.request<void>(
      `/api/conversations/${encodeURIComponent(id)}`,
      { method: 'DELETE' },
      token,
    ),
};
