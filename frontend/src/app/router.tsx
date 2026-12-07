import { lazy, Suspense, type ReactNode } from 'react';
import { Navigate, createBrowserRouter } from 'react-router-dom';
import { useAuth } from '../features/auth/AuthProvider';
import { AuthForm } from '../features/auth/AuthForm';
import { AuthLayout } from '../layouts/AuthLayout';
import { WorkspaceLayout } from '../layouts/WorkspaceLayout';
import { SectionPage } from '../pages/SectionPage';

const ChatPage = lazy(() => import('../pages/ChatPage').then(module => ({ default: module.ChatPage })));
const DocumentLibrary = lazy(
  () =>
    import('../features/documents/DocumentLibrary').then(module => ({
      default: module.DocumentLibrary,
    })),
);
const ConversationList = lazy(
  () =>
    import('../features/conversations/ConversationList').then(module => ({
      default: module.ConversationList,
    })),
);

function Page({ children }: { children: ReactNode }) {
  return (
    <Suspense fallback={<p role="status">Đang mở không gian học tập...</p>}>
      {children}
    </Suspense>
  );
}

function ProtectedRoute() {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <main style={{ padding: '3rem' }} role="status">
        Đang khôi phục phiên đăng nhập...
      </main>
    );
  }
  return user ? <WorkspaceLayout /> : <Navigate to="/login" replace />;
}

function GuestRoute() {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <main style={{ padding: '3rem' }} role="status">
        Đang khôi phục phiên đăng nhập...
      </main>
    );
  }
  return user ? <Navigate to="/" replace /> : <AuthLayout />;
}

export const router = createBrowserRouter([
  {
    element: <GuestRoute />,
    children: [
      { path: '/login', element: <AuthForm mode="login" /> },
      { path: '/register', element: <AuthForm mode="register" /> },
    ],
  },
  {
    element: <ProtectedRoute />,
    children: [
      {
        path: '/',
        element: (
          <Page>
            <ChatPage />
          </Page>
        ),
      },
      {
        path: '/documents',
        element: (
          <Page>
            <DocumentLibrary />
          </Page>
        ),
      },
      {
        path: '/conversations',
        element: (
          <Page>
            <ConversationList />
          </Page>
        ),
      },
      {
        path: '/conversations/:conversationId',
        element: (
          <Page>
            <ChatPage />
          </Page>
        ),
      },
      { path: '/guide', element: <Navigate to="/" replace /> },
      {
        path: '/guide/:conversationId',
        element: (
          <Page>
            <ChatPage />
          </Page>
        ),
      },
      {
        path: '*',
        element: (
          <SectionPage
            eyebrow="KHÔNG TÌM THẤY"
            title="Trang không tồn tại"
            description="Đường dẫn này chưa có trong Rô AI."
            detail="Hãy quay lại trang chủ để tiếp tục."
          />
        ),
      },
    ],
  },
]);
