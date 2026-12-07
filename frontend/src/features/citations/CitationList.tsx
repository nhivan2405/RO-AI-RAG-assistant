import type { Citation } from '../conversations/model';
import styles from './CitationList.module.css';

export function CitationList({ citations }: { citations: Citation[] }) {
  if (!citations.length) return null;
  return (
    <section className={styles.citations} aria-label="Nguồn trích dẫn">
      <h3>Nguồn tham khảo</h3>
      <ol>
        {citations.map(citation => (
          <li
            key={`${citation.citation_id}-${citation.chunk_id ?? citation.document_id}`}
          >
            <strong>
              [{citation.citation_id}] {citation.filename}
            </strong>
            <span>
              {citation.page != null ? `Trang ${citation.page}` : ''}
              {citation.page != null && citation.section ? ' · ' : ''}
              {citation.section ? `Mục ${citation.section}` : ''}
            </span>
            <blockquote>{citation.excerpt}</blockquote>
          </li>
        ))}
      </ol>
    </section>
  );
}
