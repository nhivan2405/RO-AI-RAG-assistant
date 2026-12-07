import styles from './Brand.module.css';

export function Brand({ compact = false }: { compact?: boolean }) {
  return (
    <div className={`${styles.brand} ${compact ? styles.compact : ''}`}>
      <img src="/fie-hcmute-logo.png" alt="Biểu trưng FIE HCMUTE" />
      <div>
        <strong>Rô AI</strong>
        <span>Trợ lý ảo hỗ trợ học tập</span>
      </div>
    </div>
  );
}
