import { Link } from 'react-router-dom';
import { useDocuments } from './DocumentsProvider';
import styles from './DocumentPicker.module.css';

export function DocumentPicker() {
  const { documents, selectedIds, loading, toggleSelected } = useDocuments();
  const indexed = documents.filter(item => item.status === 'indexed');
  return (
    <div className={styles.picker}>
      <details>
        <summary>
          Nguồn:{' '}
          {selectedIds.length
            ? `${selectedIds.length} tài liệu`
            : 'Hướng dẫn Rô AI'}
        </summary>
        <div className={styles.options}>
          {loading ? (
            <p>Đang tải tài liệu...</p>
          ) : indexed.length ? (
            indexed.map(item => (
              <label key={item.id}>
                <input
                  type="checkbox"
                  checked={selectedIds.includes(item.id)}
                  disabled={
                    selectedIds.length >= 20 && !selectedIds.includes(item.id)
                  }
                  onChange={() => toggleSelected(item.id)}
                />
                {item.filename}
              </label>
            ))
          ) : (
            <p>Chưa có tài liệu đã lập chỉ mục.</p>
          )}
          <Link to="/documents">Quản lý tài liệu</Link>
        </div>
      </details>
    </div>
  );
}
