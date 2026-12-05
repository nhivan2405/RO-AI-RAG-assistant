export interface Citation {
  citation_id: number;
  document_id: string;
  filename: string;
  excerpt: string;
  page: number | null;
  section: string | null;
  chunk_id: string | null;
}

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  citations: Citation[];
  retrieved_chunk_count?: number;
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface ConversationHistory {
  conversation: Conversation;
  messages: Message[];
}

export interface ChatResponse {
  conversation: Conversation;
  user_message: Message;
  assistant_message: Message;
}

export interface ChatInput {
  question: string;
  document_ids: string[];
  conversation_id?: string;
  learning_intent?: 'qa' | 'summary' | 'explanation' | 'quiz';
}
