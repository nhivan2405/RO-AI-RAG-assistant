import { useRef } from 'react';
import { useDocuments } from './DocumentsProvider';
import type { DocumentRecord } from './model';
import { MAX_ACTIVE_DOCUMENTS, MAX_FILE_SIZE, MAX_RETAINED_BYTES } from './model';
import styles from './DocumentLibrary.module.css';

const statusLabels: Record<string, string> = {
  stored: 'Đã tải lên',
  indexing: 'Đang lập chỉ mục',
  indexed: 'Đã sẵn sàng',
  failed: 'Lập chỉ mục lỗi',
};

interface DocumentRowProps {
  document: DocumentRecord;
}

function DocumentRow({ document }: DocumentRowProps) {
  const { selectedIds, toggleSelected, retryIndex, remove, busy } = useDocuments();
  const indexed = document.status === 'indexed';

  function confirmDelete() {
    const confirmed = window.confirm(
      `Xóa “${document.filename}” khỏi thư viện? Tệp gốc vẫn được giữ theo chính sách lưu trữ.`,
    );
    if (confirmed) void remove(document.id);
  }

  return (
    <li className={styles.row}>
      <label className={styles.selection}>
        <input
          type="checkbox"
          checked={selectedIds.includes(document.id)}
          disabled={!indexed || busy}
          onChange={() => toggleSelected(document.id)}
          aria-label={`Chọn ${document.filename}`}
        />
        <span>
          <strong>{document.filename}</strong>
          <small>
            {(document.size_bytes / 1_048_576).toFixed(2)} MiB ·{' '}
            {statusLabels[document.status] ?? document.status} ·{' '}
            {document.index_chunk_count} đoạn
          </small>
        </span>
      </label>
      <div className={styles.rowActions}>
        {!indexed && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void retryIndex(document.id)}
          >
            Lập chỉ mục lại
          </button>
        )}
        <button type="button" disabled={busy} onClick={confirmDelete}>
          Xóa
        </button>
      </div>
    </li>
  );
}

export function DocumentLibrary() {
  const { documents, loading, busy, error, notice, upload } = useDocuments();
  const inputRef = useRef<HTMLInputElement>(null);
  return (
    <section className={styles.page}>
      <p className={styles.eyebrow}>THƯ VIỆN CÁ NHÂN</p>
      <h1>Tài liệu của bạn</h1>
      <p>
        Chọn tài liệu đã sẵn sàng để hỏi đáp. Tài liệu trùng nội dung trong cùng
        tài khoản được dùng lại.
      </p>
      <div className={styles.upload}>
        <label htmlFor="document-file">
          Tải tài liệu PDF, DOCX, TXT hoặc MD
        </label>
        <input
          ref={inputRef}
          id="document-file"
          type="file"
          accept=".pdf,.docx,.txt,.md"
          disabled={busy}
          onChange={event => {
            const file = event.target.files?.[0];
            if (file) {
              void upload(file).finally(() => {
                if (inputRef.current) inputRef.current.value = '';
              });
            }
          }}
        />
        <small>
          Tối đa {MAX_FILE_SIZE / 1_048_576} MiB/tệp ·{' '}
          {MAX_ACTIVE_DOCUMENTS.toLocaleString('vi-VN')} tài liệu hoạt động ·{' '}
          {MAX_RETAINED_BYTES / 1_073_741_824} GiB tệp gốc giữ lại. Giới hạn
          lưu trữ do máy chủ kiểm tra.
        </small>
      </div>
      {busy && <p role="status">Đang xử lý tài liệu, vui lòng chờ...</p>}
      {error && (
        <p role="alert" className={styles.error}>
          {error}
        </p>
      )}
      {notice && (
        <p role="status" className={styles.notice}>
          {notice}
        </p>
      )}
      <h2>Danh sách tài liệu</h2>
      {loading && <p role="status">Đang tải thư viện...</p>}
      {!loading && !error &&
        (documents.length ? (
          <ul className={styles.list}>
            {documents.map(item => (
              <DocumentRow key={item.id} document={item} />
            ))}
          </ul>
        ) : (
          <p>Chưa có tài liệu nào trong thư viện.</p>
        ))}
    </section>
  );
}
