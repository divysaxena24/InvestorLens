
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
    void Promise.resolve().then(() => loadWorkspace())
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

  return (
    <div className="flex min-h-screen flex-col bg-muted/30 text-foreground">
      <header className="flex flex-col gap-4 border-b border-border/70 bg-card px-5 py-5 sm:flex-row sm:items-center sm:justify-between sm:px-8">
        <div>
          <div className="flex items-center gap-2">
            <Sparkles className="size-4" />
            <h1 className="text-xl font-semibold tracking-tight">
              AI Financial Analyst
            </h1>
          </div>
          <p className="mt-1 text-sm text-muted-foreground">
            Ask questions grounded in your uploaded financial reports.
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadWorkspace()}
          className="inline-flex items-center gap-2 self-start rounded-md border border-border px-3 py-2 text-xs font-medium hover:bg-muted"
        >
          <RefreshCw className="size-3.5" />
          Refresh
        </button>
      </header>

      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        <aside className="flex w-full flex-col border-b border-border/70 bg-card md:w-80 md:border-r md:border-b-0">
          <div className="space-y-3 border-b border-border/70 p-4">
            <div className="flex items-center justify-between">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                Document
              </h2>
              <FileText className="size-4 text-muted-foreground" />
            </div>

            <select
              value={selectedDocumentId}
              onChange={(event) => {
                setSelectedDocumentId(event.target.value)
                setActiveConversationId("")
                setMessages([])
              }}
              className="w-full rounded-md border border-border bg-background px-3 py-2.5 text-sm outline-none focus:ring-2 focus:ring-ring"
            >
              <option value="">Select processed report</option>
              {processedDocuments.map((document) => (
                <option key={document.id} value={document.id}>
                  {document.filename}
                  {document.report_period
                    ? ` (${document.report_period})`
                    : ""}
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={() => void startConversation()}
              disabled={!selectedDocumentId || creating}
              className="flex w-full items-center justify-center gap-2 rounded-md bg-foreground px-3 py-2.5 text-xs font-semibold text-background transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {creating ? (
                <Loader2 className="size-4 animate-spin" />
              ) : (
                <Plus className="size-4" />
              )}
              New conversation
            </button>
          </div>

          <div className="flex items-center justify-between px-4 pb-2 pt-4">
            <h2 className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Recent conversations
            </h2>
            <span className="text-xs text-muted-foreground">
              {conversations.length}
            </span>
          </div>

          <div className="max-h-52 flex-1 space-y-1 overflow-y-auto p-2 md:max-h-none">
            {conversations.length === 0 ? (
              <p className="px-3 py-5 text-center text-xs text-muted-foreground">
                No conversations yet.
              </p>
            ) : (
              conversations.map((conversation) => (
                <button
                  key={conversation.id}
                  type="button"
                  onClick={() => void selectConversation(conversation)}
                  className={`flex w-full items-start gap-3 rounded-md px-3 py-3 text-left transition-colors ${
                    activeConversationId === conversation.id
                      ? "bg-muted"
                      : "hover:bg-muted/60"
                  }`}
                >
                  <MessageSquare className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-xs font-medium">
                      {conversation.title}
                    </span>
                    <span className="mt-1 block text-[10px] text-muted-foreground">
                      {new Date(conversation.updated_at).toLocaleDateString()}
                    </span>
                  </span>
                </button>
              ))
            )}
          </div>
        </aside>

        <main className="flex min-h-[600px] flex-1 flex-col">
          <div className="flex items-center justify-between border-b border-border/70 bg-card px-5 py-3 sm:px-8">
            <div className="flex items-center gap-2">
              <div className="flex size-8 items-center justify-center rounded-md bg-muted">
                <Bot className="size-4" />
              </div>
              <div>
                <p className="text-xs font-semibold">Financial Research Assistant</p>
                <p className="text-[10px] text-muted-foreground">
                  Document-grounded responses
                </p>
              </div>
            </div>
            <span className="rounded-sm border border-emerald-600/20 bg-emerald-50 px-2 py-1 text-[9px] font-semibold uppercase tracking-wider text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-950/40 dark:text-emerald-400">
              Citation verified
            </span>
          </div>

          {error && (
            <div
              role="alert"
              className="mx-5 mt-4 flex items-start gap-2 rounded-md border border-red-500/20 bg-red-500/5 p-3 text-xs text-red-700 dark:text-red-400 sm:mx-8"
            >
              <AlertCircle className="mt-0.5 size-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div className="flex-1 space-y-6 overflow-y-auto p-5 sm:p-8">
            {messages.length === 0 ? (
              <div className="flex min-h-[350px] flex-col items-center justify-center text-center">
                <div className="mb-4 flex size-14 items-center justify-center rounded-xl border border-border bg-card">
                  <Bot className="size-7 text-muted-foreground" />
                </div>
                <h2 className="text-lg font-semibold">
                  Financial Research Assistant
                </h2>
                <p className="mt-2 max-w-md text-sm text-muted-foreground">
                  Select a processed annual report, start a conversation and ask
                  about revenue, profitability, cash flow or financial trends.
                </p>
                <div className="mt-5 flex flex-wrap justify-center gap-2">
                  {[
                    "What was the reported revenue?",
                    "Explain the company's cash flow.",
                    "What were the major financial risks?",
                  ].map((suggestion) => (
                    <button
                      key={suggestion}
                      type="button"
                      onClick={() => setQuestion(suggestion)}
                      className="rounded-full border border-border bg-card px-3 py-2 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
                    >
                      {suggestion}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((message) => (
                <div
                  key={message.id}
                  className={`flex gap-3 ${
                    message.role === "user" ? "justify-end" : "justify-start"
                  }`}
                >
                  {message.role === "assistant" && (
                    <div className="flex size-8 shrink-0 items-center justify-center rounded-md border border-border bg-card">
                      <Bot className="size-4" />
                    </div>
                  )}

                  <div
                    className={`max-w-[85%] space-y-3 sm:max-w-[75%] ${
                      message.role === "user" ? "items-end" : "items-start"
                    }`}
                  >
                    <div
                      className={`rounded-xl px-4 py-3 text-sm leading-7 ${
                        message.role === "user"
                          ? "bg-foreground text-background"
                          : "border border-border bg-card"
                      }`}
                    >
                      <div className="whitespace-pre-wrap break-words">
                        {message.content}
                      </div>
                    </div>

                    {message.role === "assistant" &&
                      message.citations &&
                      message.citations.length > 0 && (
                        <div className="space-y-2">
                          <p className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground">
                            Verified sources
                          </p>

                          <div className="flex flex-wrap gap-2">
                            {message.citations.map((citation, index) => (
                              <div
                                key={`${citation.source_id}-${index}`}
                                className="rounded-md border border-border bg-card px-3 py-2 text-xs"
                              >
                                <p className="font-semibold">
                                  [{citation.source_id}]
                                  {citation.section
                                    ? ` · ${citation.section}`
                                    : ""}
                                </p>
                                <p className="mt-1 text-muted-foreground">
                                  PDF pages {citation.page_start}
                                  {citation.page_end !== citation.page_start
                                    ? `–${citation.page_end}`
                                    : ""}
                                </p>
                                {citation.printed_page != null && (
                                  <p className="mt-1 text-[10px] text-muted-foreground">
                                    Printed page {citation.printed_page}
                                  </p>
                                )}
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                  </div>

                  {message.role === "user" && (
                    <div className="flex size-8 shrink-0 items-center justify-center rounded-md bg-muted">
                      <User className="size-4" />
                    </div>
                  )}
                </div>
              ))
            )}

            {sending && (
              <div className="flex items-center gap-3 text-xs text-muted-foreground">
                <div className="flex size-8 items-center justify-center rounded-md border border-border bg-card">
                  <Bot className="size-4" />
                </div>
                <Loader2 className="size-3.5 animate-spin" />
                Analyzing financial evidence...
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          <form
            onSubmit={handleSend}
            className="border-t border-border/70 bg-card p-4 sm:px-8 sm:py-5"
          >
            <div className="mx-auto flex max-w-4xl items-end gap-3 rounded-lg border border-border bg-background p-2 shadow-xs focus-within:ring-2 focus-within:ring-ring">
              <textarea
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault()
                    event.currentTarget.form?.requestSubmit()
                  }
                }}
                placeholder="Ask a financial question about your selected report..."
                maxLength={20000}
                rows={2}
                disabled={!activeConversationId || sending}
                className="max-h-36 min-h-12 flex-1 resize-y bg-transparent px-2 py-2 text-sm outline-none placeholder:text-muted-foreground disabled:cursor-not-allowed"
              />

              <button
                type="submit"
                disabled={!question.trim() || !activeConversationId || sending}
                aria-label="Send message"
                className="flex size-10 shrink-0 items-center justify-center rounded-md bg-foreground text-background transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
              >
                {sending ? (
                  <Loader2 className="size-4 animate-spin" />
                ) : (
                  <Send className="size-4" />
                )}
              </button>
            </div>

            <p className="mx-auto mt-2 max-w-4xl text-[10px] text-muted-foreground">
              Answers are grounded in retrieved report evidence. Verify important
              financial figures against the cited source pages.
            </p>
          </form>
        </main>
      </div>
    </div>
  )
}
