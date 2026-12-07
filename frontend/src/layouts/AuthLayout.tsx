import { Outlet } from 'react-router-dom';
import { Brand } from '../shared/ui/Brand';
import { RoPet } from '../features/mascot/RoPet';
import styles from './AuthLayout.module.css';

export function AuthLayout() {
  return (
    <main className={styles.layout}>
      <section className={styles.story}>
        <Brand />
        <div className={styles.center}>
          <div className={styles.glow}>
            <RoPet state="welcome" />
          </div>
          <p className={styles.kicker}>FIE · HCMUTE</p>
          <h2>
            Một người bạn đồng hành
            <br />
            trên hành trình học tập.
          </h2>
          <p>
            Đặt câu hỏi từ tài liệu của bạn, tìm lại nguồn tham khảo và học theo
            cách của riêng mình.
          </p>
        </div>
        <span className={styles.footer}>
          Thiết kế dành cho sinh viên, khơi mở tri thức mỗi ngày.
        </span>
      </section>
      <section className={styles.formSide}>
        <div className={styles.mobileBrand}>
          <Brand compact />
        </div>
        <Outlet />
        <p className={styles.note}>Rô AI · Trợ lý ảo hỗ trợ học tập</p>
      </section>
    </main>
  );
}
