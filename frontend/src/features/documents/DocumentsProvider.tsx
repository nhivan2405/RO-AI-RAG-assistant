import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react';
import { useAuth } from '../auth/AuthProvider';
import type { DocumentRecord } from './model';
import { validateUpload } from './model';
import { documentService } from './service';

interface DocumentsContextValue {
  documents: DocumentRecord[];
  selectedIds: string[];
  loading: boolean;
  busy: boolean;
  error: string;
  notice: string;
  clearNotice: () => void;
  refresh: () => Promise<void>;
  upload: (file: File) => Promise<void>;
  retryIndex: (id: string) => Promise<void>;
  remove: (id: string) => Promise<void>;
  toggleSelected: (id: string) => void;
  restoreSelection: (ids: string[]) => void;
}

const DocumentsContext = createContext<DocumentsContextValue | null>(null);

function errorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : 'Không thể xử lý tài liệu. Vui lòng thử lại.';
}

export function DocumentsProvider({ children }: { children: ReactNode }) {
  const { token } = useAuth();
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const clearNotice = useCallback(() => {
    setNotice('');
    setError('');
  }, []);

  const refresh = useCallback(async () => {
    if (!token) return;
    const result = await documentService.list(token);
    setDocuments(result.documents);
    const indexed = new Set(
      result.documents
        .filter(item => item.status === 'indexed')
        .map(item => item.id),
    );
    setSelectedIds(current => current.filter(id => indexed.has(id)));
    setLoading(false);
  }, [token]);

  useEffect(() => {
    void refresh().catch(cause => {
      setError(errorMessage(cause));
      setLoading(false);
    });
  }, [refresh]);

  async function upload(file: File) {
    if (!token || busy) return;
    const invalid = validateUpload(file, documents.length);
    if (invalid) {
      setError(invalid);
      return;
    }
    setBusy(true);
    setError('');
    setNotice('Đang tải và lập chỉ mục tài liệu...');
    try {
      const result = await documentService.upload(token, file);
      await refresh();
      if (result.document.status !== 'indexed') {
        await documentService.index(token, result.document.id);
        await refresh();
      }
      setNotice(
        result.reused
          ? 'Tài liệu trùng nội dung đã được sử dụng lại.'
          : 'Tài liệu đã được lập chỉ mục.',
      );
    } catch (cause) {
      setError(errorMessage(cause));
      setNotice('');
      await refresh().catch(() => undefined);
    } finally {
      setBusy(false);
    }
  }

  async function retryIndex(id: string) {
    if (!token || busy) return;
    setBusy(true);
    setError('');
    setNotice('Đang lập chỉ mục...');
    try {
      await documentService.index(token, id);
      await refresh();
      setNotice('Đã lập chỉ mục tài liệu.');
    } catch (cause) {
      setError(errorMessage(cause));
      setNotice('');
      await refresh().catch(() => undefined);
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    if (!token || busy) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await documentService.delete(token, id);
      setSelectedIds(current => current.filter(item => item !== id));
      // Loại tài liệu đã xóa khỏi các lựa chọn hội thoại được lưu trong phiên.
      for (const key of Object.keys(sessionStorage)) {
        if (!key.startsWith('ro-ai-conversation-documents:')) continue;
        try {
          const ids = JSON.parse(sessionStorage.getItem(key) ?? '[]') as string[];
          if (Array.isArray(ids) && ids.includes(id)) {
            sessionStorage.setItem(
              key,
              JSON.stringify(ids.filter(item => item !== id)),
            );
          }
        } catch { sessionStorage.removeItem(key); }
      }
      await refresh();
      setNotice('Đã xóa tài liệu khỏi thư viện.');
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setBusy(false);
    }
  }

  function toggleSelected(id: string) {
    if (!documents.some(item => item.id === id && item.status === 'indexed')) return;
    setSelectedIds(current => {
      if (current.includes(id)) {
        return current.filter(item => item !== id);
      }
      return current.length < 20 ? [...current, id] : current;
    });
  }

  const restoreSelection = useCallback((ids: string[]) => {
    const indexed = new Set(
      documents
        .filter(item => item.status === 'indexed')
        .map(item => item.id),
    );
    setSelectedIds([...new Set(ids)].filter(id => indexed.has(id)).slice(0, 20));
  }, [documents]);

  return (
    <DocumentsContext.Provider
      value={{
        documents,
        selectedIds,
        loading,
        busy,
        error,
        notice,
        clearNotice,
        refresh,
        upload,
        retryIndex,
        remove,
        toggleSelected,
        restoreSelection,
      }}
    >
      {children}
    </DocumentsContext.Provider>
  );
}

export function useDocuments() {
  const context = useContext(DocumentsContext);
  if (!context) throw new Error('DocumentsProvider is required');
  return context;
}
