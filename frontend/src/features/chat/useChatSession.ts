import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';
import { useConversations } from '../conversations/ConversationsProvider';
import type { Message } from '../conversations/model';
import { conversationService } from '../conversations/service';

export function useChatSession(
  conversationId?: string,
  newConversationPath = '/conversations/',
) {
  const { token, user } = useAuth();
  const { refresh } = useConversations();
  const navigate = useNavigate();
  const sendingRef = useRef(false);
  const requestRef = useRef<AbortController | null>(null);
  const routeRef = useRef(conversationId);
  routeRef.current = conversationId;
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(Boolean(conversationId));
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [lastSuccess, setLastSuccess] = useState(false);

  useEffect(() => {
    if (!token || !conversationId) {
      setMessages([]);
      setLoading(false);
      setError('');
      return;
    }
    let active = true;
    setMessages([]);
    setLoading(true);
    setError('');

    conversationService
      .history(token, conversationId)
      .then(result => {
        if (active) setMessages(result.messages);
      })
      .catch(cause => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : 'Không thể tải hội thoại.',
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [conversationId, token]);

  useEffect(
    () => () => {
      requestRef.current?.abort();
      requestRef.current = null;
    },
    [conversationId, token],
  );

  const send = useCallback(
    async (
      question: string,
      documentIds: string[],
      learningIntent?: 'qa' | 'summary' | 'explanation' | 'quiz',
    ): Promise<boolean> => {
      if (!token || sendingRef.current || !question.trim()) return false;

      const controller = new AbortController();
      requestRef.current = controller;
      sendingRef.current = true;
      setSending(true);
      setError('');
      setLastSuccess(false);

      try {
        const result = await conversationService.send(
          token,
          {
            question: question.trim(),
            document_ids: documentIds,
            ...(learningIntent ? { learning_intent: learningIntent } : {}),
            ...(conversationId ? { conversation_id: conversationId } : {}),
          },
          controller.signal,
        );

        sessionStorage.setItem(
          `ro-ai-conversation-documents:${user?.id ?? 'session'}:${result.conversation.id}`,
          JSON.stringify(documentIds),
        );
        // Chặn phản hồi cũ cập nhật giao diện sau khi người dùng chuyển hội thoại.
        if (routeRef.current === conversationId) {
          setMessages(current => [
            ...current,
            result.user_message,
            result.assistant_message,
          ]);
        }
        setLastSuccess(true);
        void refresh().catch(() => undefined);

        if (!conversationId && routeRef.current === conversationId) {
          navigate(`${newConversationPath}${result.conversation.id}`, {
            replace: true,
          });
        }
        return true;
      } catch (cause) {
        if (controller.signal.aborted) return false;
        setError(
          cause instanceof Error
            ? cause.message
            : 'Không thể gửi câu hỏi. Vui lòng thử lại.',
        );
        return false;
      } finally {
        if (requestRef.current === controller) requestRef.current = null;
        sendingRef.current = false;
        setSending(false);
      }
    },
    [token, user?.id, conversationId, newConversationPath, navigate, refresh],
  );

  return { messages, loading, sending, error, lastSuccess, send };
}
