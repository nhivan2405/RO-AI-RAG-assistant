import { useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { AccountMenu } from '../features/preferences/AccountMenu';
import { ConversationSidebar } from '../features/conversations/ConversationSidebar';
import { ConversationsProvider } from '../features/conversations/ConversationsProvider';
import { DocumentsProvider } from '../features/documents/DocumentsProvider';
import { Brand } from '../shared/ui/Brand';
import styles from './WorkspaceLayout.module.css';

const links = [
  { to: '/documents', label: 'Thư viện tài liệu' },
];

export function WorkspaceLayout() {
  return (
    <DocumentsProvider>
      <ConversationsProvider>
        <WorkspaceContent />
      </ConversationsProvider>
    </DocumentsProvider>
  );
}

function WorkspaceContent() {
  const [open, setOpen] = useState(false);
  return (
    <div className={styles.shell}>
      <a className={styles.skip} href="#main">
        Bỏ qua điều hướng
      </a>
      <aside
        className={`${styles.sidebar} ${open ? styles.open : ''}`}
        aria-label="Điều hướng chính"
      >
        <div className={styles.sidebarTop}>
          <Brand compact />
          <button
            className={styles.close}
            type="button"
            onClick={() => setOpen(false)}
          >
            Đóng menu
          </button>
        </div>
        <ConversationSidebar close={() => setOpen(false)} />
        <nav className={styles.nav}>
          {links.map(link => (
            <NavLink
              key={link.to}
              to={link.to}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                isActive
                  ? `${styles.link} ${styles.active}`
                  : styles.link
              }
            >
              {link.label}
            </NavLink>
          ))}
        </nav>
      </aside>
      {open && (
        <button
          type="button"
          className={styles.overlay}
          aria-label="Đóng điều hướng"
          onClick={() => setOpen(false)}
        />
      )}
      <div className={styles.content}>
        <header className={styles.header}>
          <button
            type="button"
            className={styles.menuButton}
            onClick={() => setOpen(true)}
            aria-expanded={open}
          >
            Menu
          </button>
          <AccountMenu />
        </header>
        <main id="main" className={styles.main}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
