import type { Citation } from '../conversations/model';
import styles from './RetrievalSummary.module.css';

export function RetrievalSummary({ count, citations }: { count: number; citations: Citation[] }) {
  if (!count) return null;
  return (
    <details className={styles.summary}>
      <summary>
        Đã truy xuất {count} đoạn · Trích dẫn {citations.length} nguồn
      </summary>
      <p>
        Không phải mọi đoạn truy xuất đều xuất hiện trong câu trả lời. Mở danh
        sách nguồn bên dưới để kiểm tra các đoạn thực sự được trích dẫn.
      </p>
    </details>
  );
}
