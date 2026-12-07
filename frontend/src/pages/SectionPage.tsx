import { Link } from 'react-router-dom';
import styles from './SectionPage.module.css';

interface SectionPageProps {
  eyebrow: string;
  title: string;
  description: string;
  detail: string;
}

export function SectionPage({
  eyebrow,
  title,
  description,
  detail,
}: SectionPageProps) {
  return (
    <section className={styles.page}>
      <p className={styles.eyebrow}>{eyebrow}</p>
      <h1>{title}</h1>
      <p>{description}</p>
      <div className={styles.panel}>
        <h2>Đang hoàn thiện</h2>
        <p>{detail}</p>
        <Link to="/">Về trang chủ</Link>
      </div>
    </section>
  );
}
