import { useAuth } from '../auth/AuthProvider';
import { usePreferences } from './PreferencesProvider';
import styles from './AccountMenu.module.css';

export function AccountMenu() {
  const { user, logout } = useAuth();
  const { theme, setTheme } = usePreferences();
  return (
    <details className={styles.menu}>
      <summary aria-label="Mở menu tài khoản">Tài khoản</summary>
      <div className={styles.panel}>
        <p className={styles.email}>{user?.email}</p>
        <fieldset>
          <legend>Giao diện</legend>
          <button
            type="button"
            aria-pressed={theme === 'light'}
            onClick={() => setTheme('light')}
          >
            Sáng
          </button>
          <button
            type="button"
            aria-pressed={theme === 'dark'}
            onClick={() => setTheme('dark')}
          >
            Tối
          </button>
        </fieldset>
        <button
          className={styles.logout}
          type="button"
          onClick={() => void logout()}
        >
          Đăng xuất
        </button>
      </div>
    </details>
  );
}
