
import { useEffect, useRef } from 'react';
import type { Message } from '../conversations/model';
import { CitationList } from '../citations/CitationList';
import { MarkdownContent } from './MarkdownContent';
import { RetrievalSummary } from './RetrievalSummary';
import styles from './MessageList.module.css';

const insufficientMessage =
  'Không tìm thấy đủ thông tin trong tài liệu được cung cấp.';
const extractiveFallbackPrefix = 'Trích xuất từ tài liệu';

interface MessageListProps {
  messages: Message[];
  pendingQuestion: string;
  sending: boolean;
}

export function MessageList({
  messages,
  pendingQuestion,
  sending,
}: MessageListProps) {
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({
      behavior: 'smooth',
      block: 'end',
    });
  }, [messages.length, sending]);

  return (
    <div className={styles.messages} aria-live="polite">
      {messages.map((message) => (
        <article
          key={message.id}
          className={`${styles.message} ${
            message.role === 'user' ? styles.user : styles.assistant
          }`}
        >
          <span className={styles.role}>
            {message.role === 'user' ? 'Bạn' : 'Rô AI'}
          </span>

          {message.role === 'assistant' &&
            message.content !== insufficientMessage && (
              <RetrievalSummary
                count={message.retrieved_chunk_count ?? 0}
                citations={message.citations}
              />
            )}

          <MarkdownContent content={message.content} />

          {message.content.startsWith(extractiveFallbackPrefix) && (
            <p className={styles.fallback}>
              {'Trích xuất từ nguồn khi Gemini tạm thời không khả dụng'}
            </p>
          )}

          {message.role === 'assistant' &&
            message.content !== insufficientMessage &&
            message.citations.length > 0 && (
              <details className={styles.sources}>
                <summary>
                  Xem {message.citations.length} nguồn trích dẫn
                </summary>
                <CitationList citations={message.citations} />
              </details>
            )}
        </article>
      ))}

      {sending && (
        <>
          <article className={`${styles.message} ${styles.user}`}>
            <span className={styles.role}>Bạn · đang gửi</span>
            <p>{pendingQuestion}</p>
          </article>

          <article
            className={`${styles.message} ${styles.assistant} ${styles.pending}`}
            role="status"
            aria-label="Rô AI đang tạo câu trả lời"
          >
            <span>Rô AI đang tạo câu trả lời</span>

            <span className={styles.dots} aria-hidden="true">
              <i />
              <i />
              <i />
            </span>
          </article>
        </>
      )}

      <div ref={endRef} />
    </div>
  );
}
