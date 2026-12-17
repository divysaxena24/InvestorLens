
import { apiRequest } from "@/lib/api"

export interface Document {
  id: string
  user_id: string
  filename: string
  mime_type: string
  file_size_bytes: number
  company_name: string | null
  report_period: string | null
  status: string
  created_at: string
  updated_at: string
}

export interface Conversation {
  id: string
  user_id: string
  document_id: string
  title: string
  created_at: string
  updated_at: string
}

export interface Citation {
  source_id: string
  document_id: string
  chunk_id: string
  page_start: number
  page_end: number
  printed_page: number | null
  section: string | null
  content_type: string
}

export interface Message {
  id: string
  conversation_id: string
  role: "user" | "assistant"
  content: string
  citations: Citation[] | null
  created_at: string
}

export async function getDocuments(getToken: () => Promise<string | null>) {
  return apiRequest<Document[]>("/documents", { getToken })
}

export async function getConversations(getToken: () => Promise<string | null>) {
  return apiRequest<Conversation[]>("/chat/conversations", { getToken })
}

export async function createConversation(
  getToken: () => Promise<string | null>,
  documentId: string,
  title = "New conversation"
) {
  return apiRequest<Conversation>("/chat/conversations", {
    getToken,
    method: "POST",
    body: JSON.stringify({
      document_id: documentId,
      title,
    }),
  })
}

export async function getMessages(
  getToken: () => Promise<string | null>,
  conversationId: string
) {
  return apiRequest<Message[]>(
    `/chat/conversations/${encodeURIComponent(conversationId)}/messages`,
    { getToken }
  )
}

export async function sendMessage(
  getToken: () => Promise<string | null>,
  conversationId: string,
  content: string
) {
  return apiRequest<Message>(
    `/chat/conversations/${encodeURIComponent(conversationId)}/messages`,
    {
      getToken,
      method: "POST",
      body: JSON.stringify({
        role: "user",
        content,
      }),
    }
  )
}

export async function uploadDocument(
  getToken: () => Promise<string | null>,
  file: File
) {
  const formData = new FormData()
  formData.append("file", file)

  return apiRequest<Document>("/documents/upload", {
    getToken,
    method: "POST",
    body: formData,
  })
}