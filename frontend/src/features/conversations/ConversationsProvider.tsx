import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react';
import { useAuth } from '../auth/AuthProvider';
import type { Conversation } from './model';
import { conversationService } from './service';

interface ConversationsContextValue {
  conversations: Conversation[];
  loading: boolean;
  error: string;
  refresh: () => Promise<void>;
  create: () => Promise<Conversation>;
  remove: (id: string) => Promise<void>;
  rename: (id: string, title: string) => Promise<void>;
}

const ConversationsContext = createContext<ConversationsContextValue | null>(
  null,
);

export function ConversationsProvider({ children }: { children: ReactNode }) {
  const { token, user } = useAuth();
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const refresh = useCallback(async () => {
    if (!token) return;
    const result = await conversationService.list(token);
    setConversations(result);
    setError('');
  }, [token]);

  useEffect(() => {
    void refresh()
      .catch(cause => {
        setError(
          cause instanceof Error
            ? cause.message
            : 'Không thể tải hội thoại.',
        );
      })
      .finally(() => {
        setLoading(false);
      });
  }, [refresh]);

  async function create() {
    if (!token) throw new Error('Phiên đăng nhập đã hết hạn.');
    const result = await conversationService.create(
      token,
      'Cuộc trò chuyện mới',
    );
    await refresh();
    return result;
  }

  async function remove(id: string) {
    if (!token) throw new Error('Phiên đăng nhập đã hết hạn.');
    await conversationService.delete(token, id);
    sessionStorage.removeItem(
      `ro-ai-conversation-documents:${user?.id ?? 'session'}:${id}`,
    );
    await refresh();
  }

  async function rename(id: string, title: string) {
    if (!token) throw new Error('Phiên đăng nhập đã hết hạn.');
    const cleanTitle = title.trim();
    if (!cleanTitle || cleanTitle.length > 120) {
      throw new Error('Tên hội thoại phải có từ 1 đến 120 ký tự.');
    }
    await conversationService.rename(token, id, cleanTitle);
    await refresh();
  }

  return (
    <ConversationsContext.Provider
      value={{
        conversations,
        loading,
        error,
        refresh,
        create,
        remove,
        rename,
      }}
    >
      {children}
    </ConversationsContext.Provider>
  );
}

export function useConversations() {
  const context = useContext(ConversationsContext);
  if (!context) throw new Error('ConversationsProvider is required');
  return context;
}
