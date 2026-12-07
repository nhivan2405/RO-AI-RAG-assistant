import type { FormEvent, KeyboardEvent, ReactNode } from 'react';
import styles from './ChatComposer.module.css';

interface ChatComposerProps {
  onSend: (question: string) => Promise<boolean>;
  sending: boolean;
  draft: string;
  setDraft: (value: string) => void;
  children?: ReactNode;
  footer?: ReactNode;
  onUpload?: (file: File) => void;
  uploadBusy?: boolean;
}

export function ChatComposer({
  onSend,
  sending,
  draft,
  setDraft,
  children,
  footer,
  onUpload,
  uploadBusy = false,
}: ChatComposerProps) {
  async function submit(event?: FormEvent<HTMLFormElement>) {
    event?.preventDefault();
    if (sending || !draft.trim()) return;
    if (await onSend(draft)) setDraft('');
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      void submit();
    }
  }

  return (
    <form
      className={styles.composer}
      onSubmit={event => void submit(event)}
    >
      <label htmlFor="question">Đặt câu hỏi cho Rô AI</label>
      <textarea
        id="question"
        value={draft}
        onChange={event => setDraft(event.target.value)}
        onKeyDown={onKeyDown}
        placeholder="Hỏi Trợ lý ảo Rô..."
        maxLength={4000}
        rows={2}
      />
      <div className={styles.controls}>
        {children}
        <label className={styles.upload}>
          {uploadBusy ? 'Đang tải...' : 'Tải tài liệu'}
          <input
            type="file"
            accept=".pdf,.docx,.txt,.md"
            disabled={uploadBusy}
            onChange={event => {
              const file = event.target.files?.[0];
              if (file) onUpload?.(file);
              event.target.value = '';
            }}
          />
        </label>
        <button type="submit" disabled={sending || !draft.trim()}>
          {sending ? 'Đang trả lời...' : 'Gửi'}
        </button>
      </div>
      {footer}
      <p>Enter để gửi · Shift+Enter để xuống dòng</p>
    </form>
  );
}
