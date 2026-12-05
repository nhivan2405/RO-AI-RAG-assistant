export interface DocumentRecord {
  id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  status: string;
  index_chunk_count: number;
  indexed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentOperation {
  document: DocumentRecord;
  reused: boolean;
}

export const MAX_FILE_SIZE = 104_857_600;
export const MAX_ACTIVE_DOCUMENTS = 1_000;
export const MAX_RETAINED_BYTES = 10_737_418_240;
const ALLOWED_EXTENSIONS = new Set(['pdf', 'docx', 'txt', 'md']);

export function validateUpload(file: File, activeCount: number): string | null {
  const extension = file.name.split('.').pop()?.toLowerCase();
  if (!extension || !ALLOWED_EXTENSIONS.has(extension)) return 'Chỉ hỗ trợ tệp PDF, DOCX, TXT hoặc MD.';
  if (file.size === 0) return 'Tệp không được để trống.';
  if (file.size > MAX_FILE_SIZE) return 'Tệp vượt quá giới hạn 100 MiB.';
  if (activeCount >= MAX_ACTIVE_DOCUMENTS) return 'Đã đạt giới hạn 1.000 tài liệu đang hoạt động.';
  return null;
}
