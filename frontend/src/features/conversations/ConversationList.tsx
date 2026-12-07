import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useConversations } from './ConversationsProvider';
import styles from './ConversationList.module.css';

export function ConversationList() {
  const { conversations, loading, error, remove, rename } = useConversations();
  const navigate = useNavigate();
  const [actionError, setActionError] = useState('');

  async function deleteItem(id: string, title: string) {
    if (!window.confirm(`Xóa hội thoại “${title}”?`)) return;
    try {
      await remove(id);
      navigate('/conversations');
    } catch (cause) {
      setActionError(
        cause instanceof Error ? cause.message : 'Không thể xóa hội thoại.',
      );
    }
  }

  async function renameItem(id: string, title: string) {
    const next = window.prompt('Đổi tên hội thoại', title);
    if (next === null || next === title) return;
    setActionError('');
    try {
      await rename(id, next);
    } catch (cause) {
      setActionError(
        cause instanceof Error ? cause.message : 'Không thể đổi tên hội thoại.',
      );
    }
  }

  return (
    <section className={styles.page}>
      <p className={styles.eyebrow}>HÀNH TRÌNH HỌC TẬP</p>
      <h1>Hội thoại của bạn</h1>
      {loading && <p role="status">Đang tải hội thoại...</p>}
      {error && <p role="alert">{error}</p>}
      {actionError && <p role="alert">{actionError}</p>}
      {!loading && !error && !conversations.length && (
        <p>Chưa có hội thoại. Chọn “Cuộc trò chuyện mới” để bắt đầu.</p>
      )}
      <ul>
        {conversations.map(item => (
          <li key={item.id}>
            <Link to={`/conversations/${item.id}`}>{item.title}</Link>
            <span>
              {new Date(item.updated_at).toLocaleDateString('vi-VN')}
            </span>
            <button type="button" onClick={() => void renameItem(item.id, item.title)}>
              Đổi tên
            </button>
            <button type="button" onClick={() => void deleteItem(item.id, item.title)}>
              Xóa
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
