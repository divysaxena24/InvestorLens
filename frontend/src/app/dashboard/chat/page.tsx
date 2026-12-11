
"use client"

import { useCallback, useEffect, useRef, useState } from "react"
import { useAuth } from "@clerk/nextjs"
import {
  Bot,
  FileText,
  MessageSquare,
  Plus,
  Send,
  Loader2,
  AlertCircle,
  User,
  Sparkles,
  RefreshCw,
} from "lucide-react"

import {
  getDocuments,
  getConversations,
  createConversation,
  getMessages,
  sendMessage,
  type Document,
  type Conversation,
  type Message,
} from "@/lib/chat-api"

export default function ChatPage() {
  const { getToken, isLoaded, isSignedIn } = useAuth()

  const [documents, setDocuments] = useState<Document[]>([])
  const [conversations, setConversations] = useState<Conversation[]>([])
  const [messages, setMessages] = useState<Message[]>([])

  const [selectedDocumentId, setSelectedDocumentId] = useState("")
  const [activeConversationId, setActiveConversationId] = useState("")

  const [question, setQuestion] = useState("")
  const [loading, setLoading] = useState(true)
  const [sending, setSending] = useState(false)
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState("")

  const messagesEndRef = useRef<HTMLDivElement>(null)

  const processedDocuments = documents.filter(
    (document) => document.status === "processed"
  )

  const loadWorkspace = useCallback(async () => {
    try {
      setLoading(true)
      setError("")

      const [documentData, conversationData] = await Promise.all([
        getDocuments(getToken),
        getConversations(getToken),
      ])

      setDocuments(documentData)
      setConversations(conversationData)

      const firstProcessed = documentData.find(
        (document) => document.status === "processed"
      )

      if (firstProcessed) {
        setSelectedDocumentId((current) => current || firstProcessed.id)
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load chat workspace."
      )
    } finally {
      setLoading(false)
    }
  }, [getToken])

  useEffect(() => {
    if (isLoaded && isSignedIn) {
      void loadWorkspace()
    }
  }, [isLoaded, isSignedIn, loadWorkspace])

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages])

  const selectConversation = async (conversation: Conversation) => {
    try {
      setError("")
      setActiveConversationId(conversation.id)
      setSelectedDocumentId(conversation.document_id)
      setMessages([])

      const history = await getMessages(getToken, conversation.id)
      setMessages(history)
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load conversation."
      )
    }
  }

  const startConversation = async () => {
    if (!selectedDocumentId) {
      setError("Select a processed document first.")
      return
    }

    try {
      setCreating(true)
      setError("")

      const conversation = await createConversation(
        getToken,
        selectedDocumentId
      )

      setConversations((current) => [conversation, ...current])
      setActiveConversationId(conversation.id)
      setMessages([])
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to create conversation."
      )
    } finally {
      setCreating(false)
    }
  }

  const handleSend = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()

    const content = question.trim()

    if (!content || sending) return

    if (!activeConversationId) {
      setError("Start a new conversation before sending a question.")
      return
    }

    if (content.length > 20000) {
      setError("Question cannot exceed 20,000 characters.")
      return
    }

    const temporaryUserMessage: Message = {
      id: `temp-${Date.now()}`,
      conversation_id: activeConversationId,
      role: "user",
      content,
      citations: null,
      created_at: new Date().toISOString(),
    }

    setMessages((current) => [...current, temporaryUserMessage])
    setQuestion("")
    setSending(true)
    setError("")

    try {
      const answer = await sendMessage(
        getToken,
        activeConversationId,
        content
      )

      setMessages((current) => [...current, answer])

      const updatedConversations = await getConversations(getToken)
      setConversations(updatedConversations)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to generate a response."
      )

      // The backend saves the user question before generating the answer.
      // Reload history so the persisted question is not lost in the UI.
      try {
        const history = await getMessages(getToken, activeConversationId)
        setMessages(history)
      } catch {
        // Preserve the visible local question if history cannot be fetched.
      }
    } finally {
      setSending(false)
    }
  }

  if (!isLoaded || loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-muted/30">
        <Loader2 className="size-7 animate-spin text-muted-foreground" />
      </div>
    )
  }

  if (!isSignedIn) return null

