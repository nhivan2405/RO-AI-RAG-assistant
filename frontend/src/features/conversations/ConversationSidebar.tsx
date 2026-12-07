import { useState } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import { useConversations } from './ConversationsProvider';
import styles from './ConversationSidebar.module.css';

interface ConversationSidebarProps {
  close: () => void;
}

export function ConversationSidebar({ close }: ConversationSidebarProps) {
  const { conversations, loading, error, rename, remove } = useConversations();
  const navigate = useNavigate();
  const location = useLocation();
  const [actionError, setActionError] = useState('');

  function startConversation() {
    navigate('/');
    close();
  }

  async function renameItem(id: string, title: string) {
    const next = window.prompt('Đổi tên hội thoại', title);
    if (next === null || next === title) return;
    setActionError('');
    try {
      await rename(id, next);
    } catch (cause) {
      setActionError(
        cause instanceof Error
          ? cause.message
          : 'Không thể đổi tên hội thoại.',
      );
    }
  }

  async function deleteItem(id: string, title: string) {
    if (!window.confirm(`Xóa hội thoại “${title}”?`)) return;
    setActionError('');
    try {
      await remove(id);
      if (
        location.pathname === `/conversations/${id}` ||
        location.pathname === `/guide/${id}`
      ) {
        navigate('/');
      }
    } catch (cause) {
      setActionError(
        cause instanceof Error
          ? cause.message
          : 'Không thể xóa hội thoại.',
      );
    }
  }

  return (
    <>
      <button className={styles.newConversation} onClick={startConversation}>
        Cuộc trò chuyện mới
      </button>
      <section className={styles.history} aria-label="Lịch sử hội thoại">
        <h2>Gần đây</h2>
        {loading && <p>Đang tải...</p>}
        {error && <p role="alert">{error}</p>}
        {actionError && (
          <p role="alert" className={styles.error}>
            {actionError}
          </p>
        )}
        {!loading && !error && !conversations.length && (
          <p>Chưa có hội thoại.</p>
        )}
        <nav>
          {conversations.slice(0, 12).map(item => (
            <div className={styles.historyRow} key={item.id}>
              <NavLink
                to={`/conversations/${item.id}`}
                onClick={close}
                className={({ isActive }) =>
                  isActive
                    ? `${styles.item} ${styles.active}`
                    : styles.item
                }
              >
                {item.title}
              </NavLink>
              <button
                type="button"
                title="Đổi tên"
                aria-label={`Đổi tên ${item.title}`}
                onClick={() => void renameItem(item.id, item.title)}
              >
                ✎
              </button>
              <button
                type="button"
                title="Xóa"
                aria-label={`Xóa ${item.title}`}
                onClick={() => void deleteItem(item.id, item.title)}
              >
                ×
              </button>
            </div>
          ))}
        </nav>
        <NavLink
          to="/conversations"
          onClick={close}
          className={styles.all}
        >
          Xem tất cả
        </NavLink>
      </section>
    </>
  );
}
