import { useEffect, useState } from 'react';
import { useLocation, useParams } from 'react-router-dom';
import { ChatComposer } from '../features/chat/ChatComposer';
import { MessageList } from '../features/chat/MessageList';
import { useChatSession } from '../features/chat/useChatSession';
import { useAuth } from '../features/auth/AuthProvider';
import { DocumentPicker } from '../features/documents/DocumentPicker';
import { useDocuments } from '../features/documents/DocumentsProvider';
import { RoPet, type PetState } from '../features/mascot/RoPet';
import styles from './ChatPage.module.css';

function SystemGuide() {
  return (
    <details className={styles.systemGuide}>
      <summary>Xem hướng dẫn sử dụng</summary>
      <p>
        Rô AI giúp bạn học từ tài liệu: hỏi đáp theo nội dung liên quan, tóm tắt
        theo thứ tự các mục, giải thích một chủ đề cụ thể, hoặc tạo câu hỏi ôn
        tập có đáp án. Đăng nhập để tải PDF có văn bản, DOCX, TXT hoặc MD (tối
        đa 100 MiB mỗi tệp), lập chỉ mục rồi chọn một hoặc nhiều tài liệu. Nội
        dung trùng trong tài khoản được dùng lại.
      </p>
      <p>
        Mỗi câu trả lời phân biệt số đoạn đã truy xuất với nguồn thực sự được
        trích dẫn. Mở danh sách nguồn để kiểm tra trích dẫn. Các cuộc trò chuyện
        được lưu; có thể tiếp tục bằng cách chọn lại nguồn đã dùng. Khi không
        chọn tài liệu, hãy hỏi về cách sử dụng Rô AI. Máy tính xử lý số học cơ
        bản và phần trăm, không tự đoán dữ kiện. PDF scan chưa hỗ trợ OCR.
      </p>
    </details>
  );
}

function getPetState({
  sending,
  error,
  generationFailed,
  loading,
  lastSuccess,
  hasMessages,
}: {
  sending: boolean;
  error: string;
  generationFailed: boolean;
  loading: boolean;
  lastSuccess: boolean;
  hasMessages: boolean;
}): PetState {
  if (sending) return 'thinking';
  if (error || generationFailed) return 'error';
  if (loading) return 'reading';
  if (lastSuccess) return 'success';
  return hasMessages ? 'idle' : 'welcome';
}

export function ChatPage() {
  const { conversationId } = useParams();
  const location = useLocation();
  const { user } = useAuth();
  const {
    selectedIds,
    loading: documentsLoading,
    upload,
    busy: uploadBusy,
    error: uploadError,
    notice: uploadNotice,
    restoreSelection,
    clearNotice,
  } = useDocuments();
  const { messages, loading, sending, error, lastSuccess, send } = useChatSession(conversationId);
  const [draft, setDraft] = useState('');
  const [pendingQuestion, setPendingQuestion] = useState('');
  const [attempted, setAttempted] = useState(false);
  const generationFailed =
    messages.at(-1)?.content ===
    'Không thể tạo câu trả lời lúc này. Vui lòng thử lại sau.';
  useEffect(() => {
    setDraft('');
    setPendingQuestion('');
    setAttempted(false);
    clearNotice();
    if (documentsLoading) return;
    if (!conversationId) {
      restoreSelection([]);
      return;
    }
    try {
      const stored = sessionStorage.getItem(`ro-ai-conversation-documents:${user?.id ?? 'session'}:${conversationId}`);
      restoreSelection(stored ? (JSON.parse(stored) as string[]) : []);
    } catch {
      restoreSelection([]);
    }
  }, [conversationId, location.key, user?.id, documentsLoading, clearNotice]);
  const petState = getPetState({
    sending,
    error,
    generationFailed,
    loading,
    lastSuccess,
    hasMessages: messages.length > 0,
  });

  async function submit(question: string) {
    setPendingQuestion(question);
    setAttempted(true);
    return send(question, selectedIds);
  }

  return (
    <div className={styles.page}>
      <div className={styles.body}>
        {!loading && !messages.length && !sending && (
          <div className={styles.welcome}>
            <div className={styles.greeting}>
              <RoPet state={petState} className={styles.pet} />
              <div>
                <p className={styles.eyebrow}>FIE · HCMUTE</p>
                <h1>Xin chào, mình là Rô.</h1>
                <p>Bạn muốn tìm hiểu điều gì hôm nay?</p>
              </div>
            </div>
            <SystemGuide />
          </div>
        )}
        {!!messages.length && (
          <div className={styles.sessionHeader}>
            <RoPet state={petState} className={styles.smallPet} />
            <span>
              {sending
                ? 'Rô AI đang tìm và trả lời...'
                : error || generationFailed
                  ? 'Có lỗi cần kiểm tra'
                  : 'Cuộc trò chuyện của bạn'}
            </span>
          </div>
        )}
        {loading && <p role="status">Đang tải hội thoại...</p>}
        {!loading && (!!messages.length || sending) && (
          <MessageList
            messages={messages}
            pendingQuestion={pendingQuestion}
            sending={sending}
          />
        )}
        {error && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}
        {attempted && !sending && !error && lastSuccess && (
          <span className={styles.srOnly} role="status">
            Đã lưu câu trả lời.
          </span>
        )}
      </div>
      <div className={styles.bottom}>
        <ChatComposer
          draft={draft}
          setDraft={setDraft}
          onSend={submit}
          sending={sending || loading || documentsLoading}
          onUpload={file => void upload(file)}
          uploadBusy={uploadBusy}
        >
          <DocumentPicker />
        </ChatComposer>
        {uploadError && (
          <p className={styles.error} role="alert">
            {uploadError}
          </p>
        )}
        {uploadNotice && <p role="status">{uploadNotice}</p>}
      </div>
    </div>
  );
}
