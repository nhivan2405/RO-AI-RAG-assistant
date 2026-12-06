
import { useEffect, useRef } from 'react';
import type { Message } from '../conversations/model';
import { CitationList } from '../citations/CitationList';
import { MarkdownContent } from './MarkdownContent';
import { RetrievalSummary } from './RetrievalSummary';
import styles from './MessageList.module.css';

const insufficientMessage =
  '\u004b\u0068\u00f4\u006e\u0067 \u0074\u00ec\u006d \u0074\u0068\u1ea5\u0079 \u0111\u1ee7 \u0074\u0068\u00f4\u006e\u0067 \u0074\u0069\u006e \u0074\u0072\u006f\u006e\u0067 \u0074\u00e0\u0069 \u006c\u0069\u1ec7\u0075 \u0111\u01b0\u1ee3\u0063 \u0063\u0075\u006e\u0067 \u0063\u1ea5\u0070.';

export function MessageList({
  messages,
  pendingQuestion,
  sending,
}: {
  messages: Message[];
  pendingQuestion: string;
  sending: boolean;
}) {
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

          {message.content.startsWith(
            '\u0054\u0072\u00ed\u0063\u0068 \u0078\u0075\u1ea5\u0074 \u0074\u1eeb \u0074\u00e0\u0069 \u006c\u0069\u1ec7\u0075',
          ) && (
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
